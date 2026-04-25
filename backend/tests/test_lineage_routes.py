"""Integration tests for /api/v1/lineage routes.

Tests RBAC, validation, and cycle handling. DB and auth are mocked.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.main import app
from app.services.lineage_service import LineageCycleError


def _user(role: str = "data_steward", uid: int = 1) -> MagicMock:
    user = MagicMock()
    user.id = uid
    user.is_active = True
    user.full_name = "Test User"
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


def _make_edge(edge_id: int = 1, **overrides) -> MagicMock:
    edge = MagicMock()
    edge.id = edge_id
    edge.source_dataset_id = overrides.get("source_dataset_id", 1)
    edge.source_dataset = overrides.get("source_dataset", MagicMock(name="src_ds"))
    edge.source_dataset.name = overrides.get("source_dataset_name", "src")
    edge.source_system = overrides.get("source_system", "warehouse")
    edge.source_reference = overrides.get("source_reference", None)
    edge.target_dataset_id = overrides.get("target_dataset_id", 2)
    edge.target_dataset = overrides.get("target_dataset", MagicMock())
    edge.target_dataset.name = overrides.get("target_dataset_name", "tgt")
    edge.edge_type = overrides.get("edge_type", "derived")
    edge.confidence = overrides.get("confidence", None)
    edge.run_id = overrides.get("run_id", uuid4())
    edge.job_namespace = overrides.get("job_namespace", "ai20k.manual")
    edge.job_name = overrides.get("job_name", "manual_registration")
    edge.created_by_id = overrides.get("created_by_id", 1)
    edge.created_by = overrides.get("created_by", MagicMock(full_name="Test User"))
    edge.transformation_sql = overrides.get("transformation_sql", None)
    edge.facets = overrides.get("facets", {})
    edge.created_at = overrides.get("created_at", datetime.now(timezone.utc))
    return edge


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.commit = MagicMock()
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


@pytest.fixture
def client_admin(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _user("admin")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# POST /lineage
# ---------------------------------------------------------------------------


class TestCreateLineageEdge:
    _BODY = {
        "source_dataset_id": 1,
        "source_system": "warehouse",
        "target_dataset_id": 2,
        "edge_type": "derived",
    }

    def test_data_steward_can_create(self, client_steward: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = MagicMock()  # both source + target exist
        edge = _make_edge()

        with patch("app.services.lineage_service.register_lineage", return_value=edge), patch(
            "app.repositories.lineage_repo.get_by_id", return_value=edge
        ), patch("app.services.audit_service.log"):
            resp = client_steward.post("/api/v1/lineage", json=self._BODY)

        assert resp.status_code == 201
        body = resp.json()
        assert body["source_dataset_id"] == 1
        assert body["target_dataset_id"] == 2
        assert body["created_by_id"] == 1
        mock_db.commit.assert_called_once()

    def test_viewer_forbidden(self, client_viewer: TestClient):
        resp = client_viewer.post("/api/v1/lineage", json=self._BODY)
        assert resp.status_code == 403

    def test_target_dataset_not_found_returns_404(
        self, client_steward: TestClient, mock_db: MagicMock
    ):
        mock_db.get.return_value = None
        resp = client_steward.post("/api/v1/lineage", json=self._BODY)
        assert resp.status_code == 404

    def test_invalid_edge_type_returns_422(self, client_steward: TestClient, mock_db: MagicMock):
        body = {**self._BODY, "edge_type": "WRONG_TYPE"}
        resp = client_steward.post("/api/v1/lineage", json=body)
        assert resp.status_code == 422

    def test_self_loop_rejected_by_schema(self, client_steward: TestClient, mock_db: MagicMock):
        body = {**self._BODY, "source_dataset_id": 2}  # equals target
        resp = client_steward.post("/api/v1/lineage", json=body)
        assert resp.status_code == 422

    def test_cycle_returns_400(self, client_steward: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = MagicMock()
        with patch(
            "app.services.lineage_service.register_lineage",
            side_effect=LineageCycleError("would create cycle"),
        ):
            resp = client_steward.post("/api/v1/lineage", json=self._BODY)
        assert resp.status_code == 400
        assert "cycle" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# GET /lineage/{id}
# ---------------------------------------------------------------------------


class TestGetLineageEdge:
    def test_viewer_can_read(self, client_viewer: TestClient, mock_db: MagicMock):
        edge = _make_edge()
        with patch("app.repositories.lineage_repo.get_by_id", return_value=edge):
            resp = client_viewer.get("/api/v1/lineage/1")
        assert resp.status_code == 200

    def test_not_found(self, client_viewer: TestClient, mock_db: MagicMock):
        with patch("app.repositories.lineage_repo.get_by_id", return_value=None):
            resp = client_viewer.get("/api/v1/lineage/999")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /lineage/{id}
# ---------------------------------------------------------------------------


class TestUpdateLineageEdge:
    def test_steward_can_update_confidence(
        self, client_steward: TestClient, mock_db: MagicMock
    ):
        edge = _make_edge()
        mock_db.get.return_value = edge
        with patch(
            "app.repositories.lineage_repo.get_by_id", return_value=edge
        ), patch("app.services.audit_service.log"):
            resp = client_steward.patch("/api/v1/lineage/1", json={"confidence": 0.95})
        assert resp.status_code == 200
        assert edge.confidence == 0.95

    def test_viewer_forbidden(self, client_viewer: TestClient, mock_db: MagicMock):
        resp = client_viewer.patch("/api/v1/lineage/1", json={"confidence": 0.5})
        assert resp.status_code == 403

    def test_not_found(self, client_steward: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = None
        resp = client_steward.patch("/api/v1/lineage/999", json={"confidence": 0.5})
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /lineage/{id}
# ---------------------------------------------------------------------------


class TestDeleteLineageEdge:
    def test_admin_can_delete(self, client_admin: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = _make_edge()
        with patch("app.repositories.lineage_repo.delete_edge", return_value=True), patch(
            "app.services.audit_service.log"
        ):
            resp = client_admin.delete("/api/v1/lineage/1")
        assert resp.status_code == 204

    def test_steward_forbidden(self, client_steward: TestClient, mock_db: MagicMock):
        resp = client_steward.delete("/api/v1/lineage/1")
        assert resp.status_code == 403

    def test_not_found(self, client_admin: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = None
        resp = client_admin.delete("/api/v1/lineage/999")
        assert resp.status_code == 404
