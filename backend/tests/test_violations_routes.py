"""Tests for governance/violation routes.

Endpoints covered:
  GET  /violations
  POST /datasets/{id}/sensitivity/review
  POST /violations/detect/{id}
  POST /violations/detect-all
  POST /violations/evaluate-llm/{id}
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


def _make_classification() -> MagicMock:
    c = MagicMock()
    c.id = 1
    c.dataset_id = 1
    c.label = "confidential"
    c.confidence = 0.85
    c.explanation = "PII detected in schema"
    c.evidence_json = []
    c.model_version = "gpt-4o"
    c.prompt_version = "v2"
    c.review_status = "pending"
    c.reviewed_by = None
    c.classified_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    c.personal_data_category = None
    c.iso_controls = None
    c.applicable_regulations = None
    c.handling_instructions = None
    return c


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


@pytest.fixture
def client_steward(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /api/v1/violations
# ---------------------------------------------------------------------------


class TestListViolations:
    def test_list_empty(self, client: TestClient, mock_db: MagicMock):
        mock_query = MagicMock()
        mock_query.count.return_value = 0
        mock_query.filter.return_value = mock_query
        mock_query.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
        mock_db.query.return_value.join.return_value = mock_query

        resp = client.get("/api/v1/violations")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []

    def test_list_public_no_auth_required(self, mock_db: MagicMock):
        mock_query = MagicMock()
        mock_query.count.return_value = 0
        mock_query.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
        mock_db.query.return_value.join.return_value = mock_query

        # No auth override — endpoint is public
        app.dependency_overrides[get_db] = lambda: mock_db
        with TestClient(app, raise_server_exceptions=False) as c:
            resp = c.get("/api/v1/violations")
        app.dependency_overrides.pop(get_db, None)

        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# POST /api/v1/datasets/{id}/sensitivity/review
# ---------------------------------------------------------------------------


class TestSensitivityReview:
    _BODY = {"classification_id": 1, "review_status": "approved"}

    def test_review_success(self, client: TestClient, mock_db: MagicMock):
        classification = _make_classification()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = classification

        with patch("app.api.routes.violations.readiness_service.assess_readiness"), \
             patch("app.api.routes.violations.policy_service.detect_violations"), \
             patch("app.api.routes.violations.audit_service.log"):
            resp = client.post("/api/v1/datasets/1/sensitivity/review", json=self._BODY)

        assert resp.status_code == 200
        body = resp.json()
        assert body["label"] == "confidential"

    def test_review_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

        resp = client.post("/api/v1/datasets/1/sensitivity/review", json=self._BODY)

        assert resp.status_code == 404

    def test_review_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.post("/api/v1/datasets/1/sensitivity/review", json=self._BODY)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /api/v1/violations/detect/{dataset_id}
# ---------------------------------------------------------------------------


class TestDetectViolations:
    def test_detect_success(self, client: TestClient, mock_db: MagicMock):
        result = {"created": [], "resolved": [], "unchanged": []}

        with patch("app.api.routes.violations.policy_service.detect_violations", return_value=result):
            resp = client.post("/api/v1/violations/detect/1")

        assert resp.status_code == 200
        body = resp.json()
        assert body["dataset_id"] == 1
        assert body["created"] == 0
        assert body["resolved"] == 0
        mock_db.commit.assert_called_once()

    def test_detect_dataset_not_found(self, client: TestClient, mock_db: MagicMock):
        with patch(
            "app.api.routes.violations.policy_service.detect_violations",
            side_effect=ValueError("Dataset 999 not found"),
        ):
            resp = client.post("/api/v1/violations/detect/999")

        assert resp.status_code == 404

    def test_detect_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.post("/api/v1/violations/detect/1")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /api/v1/violations/detect-all
# ---------------------------------------------------------------------------


class TestDetectAllViolations:
    def test_detect_all_success(self, client: TestClient, mock_db: MagicMock):
        totals = {"created": 2, "resolved": 1, "unchanged": 5}

        with patch("app.api.routes.violations.policy_service.detect_violations_for_all", return_value=totals):
            resp = client.post("/api/v1/violations/detect-all")

        assert resp.status_code == 200
        assert resp.json()["created"] == 2
        mock_db.commit.assert_called_once()

    def test_detect_all_forbidden_for_steward(self, client_steward: TestClient):
        resp = client_steward.post("/api/v1/violations/detect-all")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /api/v1/violations/evaluate-llm/{dataset_id}
# ---------------------------------------------------------------------------


class TestEvaluateLlm:
    def test_evaluate_success(self, client: TestClient, mock_db: MagicMock):
        llm_violations = [
            {"violation_type": "missing_description", "severity": "medium", "message": "No description"},
        ]
        # Route uses single .filter(cond1, cond2, cond3) — not chained
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.get.return_value = MagicMock()  # dataset exists for timestamp update

        with patch("app.api.routes.violations.evaluate_dataset_with_llm", return_value=llm_violations):
            resp = client.post("/api/v1/violations/evaluate-llm/1")

        assert resp.status_code == 200
        body = resp.json()
        assert body["dataset_id"] == 1
        assert body["created"] == 1

    def test_evaluate_not_found(self, client: TestClient):
        with patch(
            "app.api.routes.violations.evaluate_dataset_with_llm",
            side_effect=ValueError("Dataset not found"),
        ):
            resp = client.post("/api/v1/violations/evaluate-llm/999")

        assert resp.status_code == 404

    def test_evaluate_forbidden_for_steward(self, client_steward: TestClient):
        resp = client_steward.post("/api/v1/violations/evaluate-llm/1")
        assert resp.status_code == 403
