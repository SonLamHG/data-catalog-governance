"""Phase 1 Connector tests — discover_schema, connection_service, routes.

Strategy:
  - Unit test PostgresConnector.discover_schema by mocking the SQLAlchemy engine
    (covers row-shape → DiscoveredColumn rendering, including varchar(N) format).
  - Unit test connection_service.test_connection using a stub connector
    registered ad-hoc (avoids needing a live Postgres).
  - Route smoke tests via TestClient + dependency overrides (mirrors the pattern
    used in test_lineage_routes.py).
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import app
from app.services.readiness.connectors.base import (
    Connector,
    ConnectorError,
    DiscoveredColumn,
    SampleResult,
    _CONNECTOR_REGISTRY,
    register_connector,
)
from app.services.readiness.connectors.postgres import PostgresConnector


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _user(role: str = "admin", uid: int = 1) -> MagicMock:
    user = MagicMock()
    user.id = uid
    user.is_active = True
    user.full_name = "Test User"
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.commit = MagicMock()
    db.flush = MagicMock()
    db.refresh = MagicMock()
    return db


@pytest.fixture
def client_admin(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _user("admin")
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
# PostgresConnector.discover_schema — pure parsing
# ---------------------------------------------------------------------------


def _make_pg_rows():
    """Mimic mappings().all() output of the discover_schema query."""
    return [
        {
            "column_name": "id",
            "data_type": "integer",
            "udt_name": "int4",
            "character_maximum_length": None,
            "is_nullable": "NO",
            "ordinal_position": 1,
            "comment": "Primary key",
        },
        {
            "column_name": "email",
            "data_type": "character varying",
            "udt_name": "varchar",
            "character_maximum_length": 255,
            "is_nullable": "YES",
            "ordinal_position": 2,
            "comment": None,
        },
        {
            "column_name": "created_at",
            "data_type": "timestamp with time zone",
            "udt_name": "timestamptz",
            "character_maximum_length": None,
            "is_nullable": "NO",
            "ordinal_position": 3,
            "comment": None,
        },
    ]


def _stub_engine_with_rows(rows):
    """Build a MagicMock engine whose .connect().__enter__().execute(...).mappings().all()
    returns `rows`. Mirrors the call chain in PostgresConnector.discover_schema."""
    engine = MagicMock()
    conn_cm = MagicMock()
    conn = MagicMock()
    result = MagicMock()
    result.mappings.return_value.all.return_value = rows
    conn.execute.return_value = result
    conn_cm.__enter__.return_value = conn
    conn_cm.__exit__.return_value = False
    engine.connect.return_value = conn_cm
    return engine


def test_discover_schema_renders_varchar_with_length():
    pg = PostgresConnector.__new__(PostgresConnector)
    pg._engine = _stub_engine_with_rows(_make_pg_rows())

    cols = pg.discover_schema("public.users")

    assert len(cols) == 3
    assert cols[0] == DiscoveredColumn(
        name="id",
        data_type="int4",
        nullable=False,
        ordinal_position=1,
        comment="Primary key",
    )
    # varchar gets length appended
    assert cols[1].data_type == "varchar(255)"
    assert cols[1].nullable is True
    # timestamptz has no length to append
    assert cols[2].data_type == "timestamptz"


def test_discover_schema_unqualified_defaults_to_public():
    pg = PostgresConnector.__new__(PostgresConnector)
    pg._engine = _stub_engine_with_rows(_make_pg_rows())

    pg.discover_schema("users")

    # Inspect the bound parameters from the SQL execute call
    call_args = pg._engine.connect.return_value.__enter__.return_value.execute.call_args
    params = call_args.args[1] if len(call_args.args) > 1 else call_args.kwargs
    assert params == {"schema": "public", "table": "users"}


def test_discover_schema_empty_table_returns_empty_list():
    pg = PostgresConnector.__new__(PostgresConnector)
    pg._engine = _stub_engine_with_rows([])

    assert pg.discover_schema("public.nonexistent") == []


# ---------------------------------------------------------------------------
# connection_service.test_connection — uses a stub connector
# ---------------------------------------------------------------------------


@pytest.fixture
def stub_connector_registered():
    """Register a stub connector type 'stub' for the duration of one test."""
    @register_connector("stub")
    class _StubConnector:
        connector_type = "stub"

        def __init__(self, dsn: str) -> None:
            self.dsn = dsn

        def discover_schema(self, table):
            return [
                DiscoveredColumn(name="a", data_type="int4", nullable=False, ordinal_position=1),
                DiscoveredColumn(name="b", data_type="text", nullable=True, ordinal_position=2),
            ]

        def list_tables(self):
            return ["schema_a.t1", "schema_a.t2", "schema_b.t3"]

        def count(self, table):
            return 42

        def sample(self, table, size, *, order_by=None):
            return SampleResult(rows=[], total_rows=42, sample_size=0, sampling_strategy="full")

        def column_stats(self, table, columns):
            return {}

        def last_modified(self, table, column):
            return None

        def primary_key_uniqueness(self, table, pk_columns):
            return (42, 42)

        def close(self):
            pass

    yield
    _CONNECTOR_REGISTRY.pop("stub", None)


@pytest.fixture
def stub_failing_connector():
    @register_connector("stub_fail")
    class _StubFail:
        connector_type = "stub_fail"

        def __init__(self, dsn: str):
            raise ConnectorError("cannot reach source")

    yield
    _CONNECTOR_REGISTRY.pop("stub_fail", None)


def test_test_connection_ok(stub_connector_registered):
    from app.services import connection_service

    resp = connection_service.test_connection(
        connector_type="stub", dsn="stub://x", source_table="t"
    )

    assert resp.ok is True
    assert resp.total_rows == 42
    assert len(resp.columns) == 2
    assert resp.columns[0].name == "a"


def test_test_connection_unreachable(stub_failing_connector):
    from app.services import connection_service

    resp = connection_service.test_connection(
        connector_type="stub_fail", dsn="bad://", source_table="t"
    )

    assert resp.ok is False
    assert "cannot reach source" in (resp.error or "")
    assert resp.total_rows is None


def test_test_connection_unknown_connector_type():
    from app.services import connection_service

    resp = connection_service.test_connection(
        connector_type="does_not_exist", dsn="x://", source_table="t"
    )

    assert resp.ok is False
    assert "No connector registered" in (resp.error or "")


# ---------------------------------------------------------------------------
# Routes — RBAC + happy path
# ---------------------------------------------------------------------------


def test_post_connections_test_requires_role(client_viewer):
    """viewer is below admin/data_steward — must 403."""
    resp = client_viewer.post(
        "/api/v1/connections/test",
        json={"connector_type": "postgres", "dsn": "postgres://x", "source_table": "t"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# list-tables endpoint (table picker for wizard step 1)
# ---------------------------------------------------------------------------


def test_list_tables_ok_against_stub(stub_connector_registered):
    """Stub connector's list_tables → service wraps in ok envelope."""
    from app.services import connection_service

    resp = connection_service.list_tables(connector_type="stub", dsn="stub://x")
    assert resp.ok is True
    assert resp.tables == ["schema_a.t1", "schema_a.t2", "schema_b.t3"]
    assert resp.error is None


