"""Integration tests for AI API routes.

Tests:
  POST  /api/v1/ai/classify/{dataset_id}
  PATCH /api/v1/ai/classify/{classification_id}/review

External dependencies (DB, OpenAI, auth) are fully mocked so these
tests do not require a running database or valid API keys.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.deps import get_current_user
from app.core.database import get_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(role: str = "admin") -> MagicMock:
    user = MagicMock()
    user.id = 1
    user.is_active = True
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


def _make_classification_response() -> MagicMock:
    """Return a mock SensitivityClassification with all fields required by SensitivityResult."""
    c = MagicMock()
    c.id = 1
    c.dataset_id = 1
    c.label = "confidential"
    c.confidence = 0.85
    c.explanation = "Phát hiện email trong schema"
    c.evidence_json = ["Phát hiện tín hiệu PII: 'email'"]
    c.model_version = "gpt-4o"
    c.prompt_version = "classification-v2"
    c.review_status = "approved"
    c.reviewed_by = None
    c.classified_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    # ISO/IEC compliance fields (nullable — set to None for backward compat)
    c.personal_data_category = None
    c.iso_controls = None
    c.applicable_regulations = None
    c.handling_instructions = None
    return c


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    db.rollback = MagicMock()
    db.refresh = MagicMock()
    return db


@pytest.fixture
def client(mock_db: MagicMock):
    """TestClient with overridden DB and auth dependencies."""
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user()

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# POST /api/v1/ai/classify/{dataset_id}
# ---------------------------------------------------------------------------


class TestClassifyEndpoint:
    def test_classify_dataset_success(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = MagicMock()  # dataset exists
        classification = _make_classification_response()

        with patch(
            "app.services.classification_service.classify_sensitivity",
            return_value=classification,
        ):
            resp = client.post("/api/v1/ai/classify/1")

        assert resp.status_code == 200
        body = resp.json()
        assert body["label"] == "confidential"
        assert body["confidence"] == 0.85
        assert body["model_version"] == "gpt-4o"
        mock_db.commit.assert_called_once()

    def test_classify_dataset_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = None  # dataset does not exist

        resp = client.post("/api/v1/ai/classify/999")

        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()

    def test_classify_service_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = MagicMock()  # dataset exists at pre-check

        with patch(
            "app.services.classification_service.classify_sensitivity",
            side_effect=ValueError("Dataset 999 not found"),
        ):
            resp = client.post("/api/v1/ai/classify/999")

        assert resp.status_code == 404

    def test_classify_service_unexpected_error_returns_500(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = MagicMock()  # dataset exists

        with patch(
            "app.services.classification_service.classify_sensitivity",
            side_effect=RuntimeError("DB connection lost"),
        ):
            resp = client.post("/api/v1/ai/classify/1")

        assert resp.status_code == 500
        mock_db.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# PATCH /api/v1/ai/classify/{classification_id}/review
# ---------------------------------------------------------------------------


class TestReviewEndpoint:
    _REVIEW_BODY = {
        "classification_id": 1,
        "review_status": "approved",
    }
    _REVIEW_WITH_OVERRIDE = {
        "classification_id": 1,
        "review_status": "approved",
        "override_label": "restricted",
    }

    def test_review_success(self, client: TestClient, mock_db: MagicMock):
        classification = _make_classification_response()

        with patch(
            "app.services.classification_service.review_classification",
            return_value=classification,
        ):
            resp = client.patch("/api/v1/ai/classify/1/review", json=self._REVIEW_BODY)

        assert resp.status_code == 200
        body = resp.json()
        assert body["review_status"] == "approved"
        mock_db.commit.assert_called_once()

    def test_review_with_override_label_success(self, client: TestClient, mock_db: MagicMock):
        classification = _make_classification_response()
        classification.label = "restricted"
        classification.review_status = "approved"

        with patch(
            "app.services.classification_service.review_classification",
            return_value=classification,
        ):
            resp = client.patch("/api/v1/ai/classify/1/review", json=self._REVIEW_WITH_OVERRIDE)

        assert resp.status_code == 200
        assert resp.json()["label"] == "restricted"

    def test_review_classification_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        with patch(
            "app.services.classification_service.review_classification",
            side_effect=ValueError("Classification 999 not found"),
        ):
            resp = client.patch("/api/v1/ai/classify/999/review", json=self._REVIEW_BODY)

        assert resp.status_code == 404

    def test_review_unexpected_error_returns_500(self, client: TestClient, mock_db: MagicMock):
        with patch(
            "app.services.classification_service.review_classification",
            side_effect=RuntimeError("Unexpected DB error"),
        ):
            resp = client.patch("/api/v1/ai/classify/1/review", json=self._REVIEW_BODY)

        assert resp.status_code == 500
        mock_db.rollback.assert_called_once()
