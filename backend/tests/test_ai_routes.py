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


# ---------------------------------------------------------------------------
# POST /api/v1/ai/classify-batch
# ---------------------------------------------------------------------------


class TestBatchClassifyEndpoint:
    def test_classify_batch_all_success(self, client: TestClient, mock_db: MagicMock):
        """All datasets in batch are classified successfully."""
        c1 = _make_classification_response()
        c2 = _make_classification_response()
        c2.id = 2
        c2.dataset_id = 2
        c2.label = "public"

        mock_db.get.return_value = MagicMock()  # all datasets exist
        call_count = 0

        def side_effect(_db, dataset_id):
            nonlocal call_count
            call_count += 1
            return c1 if dataset_id == 1 else c2

        with patch("app.services.classification_service.classify_sensitivity", side_effect=side_effect):
            resp = client.post("/api/v1/ai/classify-batch", json={"dataset_ids": [1, 2]})

        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 2
        assert all(item["success"] for item in body)
        assert body[0]["dataset_id"] == 1
        assert body[0]["result"]["label"] == "confidential"
        assert body[1]["dataset_id"] == 2

    def test_classify_batch_partial_failure(self, client: TestClient, mock_db: MagicMock):
        """One dataset fails, rest succeed — partial errors reported per item."""
        c1 = _make_classification_response()
        mock_db.get.return_value = MagicMock()

        def side_effect(_db, dataset_id):
            if dataset_id == 2:
                raise RuntimeError("DB timeout on dataset 2")
            return c1

        with patch("app.services.classification_service.classify_sensitivity", side_effect=side_effect):
            resp = client.post("/api/v1/ai/classify-batch", json={"dataset_ids": [1, 2]})

        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 2
        assert body[0]["success"] is True
        assert body[0]["result"] is not None
        assert body[1]["success"] is False
        assert body[1]["result"] is None
        assert "DB timeout" in body[1]["error"]

    def test_classify_batch_dataset_not_found(self, client: TestClient, mock_db: MagicMock):
        """Non-existent dataset_id reported as failure in the batch item."""
        mock_db.get.return_value = None  # dataset doesn't exist

        resp = client.post("/api/v1/ai/classify-batch", json={"dataset_ids": [999]})

        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 1
        assert body[0]["success"] is False
        assert body[0]["error"] == "Dataset not found"

    def test_classify_batch_exceeds_limit_returns_400(self, client: TestClient, mock_db: MagicMock):
        """Batch of more than 20 datasets returns 400."""
        resp = client.post(
            "/api/v1/ai/classify-batch",
            json={"dataset_ids": list(range(1, 22))},  # 21 items
        )

        assert resp.status_code == 400
        assert "20" in resp.json()["detail"]

    def test_classify_batch_empty_list_returns_empty(self, client: TestClient, mock_db: MagicMock):
        """Empty dataset_ids list returns an empty result list."""
        resp = client.post("/api/v1/ai/classify-batch", json={"dataset_ids": []})

        assert resp.status_code == 200
        assert resp.json() == []

    def test_classify_batch_commits_per_dataset(self, client: TestClient, mock_db: MagicMock):
        """Commit is called for each successfully classified dataset."""
        c = _make_classification_response()
        mock_db.get.return_value = MagicMock()

        with patch("app.services.classification_service.classify_sensitivity", return_value=c):
            resp = client.post("/api/v1/ai/classify-batch", json={"dataset_ids": [1, 2, 3]})

        assert resp.status_code == 200
        assert mock_db.commit.call_count == 3


# ---------------------------------------------------------------------------
# POST /api/v1/ai/suggest-metadata
# ---------------------------------------------------------------------------


class TestSuggestMetadataEndpoint:
    """The endpoint is stateless: no Dataset row needed. We always test the
    fallback path (no LLM) explicitly so the test stays hermetic, then mock
    the LLM-path service to verify the contract is forwarded correctly."""

    def _payload(self) -> dict:
        return {
            "source_table": "public.orders",
            "source_system": "OMS",
            "columns": [
                {"name": "order_id", "data_type": "int8", "nullable": False},
                {"name": "customer_email", "data_type": "text", "nullable": True},
                {"name": "total_amount", "data_type": "numeric", "nullable": True},
            ],
        }

    def test_suggest_metadata_llm_path(self, client: TestClient):
        """When suggest_service returns LLM output, endpoint forwards it."""
        fake = {
            "dataset_name": "ecom_orders",
            "description": "Bảng đơn hàng từ OMS.",
            "business_description": "Theo dõi doanh thu và đơn hàng theo ngày.",
            "tags": ["orders", "sales", "ecommerce"],
            "suggested_owner_team": "commerce-ops",
            "source": "llm",
        }
        with patch(
            "app.services.suggest_service.suggest_metadata",
            return_value=fake,
        ):
            resp = client.post("/api/v1/ai/suggest-metadata", json=self._payload())

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["dataset_name"] == "ecom_orders"
        assert body["tags"] == ["orders", "sales", "ecommerce"]
        assert body["source"] == "llm"

    def test_suggest_metadata_fallback_path(self, client: TestClient):
        """When OPENAI_API_KEY is empty, the service returns 'fallback' shape.
        We invoke the real fallback by patching settings.OPENAI_API_KEY = '' so
        the service short-circuits to its heuristic — proves the endpoint is
        always usable even without an LLM."""
        from app.core.config import settings

        with patch.object(settings, "OPENAI_API_KEY", ""):
            resp = client.post("/api/v1/ai/suggest-metadata", json=self._payload())

        assert resp.status_code == 200, resp.text
        body = resp.json()
        # Heuristic derives name from source_table tail
        assert body["dataset_name"] == "orders"
        assert body["source"] == "fallback"
        assert len(body["tags"]) >= 1

    def test_suggest_metadata_requires_columns(self, client: TestClient):
        """Empty columns list should be rejected by Pydantic validation."""
        bad = self._payload()
        bad["columns"] = []
        resp = client.post("/api/v1/ai/suggest-metadata", json=bad)
        assert resp.status_code == 422

    def test_suggest_metadata_minimum_payload(self, client: TestClient):
        """source_system is optional — endpoint should accept payload without it."""
        from app.core.config import settings

        minimal = {
            "source_table": "customers",
            "columns": [{"name": "id"}, {"name": "email"}],
        }
        with patch.object(settings, "OPENAI_API_KEY", ""):
            resp = client.post("/api/v1/ai/suggest-metadata", json=minimal)
        assert resp.status_code == 200, resp.text
        assert resp.json()["dataset_name"] == "customers"
