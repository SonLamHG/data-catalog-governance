"""Unit tests for classification_service.

Tests cover pure functions (no DB, no OpenAI calls) and the main
classify_sensitivity() orchestrator with mocked external dependencies.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services.classification_service import (
    CONFIDENCE_REVIEW_THRESHOLD,
    _build_user_prompt,
    _llm_classify,
    _make_rules_only_result,
    _merge_results,
    _run_rules_precheck,
    classify_sensitivity,
    review_classification,
)
from tests.conftest import make_column, make_dataset


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_classification(
    id: int = 10,
    dataset_id: int = 1,
    label: str = "confidential",
    confidence: float = 0.95,
    review_status: str = "approved",
):
    c = MagicMock()
    c.id = id
    c.dataset_id = dataset_id
    c.label = label
    c.confidence = confidence
    c.review_status = review_status
    c.reviewed_by = None
    return c


# ---------------------------------------------------------------------------
# _run_rules_precheck
# ---------------------------------------------------------------------------


class TestRunRulesPrecheck:
    def test_restricted_card_number(self):
        ds = make_dataset(source_system="PAYMENTS")
        cols = [make_column("card_number"), make_column("order_id")]
        label, confidence, signals = _run_rules_precheck(ds, cols)
        assert label == "restricted"
        assert confidence == 0.85
        assert any("card_number" in s for s in signals)

    def test_restricted_cvv(self):
        ds = make_dataset()
        cols = [make_column("cvv_code"), make_column("amount")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_restricted_bank_account(self):
        ds = make_dataset()
        cols = [make_column("bank_account_no")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_confidential_email(self):
        ds = make_dataset()
        cols = [make_column("email"), make_column("order_id")]
        label, confidence, signals = _run_rules_precheck(ds, cols)
        assert label == "confidential"
        assert confidence == 0.85
        assert any("email" in s for s in signals)

    def test_confidential_phone(self):
        ds = make_dataset()
        cols = [make_column("phone_number")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_confidential_date_of_birth(self):
        ds = make_dataset()
        cols = [make_column("date_of_birth"), make_column("customer_id")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_confidential_card_last4(self):
        ds = make_dataset()
        cols = [make_column("card_last4")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_confidential_full_name(self):
        ds = make_dataset()
        cols = [make_column("full_name"), make_column("product_id")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_internal_crm_source_system(self):
        ds = make_dataset(source_system="CRM")
        cols = [make_column("order_count"), make_column("segment")]
        label, confidence, signals = _run_rules_precheck(ds, cols)
        assert label == "internal"
        assert confidence == 0.65
        assert any("CRM" in s for s in signals)

    def test_internal_oms_source_system(self):
        ds = make_dataset(source_system="OMS")
        cols = [make_column("product_id"), make_column("quantity")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "internal"

    def test_internal_erp_source_system(self):
        ds = make_dataset(source_system="ERP")
        cols = [make_column("budget")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "internal"

    def test_source_system_lowercase_normalized(self):
        ds = make_dataset(source_system="crm")
        cols = [make_column("metric")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "internal"

    def test_public_no_signals(self):
        ds = make_dataset(source_system="WAREHOUSE")
        cols = [make_column("product_id"), make_column("category"), make_column("stock")]
        label, confidence, signals = _run_rules_precheck(ds, cols)
        assert label == "public"
        assert confidence == 0.60
        assert signals == []

    def test_restricted_takes_priority_over_confidential(self):
        ds = make_dataset()
        cols = [make_column("email"), make_column("card_number")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_signal_detected_in_column_description(self):
        ds = make_dataset()
        cols = [make_column("col1", description="Customer email address")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_internal_source_system_does_not_override_confidential(self):
        ds = make_dataset(source_system="CRM")
        cols = [make_column("email")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_empty_columns(self):
        ds = make_dataset(source_system="WAREHOUSE")
        label, confidence, signals = _run_rules_precheck(ds, [])
        assert label == "public"
        assert signals == []

    def test_restricted_ssn(self):
        ds = make_dataset()
        cols = [make_column("ssn")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_restricted_account_number(self):
        ds = make_dataset()
        cols = [make_column("account_number")]
        label, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_internal_hris_source_system(self):
        ds = make_dataset(source_system="HRIS")
        cols = [make_column("employee_id"), make_column("department")]
        label, confidence, signals = _run_rules_precheck(ds, cols)
        assert label == "internal"
        assert confidence == 0.65
        assert any("HRIS" in s for s in signals)

    def test_non_internal_source_stays_public(self):
        ds = make_dataset(source_system="ANALYTICS")
        cols = [make_column("total_views"), make_column("click_count")]
        label, _, signals = _run_rules_precheck(ds, cols)
        assert label == "public"
        assert signals == []


# ---------------------------------------------------------------------------
# _merge_results
# ---------------------------------------------------------------------------


class TestMergeResults:
    def test_llm_higher_label_accepted(self):
        result = _merge_results(
            "internal",
            {"label": "confidential", "confidence": 0.90, "explanation": "Has PII", "evidence": ["email found"]},
        )
        assert result["label"] == "confidential"
        assert result["confidence"] == 0.90
        assert result["explanation"] == "Has PII"

    def test_llm_same_label_accepted(self):
        result = _merge_results(
            "confidential",
            {"label": "confidential", "confidence": 0.95, "explanation": "Confirmed", "evidence": []},
        )
        assert result["label"] == "confidential"
        assert result["confidence"] == 0.95

    def test_llm_lower_label_overridden_to_rules_floor(self):
        result = _merge_results(
            "confidential",
            {"label": "public", "confidence": 0.80, "explanation": "Looks safe", "evidence": []},
        )
        assert result["label"] == "confidential"
        assert result["confidence"] <= 0.75
        assert "Điều chỉnh bởi rules" in result["explanation"]
        assert "'public'" in result["explanation"]

    def test_llm_cannot_downgrade_restricted_to_internal(self):
        result = _merge_results(
            "restricted",
            {"label": "internal", "confidence": 0.70, "explanation": "Seems internal", "evidence": []},
        )
        assert result["label"] == "restricted"

    def test_confidence_capped_at_075_on_conflict(self):
        result = _merge_results(
            "restricted",
            {"label": "public", "confidence": 0.99, "explanation": "All good", "evidence": []},
        )
        assert result["confidence"] <= 0.75

    def test_evidence_preserved_on_override(self):
        evidence = ["Some evidence item"]
        result = _merge_results(
            "confidential",
            {"label": "public", "confidence": 0.80, "explanation": "ok", "evidence": evidence},
        )
        assert result["evidence"] == evidence

    def test_llm_restricted_from_confidential_floor_accepted(self):
        result = _merge_results(
            "confidential",
            {"label": "restricted", "confidence": 0.92, "explanation": "Has card data", "evidence": ["card_number"]},
        )
        assert result["label"] == "restricted"
        assert result["confidence"] == 0.92


# ---------------------------------------------------------------------------
# _make_rules_only_result
# ---------------------------------------------------------------------------


class TestMakeRulesOnlyResult:
    def test_returns_all_required_keys(self):
        result = _make_rules_only_result("confidential", 0.85, ["email found"])
        assert set(result.keys()) == {"label", "confidence", "explanation", "evidence"}

    @pytest.mark.parametrize("label", ["public", "internal", "confidential", "restricted"])
    def test_label_propagated(self, label):
        result = _make_rules_only_result(label, 0.7, [])
        assert result["label"] == label

    def test_empty_signals_gets_default_evidence(self):
        result = _make_rules_only_result("public", 0.6, [])
        assert len(result["evidence"]) > 0

    def test_signals_used_as_evidence(self):
        signals = ["Phát hiện tín hiệu email", "Phát hiện tín hiệu phone"]
        result = _make_rules_only_result("confidential", 0.85, signals)
        assert result["evidence"] == signals

    def test_confidence_propagated(self):
        result = _make_rules_only_result("internal", 0.65, [])
        assert result["confidence"] == 0.65

    def test_explanation_mentions_rules(self):
        result = _make_rules_only_result("public", 0.6, [])
        assert "rules" in result["explanation"].lower()


# ---------------------------------------------------------------------------
# _build_user_prompt
# ---------------------------------------------------------------------------


class TestBuildUserPrompt:
    def test_contains_dataset_name(self):
        ds = make_dataset(name="crm_customers", source_system="CRM", business_description="CRM data")
        prompt = _build_user_prompt(ds, [make_column("email")])
        assert "crm_customers" in prompt

    def test_contains_source_system(self):
        ds = make_dataset(source_system="OMS")
        prompt = _build_user_prompt(ds, [])
        assert "OMS" in prompt

    def test_placeholder_when_no_business_description(self):
        ds = make_dataset(business_description=None)
        prompt = _build_user_prompt(ds, [])
        assert "Chưa có mô tả business" in prompt

    def test_business_description_included(self):
        ds = make_dataset(business_description="Bảng khách hàng CRM")
        prompt = _build_user_prompt(ds, [])
        assert "Bảng khách hàng CRM" in prompt

    def test_column_names_in_prompt(self):
        ds = make_dataset()
        prompt = _build_user_prompt(ds, [make_column("email"), make_column("phone")])
        assert "email" in prompt
        assert "phone" in prompt

    def test_no_source_system_uses_placeholder(self):
        ds = make_dataset(source_system=None)
        ds.source_system = None
        prompt = _build_user_prompt(ds, [])
        assert "Không rõ" in prompt


# ---------------------------------------------------------------------------
# _llm_classify
# ---------------------------------------------------------------------------


class TestLlmClassify:
    def test_returns_none_when_no_api_key(self):
        ds = make_dataset()
        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            result = _llm_classify(ds, [])
        assert result is None

    def test_returns_llm_result_when_api_key_present(self):
        ds = make_dataset()
        cols = [make_column("email")]
        llm_response = {
            "label": "confidential",
            "confidence": 0.90,
            "explanation": "Has email column",
            "evidence": ["email found"],
        }
        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", return_value=llm_response):
            mock_settings.OPENAI_API_KEY = "sk-test"
            result = _llm_classify(ds, cols)
        assert result == llm_response

    def test_propagates_exception_from_call_structured(self):
        ds = make_dataset()
        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", side_effect=ValueError("parse error")):
            mock_settings.OPENAI_API_KEY = "sk-test"
            with pytest.raises(ValueError, match="parse error"):
                _llm_classify(ds, [])


# ---------------------------------------------------------------------------
# classify_sensitivity (integration — mocked DB and OpenAI)
# ---------------------------------------------------------------------------


class TestClassifySensitivity:
    def _setup_db(self, dataset, mock_db):
        mock_db.get.return_value = dataset
        return mock_db

    def test_raises_if_dataset_not_found(self, mock_db):
        mock_db.get.return_value = None
        with pytest.raises(ValueError, match="not found"):
            classify_sensitivity(mock_db, dataset_id=999)

    def test_rules_only_when_no_api_key(self, mock_db):
        ds = make_dataset(source_system="CRM")
        ds.columns = [make_column("email")]
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            result = classify_sensitivity(mock_db, dataset_id=1)

        mock_db.add.assert_called_once()
        added = mock_db.add.call_args[0][0]
        assert added.label == "confidential"
        assert added.model_version == "rules-v1"
        assert added.prompt_version == "rules-v1"

    def test_llm_result_used_when_api_key_present(self, mock_db):
        ds = make_dataset(source_system="CRM")
        ds.columns = [make_column("segment")]
        self._setup_db(ds, mock_db)

        llm_response = {
            "label": "confidential",
            "confidence": 0.92,
            "explanation": "LLM says confidential",
            "evidence": ["some evidence"],
        }

        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", return_value=llm_response):
            mock_settings.OPENAI_API_KEY = "sk-test"
            result = classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.label == "confidential"
        assert added.model_version == "gpt-4o"
        assert added.prompt_version == "classification-v1"

    def test_review_status_pending_when_low_confidence(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("product_id")]
        self._setup_db(ds, mock_db)

        llm_response = {
            "label": "internal",
            "confidence": 0.55,  # below threshold
            "explanation": "Uncertain",
            "evidence": [],
        }

        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", return_value=llm_response):
            mock_settings.OPENAI_API_KEY = "sk-test"
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.review_status == "pending"

    def test_review_status_approved_at_threshold(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("product_id")]
        self._setup_db(ds, mock_db)

        llm_response = {
            "label": "public",
            "confidence": CONFIDENCE_REVIEW_THRESHOLD,  # exactly at threshold = approved
            "explanation": "Public data",
            "evidence": [],
        }

        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", return_value=llm_response):
            mock_settings.OPENAI_API_KEY = "sk-test"
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.review_status == "approved"

    def test_fallback_to_rules_on_llm_error(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("email")]
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", side_effect=RuntimeError("API down")):
            mock_settings.OPENAI_API_KEY = "sk-test"
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.model_version == "rules-v1"
        assert added.label == "confidential"  # rules still detected email

    def test_dataset_sensitivity_level_updated(self, mock_db):
        ds = make_dataset(source_system="CRM")
        ds.columns = [make_column("email")]
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            classify_sensitivity(mock_db, dataset_id=1)

        assert ds.sensitivity_level == "confidential"

    def test_db_flush_called(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = []
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            classify_sensitivity(mock_db, dataset_id=1)

        mock_db.flush.assert_called_once()

    def test_rules_floor_enforced_when_llm_downgrades(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("email")]  # rules → confidential
        self._setup_db(ds, mock_db)

        llm_response = {
            "label": "public",  # LLM underestimates
            "confidence": 0.80,
            "explanation": "Seems safe",
            "evidence": [],
        }

        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", return_value=llm_response):
            mock_settings.OPENAI_API_KEY = "sk-test"
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.label == "confidential"  # rules floor enforced
        assert added.confidence <= 0.75

    def test_evidence_json_stored_in_record(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("email")]
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert isinstance(added.evidence_json, list)
        assert len(added.evidence_json) > 0

    def test_explanation_stored_in_record(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("email")]
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert isinstance(added.explanation, str)
        assert len(added.explanation) > 0


# ---------------------------------------------------------------------------
# review_classification
# ---------------------------------------------------------------------------


class TestReviewClassification:
    def test_raises_if_classification_not_found(self, mock_db):
        mock_db.get.return_value = None
        with pytest.raises(ValueError, match="not found"):
            review_classification(mock_db, 999, "approved", reviewer_id=1)

    def test_updates_review_status(self, mock_db):
        classification = _make_classification(review_status="pending")
        mock_db.get.return_value = classification

        review_classification(mock_db, classification.id, "approved", reviewer_id=5)

        assert classification.review_status == "approved"
        assert classification.reviewed_by == 5

    def test_override_label_updates_classification(self, mock_db):
        classification = _make_classification(label="internal", dataset_id=1)
        dataset = make_dataset(id=1, sensitivity_level="internal")

        def db_get(model, pk):
            from app.models.sensitivity import SensitivityClassification
            from app.models.dataset import Dataset
            if model is SensitivityClassification or str(model) == str(type(classification)):
                return classification
            return dataset

        mock_db.get.side_effect = db_get

        review_classification(
            mock_db, classification.id, "approved", reviewer_id=2, override_label="confidential"
        )

        assert classification.label == "confidential"

    def test_flush_called_after_review(self, mock_db):
        classification = _make_classification()
        mock_db.get.return_value = classification

        review_classification(mock_db, classification.id, "rejected", reviewer_id=1)

        mock_db.flush.assert_called_once()

    def test_dataset_sensitivity_level_updated_on_override(self, mock_db):
        classification = _make_classification(label="internal", dataset_id=1)
        dataset = make_dataset(id=1, sensitivity_level="internal")

        def db_get(model, pk):
            from app.models.sensitivity import SensitivityClassification
            from app.models.dataset import Dataset
            if model is SensitivityClassification:
                return classification
            if model is Dataset:
                return dataset
            return None

        mock_db.get.side_effect = db_get

        review_classification(
            mock_db, classification.id, "approved", reviewer_id=3, override_label="confidential"
        )

        assert dataset.sensitivity_level == "confidential"
