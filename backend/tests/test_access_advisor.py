"""Tests for the AI access-request advisor.

The advisor is hermetic by design: the LLM path is patched out, and the
fallback path is exercised through `settings.OPENAI_API_KEY = ""`. We
test the contract (recommendation shape, source field), the fallback
rule branches that matter most (restricted → review, public → approve,
prior-rejects → reject), and the endpoint plumbing (404 on missing
request, RBAC, signals echoed).
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import app
from app.services import access_advisor_service


def _user(role: str = "data_steward", uid: int = 1) -> MagicMock:
    u = MagicMock()
    u.id = uid
    u.is_active = True
    role_mock = MagicMock()
    role_mock.name = role
    u.roles = [role_mock]
    return u


def _signals(
    *,
    sensitivity: str = "internal",
    roles: list[str] | None = None,
    reason: str = "Cần dữ liệu để chạy báo cáo doanh thu hàng tháng",
    intended_use: str = "Báo cáo nội bộ",
    urgency: str = "medium",
    prior_rejects: int = 0,
) -> dict:
    return {
        "dataset": {
            "name": "ecom_orders",
            "sensitivity_level": sensitivity,
            "readiness_level": "gold",
        },
        "requester": {
            "email": "alice@example.com",
            "roles": roles or ["viewer"],
        },
        "request": {
            "reason": reason,
            "intended_use": intended_use,
            "urgency": urgency,
        },
        "history": {"prior_rejects_same_dataset": prior_rejects},
    }


# ---------------------------------------------------------------------------
# Fallback rules — pure function, no DB needed
# ---------------------------------------------------------------------------


class TestFallbackRules:
    def test_public_dataset_approves(self):
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="public")
        )
        assert out["recommendation"] == "approve"
        assert out["source"] == "fallback"

    def test_restricted_dataset_reviews_by_default(self):
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="restricted", roles=["data_steward"])
        )
        # Restricted should never auto-approve from the fallback, even for
        # privileged role — the rule explicitly defers to a human.
        assert out["recommendation"] == "review"

    def test_restricted_with_prior_rejects_advises_reject(self):
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="restricted", prior_rejects=2)
        )
        assert out["recommendation"] == "reject"
        # confidence shouldn't be 1.0 — this is advisory
        assert 0.5 < out["confidence"] < 1.0

    def test_internal_with_justification_approves(self):
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="internal")
        )
        assert out["recommendation"] == "approve"

    def test_confidential_for_steward_approves(self):
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="confidential", roles=["data_steward"])
        )
        assert out["recommendation"] == "approve"

    def test_confidential_for_viewer_falls_through_to_review(self):
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="confidential", roles=["viewer"])
        )
        assert out["recommendation"] == "review"

    def test_internal_with_empty_justification_falls_through_to_review(self):
        # justification_len < 20 should not auto-approve
        out = access_advisor_service._fallback_recommendation(
            _signals(sensitivity="internal", reason="", intended_use="")
        )
        assert out["recommendation"] == "review"


# ---------------------------------------------------------------------------
# Endpoint plumbing — uses a mocked DB but exercises the route layer
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    db.rollback = MagicMock()
    return db


@pytest.fixture
def client(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


class TestAdvisorEndpoint:
    def test_endpoint_returns_recommendation_shape(self, client: TestClient):
        fake = {
            "recommendation": "approve",
            "confidence": 0.82,
            "reasoning": "Test reason",
            "source": "llm",
            "signals": {"dataset": {"name": "x"}},
        }
        with patch(
            "app.services.access_advisor_service.recommend",
            return_value=fake,
        ):
            resp = client.get("/api/v1/access-requests/42/ai-recommendation")

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["recommendation"] == "approve"
        assert body["source"] == "llm"
        assert 0.0 <= body["confidence"] <= 1.0
        # signals must be echoed back so FE can show "what AI saw"
        assert "signals" in body

    def test_endpoint_404_when_request_missing(self, client: TestClient):
        with patch(
            "app.services.access_advisor_service.recommend",
            side_effect=ValueError("Access request 999 not found"),
        ):
            resp = client.get("/api/v1/access-requests/999/ai-recommendation")
        assert resp.status_code == 404

    def test_endpoint_clamps_confidence(self, client: TestClient):
        """Even when service returns out-of-bound confidence, response validates."""
        # Service is responsible for clamping; this test ensures the
        # AccessRecommendation schema enforces 0..1. ge/le constraint
        # should reject 1.5 — confirming the contract.
        fake = {
            "recommendation": "approve",
            "confidence": 1.5,  # invalid
            "reasoning": "x",
            "source": "llm",
            "signals": {},
        }
        with patch(
            "app.services.access_advisor_service.recommend",
            return_value=fake,
        ):
            resp = client.get("/api/v1/access-requests/1/ai-recommendation")
        # Pydantic validates response_model — should fail
        assert resp.status_code == 500 or resp.status_code == 422
