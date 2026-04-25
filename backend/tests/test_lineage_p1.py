"""Unit + integration tests for P1 lineage features.

Coverage:
  - register_column_lineage validation
  - openlineage_builder.build_run_event JSON shape
  - Multi-hop endpoints + column endpoints (RBAC, validation)
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.services import lineage_service, openlineage_builder
from app.services.lineage_service import ColumnLineageValidationError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _user(role: str = "data_steward", uid: int = 1) -> MagicMock:
    user = MagicMock()
    user.id = uid
    user.is_active = True
    user.full_name = "Test User"
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


def _make_edge(
    edge_id: int = 1,
    source_dataset_id: int | None = 1,
    target_dataset_id: int = 2,
    **overrides,
) -> MagicMock:
    edge = MagicMock()
    edge.id = edge_id
    edge.source_dataset_id = source_dataset_id
    src = MagicMock()
    src.id = source_dataset_id
    src.name = overrides.get("source_dataset_name", "src_ds")
    src.slug = "src-ds"
    src.source_system = "warehouse"
    edge.source_dataset = src if source_dataset_id is not None else None
    edge.source_system = overrides.get("source_system", "warehouse")
    edge.source_reference = overrides.get("source_reference", None)
    edge.target_dataset_id = target_dataset_id
    tgt = MagicMock()
    tgt.id = target_dataset_id
    tgt.name = overrides.get("target_dataset_name", "tgt_ds")
    tgt.slug = "tgt-ds"
    tgt.source_system = "warehouse"
    edge.target_dataset = tgt
    edge.edge_type = overrides.get("edge_type", "derived")
    edge.confidence = overrides.get("confidence", None)
    edge.run_id = overrides.get("run_id", uuid4())
    edge.job_namespace = overrides.get("job_namespace", "ai20k.import")
    edge.job_name = overrides.get("job_name", "csv_import")
    edge.created_by_id = overrides.get("created_by_id", None)
    edge.created_by = overrides.get("created_by", None)
    edge.transformation_sql = overrides.get("transformation_sql", None)
    edge.facets = overrides.get("facets", {})
    edge.created_at = overrides.get("created_at", datetime(2026, 4, 25, 10, 0, tzinfo=timezone.utc))
    return edge


def _make_column(col_id: int, dataset_id: int, name: str) -> MagicMock:
    c = MagicMock()
    c.id = col_id
    c.dataset_id = dataset_id
    c.column_name = name
    return c


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.commit = MagicMock()
    db.flush = MagicMock()
    return db


@pytest.fixture
def client_steward(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_viewer(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _user("viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# register_column_lineage — validation
# ---------------------------------------------------------------------------


class TestRegisterColumnLineage:
    def test_target_column_must_belong_to_target_dataset(self, mock_db: MagicMock):
        edge = _make_edge(source_dataset_id=1, target_dataset_id=2)
        wrong_target_col = _make_column(col_id=5, dataset_id=99, name="x")  # belongs to dataset 99, not 2

        mock_db.get.return_value = edge
        mock_db.query.return_value.filter.return_value.all.return_value = [wrong_target_col]

        with pytest.raises(ColumnLineageValidationError):
            lineage_service.register_column_lineage(
                mock_db,
                lineage_edge_id=1,
                mappings=[{"target_column_id": 5, "source_field_name": "x"}],
            )

    def test_source_column_must_belong_to_source_dataset(self, mock_db: MagicMock):
        edge = _make_edge(source_dataset_id=1, target_dataset_id=2)
        target_col = _make_column(col_id=5, dataset_id=2, name="t")  # ok
        wrong_source_col = _make_column(col_id=8, dataset_id=99, name="s")  # belongs elsewhere

        mock_db.get.return_value = edge
        # First .all() returns target cols, second returns source cols (sequential calls)
        mock_db.query.return_value.filter.return_value.all.side_effect = [
            [target_col],
            [wrong_source_col],
        ]

        with pytest.raises(ColumnLineageValidationError):
            lineage_service.register_column_lineage(
                mock_db,
                lineage_edge_id=1,
                mappings=[{"target_column_id": 5, "source_column_id": 8}],
            )

    def test_external_edge_rejects_source_column_id(self, mock_db: MagicMock):
        edge = _make_edge(source_dataset_id=None, target_dataset_id=2)
        target_col = _make_column(col_id=5, dataset_id=2, name="t")
        mock_db.get.return_value = edge
        mock_db.query.return_value.filter.return_value.all.return_value = [target_col]

        with pytest.raises(ColumnLineageValidationError):
            lineage_service.register_column_lineage(
                mock_db,
                lineage_edge_id=1,
                mappings=[{"target_column_id": 5, "source_column_id": 8}],
            )

    def test_edge_not_found(self, mock_db: MagicMock):
        mock_db.get.return_value = None
        with pytest.raises(ValueError):
            lineage_service.register_column_lineage(
                mock_db,
                lineage_edge_id=999,
                mappings=[{"target_column_id": 1, "source_field_name": "x"}],
            )


# ---------------------------------------------------------------------------
# openlineage_builder.build_run_event — JSON shape
# ---------------------------------------------------------------------------


class TestOpenLineageBuilder:
    def test_event_has_required_top_level_keys(self, mock_db: MagicMock):
        edge = _make_edge()
        with patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge", return_value=[]
        ):
            event = openlineage_builder.build_run_event(mock_db, edge)

        for key in ("eventType", "eventTime", "producer", "schemaURL", "run", "job", "inputs", "outputs"):
            assert key in event

        assert event["eventType"] == "COMPLETE"
        assert event["schemaURL"].startswith("https://openlineage.io/spec/")

    def test_run_id_is_uuid_string(self, mock_db: MagicMock):
        run_id = uuid4()
        edge = _make_edge(run_id=run_id)
        with patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge", return_value=[]
        ):
            event = openlineage_builder.build_run_event(mock_db, edge)
        # Should be parseable as UUID
        UUID(event["run"]["runId"])
        assert event["run"]["runId"] == str(run_id)

    def test_internal_source_uses_internal_namespace(self, mock_db: MagicMock):
        edge = _make_edge(source_dataset_id=1)
        with patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge", return_value=[]
        ):
            event = openlineage_builder.build_run_event(mock_db, edge)
        assert event["inputs"][0]["namespace"] == "ai20k.datasets"

    def test_external_source_uses_external_namespace(self, mock_db: MagicMock):
        edge = _make_edge(source_dataset_id=None, source_system="amazon")
        edge.source_dataset = None
        with patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge", return_value=[]
        ):
            event = openlineage_builder.build_run_event(mock_db, edge)
        assert event["inputs"][0]["namespace"] == "external://amazon"

    def test_column_lineage_facet_attached_when_mappings_present(self, mock_db: MagicMock):
        edge = _make_edge(source_dataset_id=1, target_dataset_id=2)

        mapping = MagicMock()
        mapping.target_column = _make_column(col_id=10, dataset_id=2, name="full_name")
        mapping.source_column = _make_column(col_id=5, dataset_id=1, name="name")
        mapping.source_field_name = None
        mapping.transformation_type = "transformation"
        mapping.transformation_description = "uppercase"

        with patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge",
            return_value=[mapping],
        ):
            event = openlineage_builder.build_run_event(mock_db, edge)

        cl = event["outputs"][0]["facets"].get("columnLineage")
        assert cl is not None
        assert "fields" in cl
        assert "full_name" in cl["fields"]
        assert cl["fields"]["full_name"]["transformationType"] == "TRANSFORMATION"
        assert cl["fields"]["full_name"]["inputFields"][0]["field"] == "name"

    def test_sql_facet_attached_when_sql_present(self, mock_db: MagicMock):
        edge = _make_edge(transformation_sql="SELECT * FROM src")
        with patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge", return_value=[]
        ):
            event = openlineage_builder.build_run_event(mock_db, edge)
        assert "sql" in event["run"]["facets"]
        assert event["run"]["facets"]["sql"]["query"] == "SELECT * FROM src"


# ---------------------------------------------------------------------------
# Routes — /lineage/{id}/columns + /datasets/{id}/lineage/{up,down}stream
# ---------------------------------------------------------------------------


class TestColumnLineageRoute:
    def test_steward_can_post(self, client_steward: TestClient, mock_db: MagicMock):
        with patch(
            "app.services.lineage_service.register_column_lineage",
            return_value=[MagicMock(id=1)],
        ), patch(
            "app.repositories.column_lineage_repo.get_by_lineage_edge",
            return_value=[
                MagicMock(
                    id=1,
                    lineage_edge_id=10,
                    source_column_id=None,
                    source_column=None,
                    source_field_name="email",
                    target_column_id=20,
                    target_column=_make_column(20, 2, "email"),
                    transformation_type="identity",
                    transformation_description=None,
                    created_at=datetime(2026, 4, 25, tzinfo=timezone.utc),
                )
            ],
        ), patch("app.services.audit_service.log"):
            resp = client_steward.post(
                "/api/v1/lineage/10/columns",
                json={
                    "mappings": [
                        {
                            "target_column_id": 20,
                            "source_field_name": "email",
                            "transformation_type": "identity",
                        }
                    ]
                },
            )

        assert resp.status_code == 201
        assert resp.json()[0]["target_column_id"] == 20

    def test_viewer_forbidden(self, client_viewer: TestClient):
        resp = client_viewer.post(
            "/api/v1/lineage/10/columns",
            json={"mappings": [{"target_column_id": 1, "source_field_name": "x"}]},
        )
        assert resp.status_code == 403

    def test_validation_error_returns_400(
        self, client_steward: TestClient, mock_db: MagicMock
    ):
        with patch(
            "app.services.lineage_service.register_column_lineage",
            side_effect=ColumnLineageValidationError("target_column_id=5 not found"),
        ):
            resp = client_steward.post(
                "/api/v1/lineage/10/columns",
                json={"mappings": [{"target_column_id": 5, "source_field_name": "x"}]},
            )
        assert resp.status_code == 400

    def test_mapping_requires_source(self, client_steward: TestClient, mock_db: MagicMock):
        # Pydantic validator rejects mapping without source_column_id and source_field_name
        resp = client_steward.post(
            "/api/v1/lineage/10/columns",
            json={"mappings": [{"target_column_id": 5}]},
        )
        assert resp.status_code == 422


class TestUpstreamDownstreamRoutes:
    def test_upstream_returns_graph(
        self, client_viewer: TestClient, mock_db: MagicMock
    ):
        ds = MagicMock()
        ds.id = 2
        ds.name = "tgt_ds"
        ds.source_system = "warehouse"
        mock_db.get.return_value = ds

        edge = _make_edge(source_dataset_id=1, target_dataset_id=2)
        with patch(
            "app.services.lineage_service.get_upstream", return_value=[(edge, 1)]
        ):
            resp = client_viewer.get("/api/v1/datasets/2/lineage/upstream?depth=3")

        assert resp.status_code == 200
        body = resp.json()
        assert body["root_dataset_id"] == 2
        assert body["direction"] == "upstream"
        assert body["max_depth"] == 3
        assert len(body["edges"]) == 1
        assert any(n["dataset_id"] == 2 and n["is_root"] for n in body["nodes"])

    def test_downstream_dataset_not_found(
        self, client_viewer: TestClient, mock_db: MagicMock
    ):
        mock_db.get.return_value = None
        resp = client_viewer.get("/api/v1/datasets/999/lineage/downstream")
        assert resp.status_code == 404

    def test_depth_validation(self, client_viewer: TestClient, mock_db: MagicMock):
        # `name` is reserved by MagicMock; assign explicitly
        ds = MagicMock(id=1, source_system="y")
        ds.name = "x"
        mock_db.get.return_value = ds
        resp = client_viewer.get("/api/v1/datasets/1/lineage/upstream?depth=99")
        assert resp.status_code == 422

    def test_empty_subgraph_still_returns_root(
        self, client_viewer: TestClient, mock_db: MagicMock
    ):
        ds = MagicMock(id=1, source_system="warehouse")
        ds.name = "lonely"
        mock_db.get.return_value = ds
        with patch("app.services.lineage_service.get_upstream", return_value=[]):
            resp = client_viewer.get("/api/v1/datasets/1/lineage/upstream")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["edges"]) == 0
        assert any(n["is_root"] and n["dataset_id"] == 1 for n in body["nodes"])
