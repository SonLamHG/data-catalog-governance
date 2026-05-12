"""Phase 2 Connector tests — lifecycle CRUD, health-check, resync schema diff."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import app
from app.services import connection_service
from app.services.connection_service import (
    HEALTH_FAILED,
    HEALTH_OK,
    HEALTH_TIMEOUT,
    HEALTH_UNAUTHORIZED,
    _build_diff,
    _classify_error,
    _mask_dsn,
)
from app.services.readiness.connectors.base import (
    Connector,
    ConnectorError,
    DiscoveredColumn,
    SampleResult,
    _CONNECTOR_REGISTRY,
    register_connector,
)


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
    db.delete = MagicMock()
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
# DSN masking
# ---------------------------------------------------------------------------


def test_mask_dsn_strips_password():
    assert (
        _mask_dsn("postgresql+psycopg://alice:secret123@db.host:5432/ai20k")
        == "postgresql+psycopg://alice:***@db.host:5432/ai20k"
    )


def test_mask_dsn_no_password_unchanged():
    assert _mask_dsn("postgresql://alice@host/db") == "postgresql://alice@host/db"


def test_mask_dsn_unknown_format_unchanged():
    # Not a URL — better to return as-is than crash
    assert _mask_dsn("Driver={PG};Server=x;User=alice;Pwd=secret") == (
        "Driver={PG};Server=x;User=alice;Pwd=secret"
    )


# ---------------------------------------------------------------------------
# Error classification
# ---------------------------------------------------------------------------


def test_classify_timeout():
    code, msg = _classify_error(Exception("connection timed out after 5s"))
    assert code == HEALTH_TIMEOUT
    assert "timed out" in msg


def test_classify_auth():
    code, _ = _classify_error(Exception("FATAL: password authentication failed for user"))
    assert code == HEALTH_UNAUTHORIZED


def test_classify_permission_denied():
    code, _ = _classify_error(Exception("permission denied for table users"))
    assert code == HEALTH_UNAUTHORIZED


def test_classify_unknown():
    code, _ = _classify_error(Exception("could not translate host name"))
    assert code == HEALTH_FAILED


# ---------------------------------------------------------------------------
# Schema diff
# ---------------------------------------------------------------------------


def _ex_col(name: str, data_type: str, nullable: bool = True):
    c = MagicMock()
    c.column_name = name
    c.data_type = data_type
    c.nullable = nullable
    return c


def test_diff_empty_no_changes():
    existing = [_ex_col("id", "int4", False), _ex_col("name", "varchar(50)")]
    discovered = [
        DiscoveredColumn(name="id", data_type="int4", nullable=False, ordinal_position=1),
        DiscoveredColumn(name="name", data_type="varchar(50)", nullable=True, ordinal_position=2),
    ]
    diff, counts = _build_diff(existing, discovered)
    assert counts == {"added": 0, "removed": 0, "type_changed": 0, "nullable_changed": 0}
    assert diff == []


def test_diff_detects_added_removed_changed():
    existing = [
        _ex_col("id", "int4", False),
        _ex_col("name", "varchar(50)"),
        _ex_col("legacy_col", "text"),  # gone in source
    ]
    discovered = [
        DiscoveredColumn(name="id", data_type="int4", nullable=False, ordinal_position=1),
        DiscoveredColumn(
            name="name", data_type="varchar(255)", nullable=True, ordinal_position=2
        ),  # type changed
        DiscoveredColumn(
            name="email", data_type="text", nullable=True, ordinal_position=3
        ),  # added
    ]
    diff, counts = _build_diff(existing, discovered)
    assert counts == {
        "added": 1,
        "removed": 1,
        "type_changed": 1,
        "nullable_changed": 0,
    }

    by_change = {(d.column_name, d.change) for d in diff}
    assert ("email", "added") in by_change
    assert ("name", "type_changed") in by_change
    assert ("legacy_col", "removed") in by_change


def test_diff_nullable_change_only():
    existing = [_ex_col("flag", "bool", nullable=True)]
    discovered = [
        DiscoveredColumn(name="flag", data_type="bool", nullable=False, ordinal_position=1),
    ]
    diff, counts = _build_diff(existing, discovered)
    assert counts["nullable_changed"] == 1
    assert counts["type_changed"] == 0
    assert diff[0].change == "nullable_changed"


# ---------------------------------------------------------------------------
# health_check service — uses stub connector
# ---------------------------------------------------------------------------


@pytest.fixture
def stub_ok_connector():
    @register_connector("stub_ok")
    class _Stub:
        connector_type = "stub_ok"

        def __init__(self, dsn: str): pass
        def discover_schema(self, t): return []
        def count(self, t): return 1234
        def sample(self, t, s, *, order_by=None):
            return SampleResult(rows=[], total_rows=0, sample_size=0, sampling_strategy="full")
        def column_stats(self, t, c): return {}
        def last_modified(self, t, c): return None
        def primary_key_uniqueness(self, t, p): return (0, 0)
        def close(self): pass

    yield
    _CONNECTOR_REGISTRY.pop("stub_ok", None)


@pytest.fixture
def stub_bad_auth_connector():
    @register_connector("stub_bad_auth")
    class _Stub:
        connector_type = "stub_bad_auth"

        def __init__(self, dsn: str):
            raise ConnectorError("password authentication failed")
    yield
    _CONNECTOR_REGISTRY.pop("stub_bad_auth", None)


def _stub_connection_row(connector_type="stub_ok", connection_id=42, dataset_id=7):
    conn = MagicMock()
    conn.id = connection_id
    conn.dataset_id = dataset_id
    conn.connector_type = connector_type
    conn.dsn = f"{connector_type}://user:pw@h/db"
    conn.source_table = "public.t"
    conn.last_health_check_at = None
    conn.last_health_status = None
    conn.last_health_error = None
    return conn


def test_health_check_ok(stub_ok_connector, monkeypatch):
    db = MagicMock()
    row = _stub_connection_row()
    monkeypatch.setattr(
        "app.services.connection_service.connection_repo.get_connection",
        lambda _db, _id: row,
    )

    resp = connection_service.health_check(db, connection_id=42)

    assert resp is not None
    assert resp.status == HEALTH_OK
    assert resp.total_rows == 1234
    assert resp.error is None
    # Service should write status back to the row
    assert row.last_health_status == HEALTH_OK
    assert row.last_health_error is None
    assert row.last_health_check_at is not None
    db.commit.assert_called()


def test_health_check_unauthorized(stub_bad_auth_connector, monkeypatch):
    db = MagicMock()
    row = _stub_connection_row(connector_type="stub_bad_auth")
    monkeypatch.setattr(
        "app.services.connection_service.connection_repo.get_connection",
        lambda _db, _id: row,
    )

    resp = connection_service.health_check(db, connection_id=42)

    assert resp is not None
    assert resp.status == HEALTH_UNAUTHORIZED
    assert "password" in (resp.error or "")
    assert row.last_health_status == HEALTH_UNAUTHORIZED


def test_health_check_not_found(monkeypatch):
    db = MagicMock()
    monkeypatch.setattr(
        "app.services.connection_service.connection_repo.get_connection",
        lambda _db, _id: None,
    )
    assert connection_service.health_check(db, connection_id=999) is None


# ---------------------------------------------------------------------------
# Routes — RBAC + happy paths
# ---------------------------------------------------------------------------


def test_get_connections_requires_role(client_viewer):
    resp = client_viewer.get("/api/v1/connections")
    assert resp.status_code == 403


def test_delete_connection_requires_role(client_viewer):
    resp = client_viewer.delete("/api/v1/connections/1")
    assert resp.status_code == 403


def test_get_connection_404(client_admin, mock_db, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.connections.connection_repo.get_connection",
        lambda _db, _id: None,
    )
    resp = client_admin.get("/api/v1/connections/9999")
    assert resp.status_code == 404


def test_health_route_returns_status_envelope(
    client_admin, mock_db, monkeypatch, stub_ok_connector
):
    row = _stub_connection_row()
    monkeypatch.setattr(
        "app.services.connection_service.connection_repo.get_connection",
        lambda _db, _id: row,
    )

    resp = client_admin.post("/api/v1/connections/42/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == HEALTH_OK
    assert body["total_rows"] == 1234
    assert body["connection_id"] == 42


def test_resync_returns_diff_and_audits(
    client_admin, mock_db, monkeypatch, stub_ok_connector
):
    """Resync against a connector that returns 1 column, with 0 existing
    columns in DB → diff should report 1 added, 0 removed."""
    # Override stub to actually return columns when discover_schema is called
    @register_connector("stub_resync")
    class _StubResync:
        connector_type = "stub_resync"

        def __init__(self, dsn: str): pass
        def discover_schema(self, t):
            return [
                DiscoveredColumn(
                    name="id", data_type="int4", nullable=False, ordinal_position=1
                ),
                DiscoveredColumn(
                    name="email", data_type="text", nullable=True, ordinal_position=2
                ),
            ]
        def count(self, t): return 0
        def sample(self, t, s, *, order_by=None):
            return SampleResult(rows=[], total_rows=0, sample_size=0, sampling_strategy="full")
        def column_stats(self, t, c): return {}
        def last_modified(self, t, c): return None
        def primary_key_uniqueness(self, t, p): return (0, 0)
        def close(self): pass

    try:
        row = _stub_connection_row(connector_type="stub_resync")
        monkeypatch.setattr(
            "app.services.connection_service.connection_repo.get_connection",
            lambda _db, _id: row,
        )
        # No existing columns
        mock_db.query.return_value.filter.return_value.all.return_value = []
        # audit_service.log uses db.add + db.flush
        mock_db.add = MagicMock()
        mock_db.flush = MagicMock()
        mock_db.commit = MagicMock()

        resp = client_admin.post("/api/v1/connections/42/resync")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["columns_added"] == 2
        assert body["columns_removed"] == 0
        assert len(body["diff"]) == 2
        assert {d["change"] for d in body["diff"]} == {"added"}
    finally:
        _CONNECTOR_REGISTRY.pop("stub_resync", None)


def test_patch_connection_404(client_admin, monkeypatch):
    monkeypatch.setattr(
        "app.services.connection_service.connection_repo.get_connection",
        lambda _db, _id: None,
    )
    resp = client_admin.patch(
        "/api/v1/connections/9999",
        json={"freshness_sla_days": 7},
    )
    assert resp.status_code == 404