def test_list_tables_unreachable_returns_envelope(stub_failing_connector):
    from app.services import connection_service

    resp = connection_service.list_tables(connector_type="stub_fail", dsn="bad://")
    assert resp.ok is False
    assert resp.tables == []
    assert "cannot reach source" in (resp.error or "")


def test_list_tables_route_requires_role(client_viewer):
    resp = client_viewer.post(
        "/api/v1/connections/list-tables",
        json={"connector_type": "postgres", "dsn": "postgres://x"},
    )
    assert resp.status_code == 403


def test_list_tables_route_returns_envelope_on_failure(client_admin):
    """Admin can call but bad DSN comes back as ok=false (NOT 500)."""
    resp = client_admin.post(
        "/api/v1/connections/list-tables",
        json={
            "connector_type": "postgres",
            "dsn": "postgres://nope:nope@127.0.0.1:1/none",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]
    assert body["tables"] == []


def test_post_connections_test_returns_failure_envelope(client_admin):
    """Bad DSN should return 200 with ok:false, NOT 500.

    Wizard relies on this contract — 500s would force generic error UI.
    """
    resp = client_admin.post(
        "/api/v1/connections/test",
        json={
            "connector_type": "postgres",
            "dsn": "postgres://nope:nope@127.0.0.1:1/none",
            "source_table": "public.does_not_exist",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]


def test_post_from_connection_requires_role(client_viewer):
    resp = client_viewer.post(
        "/api/v1/datasets/from-connection",
        json={
            "connector_type": "postgres",
            "dsn": "postgres://x",
            "source_table": "t",
            "dataset_name": "x",
            "source_system": "OMS",
        },
    )
    assert resp.status_code == 403


def test_post_from_connection_returns_400_on_connector_error(client_admin, stub_failing_connector):
    resp = client_admin.post(
        "/api/v1/datasets/from-connection",
        json={
            "connector_type": "stub_fail",
            "dsn": "x://",
            "source_table": "t",
            "dataset_name": "ds",
            "source_system": "OMS",
        },
    )
    assert resp.status_code == 400
    assert "cannot reach source" in resp.json()["detail"]


def test_post_from_connection_happy_path(client_admin, stub_connector_registered):
    """Stub connector returns 2 columns; service should upsert them."""
    with patch("app.services.connection_service.lineage_service.register_import_lineage"):
        # Stub the DB queries at the service layer. The mock_db (from fixture) returns
        # MagicMocks for everything, which by default makes "no existing dataset/owner/cols"
        # via .first()/.one_or_none() returning MagicMock. We need to control these.
        from app.api.deps import get_db

        captured_dataset = MagicMock()
        captured_dataset.id = 99
        captured_dataset.name = "ds_x"

        captured_src = MagicMock()
        captured_src.id = 7

        db = MagicMock()
        # The query chain: db.query(...).filter(...).first() — return None to
        # force the create-new branch on Owner, Dataset, DatasetSourceConnection.
        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.delete.return_value = None
        db.query.return_value.filter.return_value.all.return_value = []  # no existing cols

        # Capture the Dataset and DatasetSourceConnection that the service adds,
        # then assign IDs as if DB had flushed.
        added: list = []

        def _add(obj):
            added.append(obj)
            # Auto-id the added rows so the service can use .id afterwards
            if not hasattr(obj, "id") or obj.id is None:
                obj.id = len(added) + 100

        db.add.side_effect = _add
        db.flush.return_value = None
        db.commit.return_value = None
        db.refresh.return_value = None

        app.dependency_overrides[get_db] = lambda: db
        try:
            resp = client_admin.post(
                "/api/v1/datasets/from-connection",
                json={
                    "connector_type": "stub",
                    "dsn": "stub://",
                    "source_table": "t",
                    "dataset_name": "ds_x",
                    "source_system": "OMS",
                    "owner_team": "commerce-ops",
                    "tags": ["orders", "customer"],
                },
            )
        finally:
            # Restore the client_admin fixture's override for cleanup
            app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["dataset_name"] == "ds_x"
    assert body["columns_created"] == 2
    assert body["columns_updated"] == 0
