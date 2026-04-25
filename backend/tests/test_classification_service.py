"""Unit tests for classification_service.

Tests cover pure functions (no DB, no OpenAI calls) and the main
classify_sensitivity() orchestrator with mocked external dependencies.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services.classification_service import (
    CONFIDENCE_REVIEW_THRESHOLD,
    _build_user_prompt,
    _get_applicable_regulations,
    _get_handling_instructions,
    _get_iso_controls,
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


def _llm_resp(label="confidential", confidence=0.92, pdc="personal_data"):
    """Build a minimal LLM response dict with all required fields."""
    return {
        "label": label,
        "confidence": confidence,
        "explanation": "LLM explanation",
        "evidence": ["some evidence"],
        "personal_data_category": pdc,
    }


# ---------------------------------------------------------------------------
# _run_rules_precheck
# ---------------------------------------------------------------------------


class TestRunRulesPrecheck:
    def test_restricted_card_number(self):
        ds = make_dataset(source_system="PAYMENTS")
        cols = [make_column("card_number"), make_column("order_id")]
        label, confidence, signals, pdc = _run_rules_precheck(ds, cols)
        assert label == "restricted"
        assert confidence == 0.85
        assert any("card_number" in s for s in signals)

    def test_restricted_cvv(self):
        ds = make_dataset()
        cols = [make_column("cvv_code"), make_column("amount")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_restricted_bank_account(self):
        ds = make_dataset()
        cols = [make_column("bank_account_no")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_confidential_email(self):
        ds = make_dataset()
        cols = [make_column("email"), make_column("order_id")]
        label, confidence, signals, pdc = _run_rules_precheck(ds, cols)
        assert label == "confidential"
        assert confidence == 0.85
        assert any("email" in s for s in signals)

    def test_confidential_phone(self):
        ds = make_dataset()
        cols = [make_column("phone_number")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_confidential_date_of_birth(self):
        ds = make_dataset()
        cols = [make_column("date_of_birth"), make_column("customer_id")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_confidential_card_last4(self):
        ds = make_dataset()
        cols = [make_column("card_last4")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_confidential_full_name(self):
        ds = make_dataset()
        cols = [make_column("full_name"), make_column("product_id")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_internal_crm_source_system(self):
        ds = make_dataset(source_system="CRM")
        cols = [make_column("order_count"), make_column("segment")]
        label, confidence, signals, pdc = _run_rules_precheck(ds, cols)
        assert label == "internal"
        assert confidence == 0.65
        assert any("CRM" in s for s in signals)

    def test_internal_oms_source_system(self):
        ds = make_dataset(source_system="OMS")
        cols = [make_column("product_id"), make_column("quantity")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "internal"

    def test_internal_erp_source_system(self):
        ds = make_dataset(source_system="ERP")
        cols = [make_column("budget")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "internal"

    def test_source_system_lowercase_normalized(self):
        ds = make_dataset(source_system="crm")
        cols = [make_column("metric")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "internal"

    def test_public_no_signals(self):
        ds = make_dataset(source_system="WAREHOUSE")
        cols = [make_column("product_id"), make_column("category"), make_column("stock")]
        label, confidence, signals, pdc = _run_rules_precheck(ds, cols)
        assert label == "public"
        assert confidence == 0.60
        assert signals == []

    def test_restricted_takes_priority_over_confidential(self):
        ds = make_dataset()
        cols = [make_column("email"), make_column("card_number")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_signal_detected_in_column_description(self):
        ds = make_dataset()
        cols = [make_column("col1", description="Customer email address")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_internal_source_system_does_not_override_confidential(self):
        ds = make_dataset(source_system="CRM")
        cols = [make_column("email")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "confidential"

    def test_empty_columns(self):
        ds = make_dataset(source_system="WAREHOUSE")
        label, confidence, signals, pdc = _run_rules_precheck(ds, [])
        assert label == "public"
        assert signals == []

    def test_restricted_ssn(self):
        ds = make_dataset()
        cols = [make_column("ssn")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_restricted_account_number(self):
        ds = make_dataset()
        cols = [make_column("account_number")]
        label, _, _, _ = _run_rules_precheck(ds, cols)
        assert label == "restricted"

    def test_internal_hris_source_system(self):
        ds = make_dataset(source_system="HRIS")
        cols = [make_column("employee_id"), make_column("department")]
        label, confidence, signals, pdc = _run_rules_precheck(ds, cols)
        assert label == "internal"
        assert confidence == 0.65
        assert any("HRIS" in s for s in signals)

    def test_non_internal_source_stays_public(self):
        ds = make_dataset(source_system="ANALYTICS")
        cols = [make_column("total_views"), make_column("click_count")]
        label, _, signals, _ = _run_rules_precheck(ds, cols)
        assert label == "public"
        assert signals == []


# ---------------------------------------------------------------------------
# New PII signals (ISO/IEC 27701 §7.4 special categories)
# ---------------------------------------------------------------------------


class TestNewPiiSignals:
    """ISO/IEC 27701 §7.4 special-category signals added in classification-v2."""

    # --- Health / Medical → restricted ---
    def test_restricted_health(self):
        cols = [make_column("health_status")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_medical(self):
        cols = [make_column("medical_record_id")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_diagnosis(self):
        cols = [make_column("diagnosis_code")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_patient(self):
        cols = [make_column("patient_id")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_disability(self):
        cols = [make_column("disability_flag")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_mental_health(self):
        cols = [make_column("mental_health_score")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    # --- Biometric / Genetic → restricted ---
    def test_restricted_biometric(self):
        cols = [make_column("biometric_hash")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_fingerprint(self):
        cols = [make_column("fingerprint_data")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_dna(self):
        cols = [make_column("dna_profile")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_genetic(self):
        cols = [make_column("genetic_marker")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    # --- Criminal records → restricted ---
    def test_restricted_criminal_record(self):
        cols = [make_column("criminal_record")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    def test_restricted_conviction(self):
        cols = [make_column("conviction_status")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "restricted"

    # --- Demographic special categories → confidential ---
    def test_confidential_race(self):
        cols = [make_column("race")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "confidential"

    def test_confidential_ethnicity(self):
        cols = [make_column("ethnicity")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "confidential"

    def test_confidential_religion(self):
        cols = [make_column("religion")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "confidential"

    def test_confidential_sexual_orientation(self):
        cols = [make_column("sexual_orientation")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "confidential"

    def test_confidential_trade_union(self):
        cols = [make_column("trade_union")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "confidential"

    def test_confidential_political_view(self):
        cols = [make_column("political_view")]
        label, _, _, _ = _run_rules_precheck(make_dataset(), cols)
        assert label == "confidential"


# ---------------------------------------------------------------------------
# PersonalDataCategory detection (ISO/IEC 27701)
# ---------------------------------------------------------------------------


class TestPersonalDataCategory:
    def test_none_for_public_data(self):
        ds, cols = make_dataset(), [make_column("product_id")]
        _, _, _, pdc = _run_rules_precheck(ds, cols)
        assert pdc == "none"

    def test_personal_data_for_email(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("email")])
        assert pdc == "personal_data"

    def test_personal_data_for_phone(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("phone_number")])
        assert pdc == "personal_data"

    def test_personal_data_for_ssn(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("ssn")])
        assert pdc == "personal_data"

    def test_personal_data_for_full_name(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("full_name")])
        assert pdc == "personal_data"

    def test_sensitive_pd_for_health(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("health_status")])
        assert pdc == "sensitive_personal_data"

    def test_sensitive_pd_for_biometric(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("biometric_id")])
        assert pdc == "sensitive_personal_data"

    def test_sensitive_pd_for_race(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("race")])
        assert pdc == "sensitive_personal_data"

    def test_sensitive_pd_for_religion(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("religion")])
        assert pdc == "sensitive_personal_data"

    def test_sensitive_pd_for_criminal_record(self):
        _, _, _, pdc = _run_rules_precheck(make_dataset(), [make_column("criminal_record")])
        assert pdc == "sensitive_personal_data"

    def test_sensitive_pd_takes_priority_over_standard_pd(self):
        # dataset has both email (standard PD) and health (sensitive PD)
        cols = [make_column("email"), make_column("health_score")]
        _, _, _, pdc = _run_rules_precheck(make_dataset(), cols)
        assert pdc == "sensitive_personal_data"

    def test_internal_source_system_no_pd_signals_stays_none(self):
        ds = make_dataset(source_system="CRM")
        cols = [make_column("order_count")]
        _, _, _, pdc = _run_rules_precheck(ds, cols)
        assert pdc == "none"


# ---------------------------------------------------------------------------
# _merge_results
# ---------------------------------------------------------------------------


class TestMergeResults:
    def test_llm_higher_label_accepted(self):
        result = _merge_results(
            "internal",
            "none",
            _llm_resp("confidential", 0.90, "personal_data"),
        )
        assert result["label"] == "confidential"
        assert result["confidence"] == 0.90
        assert result["explanation"] == "LLM explanation"

    def test_llm_same_label_accepted(self):
        result = _merge_results(
            "confidential",
            "none",
            _llm_resp("confidential", 0.95, "personal_data"),
        )
        assert result["label"] == "confidential"
        assert result["confidence"] == 0.95

    def test_llm_lower_label_overridden_to_rules_floor(self):
        result = _merge_results(
            "confidential",
            "none",
            _llm_resp("public", 0.80, "none"),
        )
        assert result["label"] == "confidential"
        assert result["confidence"] <= 0.75
        assert "Điều chỉnh bởi rules" in result["explanation"]
        assert "'public'" in result["explanation"]

    def test_llm_cannot_downgrade_restricted_to_internal(self):
        result = _merge_results(
            "restricted",
            "personal_data",
            _llm_resp("internal", 0.70, "none"),
        )
        assert result["label"] == "restricted"

    def test_confidence_capped_at_075_on_conflict(self):
        result = _merge_results(
            "restricted",
            "none",
            _llm_resp("public", 0.99, "none"),
        )
        assert result["confidence"] <= 0.75

    def test_evidence_preserved_on_override(self):
        resp = _llm_resp("public", 0.80, "none")
        resp["evidence"] = ["Some evidence item"]
        result = _merge_results("confidential", "none", resp)
        assert result["evidence"] == ["Some evidence item"]

    def test_llm_restricted_from_confidential_floor_accepted(self):
        result = _merge_results(
            "confidential",
            "personal_data",
            _llm_resp("restricted", 0.92, "personal_data"),
        )
        assert result["label"] == "restricted"
        assert result["confidence"] == 0.92


# ---------------------------------------------------------------------------
# PersonalDataCategory merge logic
# ---------------------------------------------------------------------------


class TestMergeResultsPdc:
    def test_rules_sensitive_pd_wins_over_llm_none(self):
        result = _merge_results(
            "restricted",
            "sensitive_personal_data",
            _llm_resp("restricted", 0.90, "none"),
        )
        assert result["personal_data_category"] == "sensitive_personal_data"

    def test_llm_sensitive_pd_wins_over_rules_none(self):
        result = _merge_results(
            "internal",
            "none",
            _llm_resp("confidential", 0.88, "sensitive_personal_data"),
        )
        assert result["personal_data_category"] == "sensitive_personal_data"

    def test_rules_personal_data_wins_over_llm_none(self):
        result = _merge_results(
            "confidential",
            "personal_data",
            _llm_resp("confidential", 0.90, "none"),
        )
        assert result["personal_data_category"] == "personal_data"

    def test_both_personal_data_stays_personal_data(self):
        result = _merge_results(
            "confidential",
            "personal_data",
            _llm_resp("confidential", 0.90, "personal_data"),
        )
        assert result["personal_data_category"] == "personal_data"

    def test_both_none_stays_none(self):
        result = _merge_results(
            "public",
            "none",
            _llm_resp("public", 0.80, "none"),
        )
        assert result["personal_data_category"] == "none"


# ---------------------------------------------------------------------------
# _make_rules_only_result
# ---------------------------------------------------------------------------


class TestMakeRulesOnlyResult:
    def test_returns_all_required_keys(self):
        result = _make_rules_only_result("confidential", 0.85, ["email found"], "personal_data")
        assert set(result.keys()) == {
            "label", "confidence", "explanation", "evidence", "personal_data_category"
        }

    @pytest.mark.parametrize("label", ["public", "internal", "confidential", "restricted"])
    def test_label_propagated(self, label):
        result = _make_rules_only_result(label, 0.7, [], "none")
        assert result["label"] == label

    def test_empty_signals_gets_default_evidence(self):
        result = _make_rules_only_result("public", 0.6, [], "none")
        assert len(result["evidence"]) > 0

    def test_signals_used_as_evidence(self):
        signals = ["Phát hiện tín hiệu email", "Phát hiện tín hiệu phone"]
        result = _make_rules_only_result("confidential", 0.85, signals, "personal_data")
        assert result["evidence"] == signals

    def test_confidence_propagated(self):
        result = _make_rules_only_result("internal", 0.65, [], "none")
        assert result["confidence"] == 0.65

    def test_explanation_mentions_rules(self):
        result = _make_rules_only_result("public", 0.6, [], "none")
        assert "rules" in result["explanation"].lower()

    def test_personal_data_category_propagated(self):
        result = _make_rules_only_result("restricted", 0.85, [], "sensitive_personal_data")
        assert result["personal_data_category"] == "sensitive_personal_data"


# ---------------------------------------------------------------------------
# _get_iso_controls (ISO/IEC 27001:2022, 27701:2019, 38505-1:2017)
# ---------------------------------------------------------------------------


class TestGetIsoControls:
    def test_public_none_has_only_classification_control(self):
        controls = _get_iso_controls("public", "none")
        assert controls == ["ISO/IEC 27001:2022 A.5.12"]

    def test_internal_adds_labelling_control(self):
        controls = _get_iso_controls("internal", "none")
        assert "ISO/IEC 27001:2022 A.5.13" in controls
        assert "ISO/IEC 27001:2022 A.5.12" in controls

    def test_confidential_adds_38505(self):
        controls = _get_iso_controls("confidential", "none")
        assert "ISO/IEC 38505-1:2017" in controls

    def test_restricted_adds_38505(self):
        controls = _get_iso_controls("restricted", "none")
        assert "ISO/IEC 38505-1:2017" in controls

    def test_personal_data_adds_27701_615(self):
        controls = _get_iso_controls("confidential", "personal_data")
        assert "ISO/IEC 27701:2019 §6.15" in controls
        assert "ISO/IEC 27701:2019 §7.4" not in controls

    def test_sensitive_pd_adds_27701_615_and_74(self):
        controls = _get_iso_controls("restricted", "sensitive_personal_data")
        assert "ISO/IEC 27701:2019 §6.15" in controls
        assert "ISO/IEC 27701:2019 §7.4" in controls

    def test_restricted_sensitive_pd_has_all_controls(self):
        controls = _get_iso_controls("restricted", "sensitive_personal_data")
        assert "ISO/IEC 27001:2022 A.5.12" in controls
        assert "ISO/IEC 27001:2022 A.5.13" in controls
        assert "ISO/IEC 38505-1:2017" in controls
        assert "ISO/IEC 27701:2019 §6.15" in controls
        assert "ISO/IEC 27701:2019 §7.4" in controls

    def test_public_does_not_have_labelling_control(self):
        controls = _get_iso_controls("public", "none")
        assert "ISO/IEC 27001:2022 A.5.13" not in controls

    def test_public_does_not_have_38505(self):
        controls = _get_iso_controls("public", "none")
        assert "ISO/IEC 38505-1:2017" not in controls


# ---------------------------------------------------------------------------
# _get_applicable_regulations (GDPR, PDPA, HIPAA, PCI-DSS)
# ---------------------------------------------------------------------------


class TestGetApplicableRegulations:
    def test_no_pii_public_returns_empty(self):
        assert _get_applicable_regulations("public", "none") == []

    def test_no_pii_internal_returns_empty(self):
        assert _get_applicable_regulations("internal", "none") == []

    def test_personal_data_adds_gdpr_pdpa(self):
        regs = _get_applicable_regulations("confidential", "personal_data")
        assert "GDPR" in regs
        assert "PDPA" in regs
        assert "HIPAA" not in regs

    def test_sensitive_pd_adds_hipaa(self):
        regs = _get_applicable_regulations("confidential", "sensitive_personal_data")
        assert "HIPAA" in regs
        assert "GDPR" in regs
        assert "PDPA" in regs

    def test_restricted_adds_pci_dss(self):
        regs = _get_applicable_regulations("restricted", "none")
        assert "PCI-DSS" in regs

    def test_restricted_personal_data_has_gdpr_pdpa_pcidss(self):
        regs = _get_applicable_regulations("restricted", "personal_data")
        assert "GDPR" in regs
        assert "PDPA" in regs
        assert "PCI-DSS" in regs
        assert "HIPAA" not in regs

    def test_restricted_sensitive_pd_has_all_regulations(self):
        regs = _get_applicable_regulations("restricted", "sensitive_personal_data")
        assert set(["GDPR", "PDPA", "HIPAA", "PCI-DSS"]).issubset(set(regs))


# ---------------------------------------------------------------------------
# _get_handling_instructions (ISO/IEC 27002:2022 A.5.13)
# ---------------------------------------------------------------------------


class TestGetHandlingInstructions:
    @pytest.mark.parametrize("label", ["public", "internal", "confidential", "restricted"])
    def test_returns_non_empty_string(self, label):
        result = _get_handling_instructions(label)
        assert isinstance(result, str) and len(result) > 0

    def test_restricted_mentions_aes256(self):
        assert "AES-256" in _get_handling_instructions("restricted")

    def test_confidential_mentions_encryption(self):
        instr = _get_handling_instructions("confidential")
        assert "mã hóa" in instr.lower()

    def test_public_mentions_no_restriction(self):
        instr = _get_handling_instructions("public")
        assert "công khai" in instr.lower()

    def test_restricted_mentions_periodic_review(self):
        instr = _get_handling_instructions("restricted")
        assert "6 tháng" in instr

    def test_internal_mentions_authorized_staff(self):
        instr = _get_handling_instructions("internal")
        assert "ủy quyền" in instr.lower() or "authorized" in instr.lower()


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
        llm_response = _llm_resp("confidential", 0.90, "personal_data")
        llm_response["explanation"] = "Has email column"
        llm_response["evidence"] = ["email found"]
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
            classify_sensitivity(mock_db, dataset_id=1)

        mock_db.add.assert_called_once()
        added = mock_db.add.call_args[0][0]
        assert added.label == "confidential"
        assert added.model_version == "rules-v1"
        assert added.prompt_version == "rules-v1"

    def test_llm_result_used_when_api_key_present(self, mock_db):
        ds = make_dataset(source_system="CRM")
        ds.columns = [make_column("segment")]
        self._setup_db(ds, mock_db)

        llm_response = _llm_resp("confidential", 0.92, "none")

        with patch("app.core.config.settings") as mock_settings, \
             patch("app.ai.clients.openai_client.call_structured", return_value=llm_response):
            mock_settings.OPENAI_API_KEY = "sk-test"
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.label == "confidential"
        assert added.model_version == "gpt-4o-mini"
        assert added.prompt_version == "classification-v2"

    def test_review_status_pending_when_low_confidence(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("product_id")]
        self._setup_db(ds, mock_db)

        llm_response = _llm_resp("internal", 0.55, "none")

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

        llm_response = _llm_resp("public", CONFIDENCE_REVIEW_THRESHOLD, "none")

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

        llm_response = _llm_resp("public", 0.80, "none")  # LLM underestimates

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

    def test_iso_fields_stored_in_record(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("email")]
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.personal_data_category is not None
        assert isinstance(added.iso_controls, list)
        assert len(added.iso_controls) > 0
        assert isinstance(added.applicable_regulations, list)
        assert isinstance(added.handling_instructions, str)
        assert len(added.handling_instructions) > 0

    def test_sensitive_pd_signals_stored_correctly(self, mock_db):
        ds = make_dataset(source_system="WAREHOUSE")
        ds.columns = [make_column("health_status")]  # ISO 27701 §7.4
        self._setup_db(ds, mock_db)

        with patch("app.core.config.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = ""
            classify_sensitivity(mock_db, dataset_id=1)

        added = mock_db.add.call_args[0][0]
        assert added.label == "restricted"
        assert added.personal_data_category == "sensitive_personal_data"
        assert "ISO/IEC 27701:2019 §7.4" in added.iso_controls
        assert "HIPAA" in added.applicable_regulations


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
