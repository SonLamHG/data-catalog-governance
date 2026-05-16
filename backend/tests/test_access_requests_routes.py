"""Tests for access-request routes.

Endpoints covered:
  POST   /datasets/{id}/access-requests
  GET    /datasets/{id}/access-requests
  GET    /access-requests/my
  GET    /access-requests
  GET    /access-requests/{id}/ai-recommendation
  PATCH  /access-requests/{id}
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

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


def _make_req_mock() -> MagicMock:
    req = MagicMock()
    req.id = 1
    req.dataset_id = 1
    req.requester_id = 1
    req.reason = "Need access for analysis"
    req.intended_use = "Business analysis"
    req.urgency = "medium"
    req.status = "pending"
    req.note = None
    req.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    req.resolved_at = None
    req.resolved_by = None
    req.dataset = MagicMock()
    req.dataset.name = "Test Dataset"
    req.requester = MagicMock()
    req.requester.email = "requester@example.com"
    req.requester.full_name = "Requester Name"
    return req


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    db.rollback = MagicMock()
    db.refresh = MagicMock()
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
# POST /api/v1/datasets/{dataset_id}/access-requests
# ---------------------------------------------------------------------------


class TestCreateAccessRequest:
    _BODY = {"reason": "Need access", "intended_use": "Analysis", "urgency": "medium"}

    def test_create_success(self, client: TestClient, mock_db: MagicMock):
        # No existing pending request
        # Route uses single .filter(cond1, cond2, cond3) — not chained
        mock_db.query.return_value.filter.return_value.first.return_value = None

        from app.schemas.access_request import AccessRequestResponse
        fake_response = AccessRequestResponse(
            id=1,
            dataset_id=1,
            dataset_name="Test Dataset",
            requester_id=1,
            requester_email="test@example.com",
            requester_name="Test User",
            reason="Need access",
            intended_use="Analysis",
            urgency="medium",
            status="pending",
            note=None,
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            resolved_at=None,
            resolved_by=None,
        )

        with patch("app.api.routes.access_requests._build_response", return_value=fake_response):
            resp = client.post("/api/v1/datasets/1/access-requests", json=self._BODY)

        assert resp.status_code == 201
        body = resp.json()
        assert body["dataset_id"] == 1
        assert body["status"] == "pending"

    def test_create_duplicate_pending_returns_409(self, client: TestClient, mock_db: MagicMock):
        existing = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = existing

        resp = client.post("/api/v1/datasets/1/access-requests", json=self._BODY)

        assert resp.status_code == 409
        assert "pending" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# GET /api/v1/datasets/{dataset_id}/access-requests
# ---------------------------------------------------------------------------


class TestListDatasetAccessRequests:
    def test_list_success_as_admin(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

        resp = client.get("/api/v1/datasets/1/access-requests")

        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.get("/api/v1/datasets/1/access-requests")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/access-requests/my
# ---------------------------------------------------------------------------


class TestListMyAccessRequests:
    def test_list_my_requests(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

        resp = client.get("/api/v1/access-requests/my")

        assert resp.status_code == 200
        assert resp.json() == []


# ---------------------------------------------------------------------------
# GET /api/v1/access-requests
# ---------------------------------------------------------------------------


class TestListAllAccessRequests:
    def test_list_all_as_admin(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.count.return_value = 0
        mock_db.query.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []

        resp = client.get("/api/v1/access-requests")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []

    def test_list_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.get("/api/v1/access-requests")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/access-requests/{id}/ai-recommendation
# ---------------------------------------------------------------------------


class TestAiRecommendation:
    def test_recommendation_success(self, client: TestClient, mock_db: MagicMock):
        fake_out = {
            "recommendation": "approve",
            "confidence": 0.9,
            "reasoning": "Dataset is public, low risk. No sensitive columns found.",
            "source": "fallback",
            "signals": {},
        }
        with patch("app.api.routes.access_requests.access_advisor_service.recommend", return_value=fake_out):
            resp = client.get("/api/v1/access-requests/1/ai-recommendation")

        assert resp.status_code == 200
        body = resp.json()
        assert body["recommendation"] == "approve"
        assert body["confidence"] == 0.9

    def test_recommendation_not_found(self, client: TestClient, mock_db: MagicMock):
        with patch(
            "app.api.routes.access_requests.access_advisor_service.recommend",
            side_effect=ValueError("Request 999 not found"),
        ):
            resp = client.get("/api/v1/access-requests/999/ai-recommendation")

        assert resp.status_code == 404

    def test_recommendation_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.get("/api/v1/access-requests/1/ai-recommendation")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /api/v1/access-requests/{id}
# ---------------------------------------------------------------------------


class TestResolveAccessRequest:
    def test_approve_request(self, client: TestClient, mock_db: MagicMock):
        req_mock = _make_req_mock()
        mock_db.get.return_value = req_mock

        from app.schemas.access_request import AccessRequestResponse
        fake_response = AccessRequestResponse(
            id=1,
            dataset_id=1,
            dataset_name="Test Dataset",
            requester_id=1,
            requester_email="test@example.com",
            requester_name="Test User",
            reason="Need access",
            intended_use="Analysis",
            urgency="medium",
            status="approved",
            note=None,
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            resolved_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
            resolved_by=1,
        )
        with patch("app.api.routes.access_requests._build_response", return_value=fake_response):
            resp = client.patch(
                "/api/v1/access-requests/1",
                json={"status": "approved"},
            )

        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"
        mock_db.commit.assert_called_once()

    def test_reject_request(self, client: TestClient, mock_db: MagicMock):
        req_mock = _make_req_mock()
        mock_db.get.return_value = req_mock

        from app.schemas.access_request import AccessRequestResponse
        fake_response = AccessRequestResponse(
            id=1,
            dataset_id=1,
            dataset_name="Test Dataset",
            requester_id=1,
            requester_email="test@example.com",
            requester_name="Test User",
            reason="Need access",
            intended_use="Analysis",
            urgency="medium",
            status="rejected",
            note="Not approved",
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            resolved_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
            resolved_by=1,
        )
        with patch("app.api.routes.access_requests._build_response", return_value=fake_response):
            resp = client.patch(
                "/api/v1/access-requests/1",
                json={"status": "rejected", "note": "Not approved"},
            )

        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    def test_resolve_invalid_status_returns_400(self, client: TestClient, mock_db: MagicMock):
        resp = client.patch(
            "/api/v1/access-requests/1",
            json={"status": "pending"},
        )
        assert resp.status_code == 400

    def test_resolve_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = None

        resp = client.patch(
            "/api/v1/access-requests/999",
            json={"status": "approved"},
        )

        assert resp.status_code == 404

    def test_resolve_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.patch(
            "/api/v1/access-requests/1",
            json={"status": "approved"},
        )
        assert resp.status_code == 403
