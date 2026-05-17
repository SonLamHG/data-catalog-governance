"""Tests for dashboard routes.

Endpoints covered:
  GET /dashboard
  GET /dashboard/drift-summary
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    return db


@pytest.fixture
def client(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /api/v1/dashboard
# ---------------------------------------------------------------------------


class TestGetDashboard:
    _METRICS = {
        "total_datasets": 10,
        "datasets_by_source": {"WAREHOUSE": 10},
        "datasets_by_sensitivity": {"public": 8, "confidential": 2},
        "datasets_by_readiness_level": {"findable": 5},
        "avg_readiness_score": 65.0,
        "datasets_missing_description": 1,
        "datasets_missing_owner": 2,
        "datasets_pending_review": 3,
        "pending_readiness_review": 0,
        "pending_sensitivity_review": 1,
        "recent_violations_count": 4,
    }

    def test_dashboard_returns_metrics(self, client: TestClient):
        with patch("app.api.routes.dashboard.policy_service.get_dashboard_metrics", return_value=self._METRICS):
            resp = client.get("/api/v1/dashboard")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total_datasets"] == 10
        assert body["recent_violations_count"] == 4

    def test_dashboard_public_no_auth_required(self):
        metrics = {
            "total_datasets": 0,
            "datasets_by_source": {},
            "datasets_by_sensitivity": {},
            "datasets_by_readiness_level": {},
            "avg_readiness_score": None,
            "datasets_missing_description": 0,
            "datasets_missing_owner": 0,
            "datasets_pending_review": 0,
            "pending_readiness_review": 0,
            "pending_sensitivity_review": 0,
            "recent_violations_count": 0,
        }
        db_mock = MagicMock()
        app.dependency_overrides[get_db] = lambda: db_mock
        with patch("app.api.routes.dashboard.policy_service.get_dashboard_metrics", return_value=metrics):
            with TestClient(app, raise_server_exceptions=False) as c:
                resp = c.get("/api/v1/dashboard")
        app.dependency_overrides.pop(get_db, None)

        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# GET /api/v1/dashboard/drift-summary
# ---------------------------------------------------------------------------


class TestDriftSummary:
    def test_drift_summary_empty(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.join.return_value.filter.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        resp = client.get("/api/v1/dashboard/drift-summary")

        assert resp.status_code == 200
        body = resp.json()
        assert body["drift_events"] == []
        assert body["failed_crawls"] == []
        assert body["window_hours"] == 24

    def test_drift_summary_custom_window(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.join.return_value.filter.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        resp = client.get("/api/v1/dashboard/drift-summary?hours=48")

        assert resp.status_code == 200
        assert resp.json()["window_hours"] == 48
