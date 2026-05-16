"""Tests for audit log routes.

Endpoints covered:
  GET /audit/logs
  GET /audit/actions
  GET /audit/entity-types
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.deps import get_current_user
from app.core.database import get_db


def _make_user(role: str = "admin") -> MagicMock:
    user = MagicMock()
    user.id = 1
    user.is_active = True
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    return db


@pytest.fixture
def client(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user("admin")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_viewer(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user("viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /api/v1/audit/logs
# ---------------------------------------------------------------------------


class TestListAuditLogs:
    def test_list_empty(self, client: TestClient, mock_db: MagicMock):
        # q.count() and q.order_by().offset().limit().all()
        mock_db.query.return_value.count.return_value = 0
        mock_db.query.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []

        resp = client.get("/api/v1/audit/logs")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []

    def test_list_with_filter_params(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        mock_db.query.return_value.filter.return_value.filter.return_value.count.return_value = 0
        # Simplified: just ensure 200 with query params
        mock_db.query.return_value.count.return_value = 0
        mock_db.query.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []

        resp = client.get("/api/v1/audit/logs?action=preview&page=1&page_size=10")

        assert resp.status_code == 200

    def test_list_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.get("/api/v1/audit/logs")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/audit/actions
# ---------------------------------------------------------------------------


class TestDistinctActions:
    def test_distinct_actions_empty(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.distinct.return_value.order_by.return_value.all.return_value = []

        resp = client.get("/api/v1/audit/actions")

        assert resp.status_code == 200
        assert resp.json() == []

    def test_distinct_actions_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.get("/api/v1/audit/actions")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/audit/entity-types
# ---------------------------------------------------------------------------


class TestDistinctEntityTypes:
    def test_entity_types_empty(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.distinct.return_value.order_by.return_value.all.return_value = []

        resp = client.get("/api/v1/audit/entity-types")

        assert resp.status_code == 200
        assert resp.json() == []
