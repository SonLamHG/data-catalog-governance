"""Phase 3 acceptance tests — VN PII detector, Pillar D measures, DPIA, compliance."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.dataset import Dataset
from app.models.dpia import DPIAAssessment
from app.models.readiness_v2 import ReadinessMeasure, ReadinessProfile
from app.services.readiness import compliance_mapper
from app.services.readiness.aggregator import PerMeasureRow, aggregate
from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext
from app.services.readiness.measures.risk import privacy as risk_privacy
from app.services.readiness.measures.risk import security as risk_security
from app.services.readiness.pii import (
    PII_RECOGNIZERS,
    detect_in_text,
    scan_column,
)


# --- VN PII recognizer tests ---------------------------------------------


def test_pii_recognizers_count_essentials() -> None:
    """Phase 3 ships 7 baseline recognizers."""
    types = {r.entity_type for r in PII_RECOGNIZERS}
    expected = {"VN_ID", "VN_PHONE", "VN_TAX", "VN_PLATE", "EMAIL", "IPV4", "CC_LAST4"}
    assert expected.issubset(types)


def test_vn_id_detect_cmnd_9digits() -> None:
    counts = detect_in_text("CMND của tôi: 012345678 nhé")
    assert counts.get("VN_ID", 0) == 1


def test_vn_id_detect_cccd_12digits() -> None:
    counts = detect_in_text("CCCD: 012345678901")
    assert counts.get("VN_ID", 0) == 1


def test_vn_phone_variants() -> None:
    cases = ["+84912345678", "0912345678", "0387654321"]
    for case in cases:
        counts = detect_in_text(case)
        assert counts.get("VN_PHONE", 0) >= 1, f"Failed: {case}"


def test_vn_phone_invalid_prefix() -> None:
    """Invalid prefix '0212345678' (landline) should not match mobile pattern."""
    counts = detect_in_text("0212345678")
    assert counts.get("VN_PHONE", 0) == 0


def test_email_detect() -> None:
    counts = detect_in_text("Liên hệ: user@example.com hoặc admin+tag@vn.example.co")
    assert counts.get("EMAIL", 0) == 2


def test_ipv4_detect() -> None:
    counts = detect_in_text("IP: 192.168.1.1 và 8.8.8.8 và 999.999.999.999")
    # Last one (999.x) is invalid octet → should NOT match
    assert counts.get("IPV4", 0) == 2


def test_vn_plate_detect() -> None:
    counts = detect_in_text("Biển số 30A-12345 và 51F-678")
    assert counts.get("VN_PLATE", 0) >= 2


def test_scan_column_with_pii_data() -> None:
    """Sample-driven: column 'contact' with mostly emails → confirmed PII."""
    samples = [f"user{i}@example.com" for i in range(50)] + ["not an email"]
    detection = scan_column("contact", samples)
    assert "EMAIL" in detection.detected_types
    assert detection.sample_match.get("EMAIL", 0) > 0.5


def test_scan_column_name_hint_only() -> None:
    """Column named 'email_address' triggers detection even with no sample data."""
    detection = scan_column("email_address", [])
    assert "EMAIL" in detection.detected_types
    assert "EMAIL" in detection.column_name_match


def test_scan_column_no_pii() -> None:
    detection = scan_column("order_total", [str(i * 100) for i in range(20)])
    assert detection.detected_types == []


# --- Pillar D measures ---------------------------------------------------


def _mock_column(name: str):
    c = MagicMock()
    c.column_name = name
    c.description = ""
    c.nullable = True
    return c


def test_pii_measure_no_columns_returns_safe() -> None:
    ds = MagicMock()
    ds.columns = []
    r = risk_privacy.compute_pii_detected(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 5 and r.score == 100


def test_pii_measure_pii_column_name_lowers_score() -> None:
    """A column named 'customer_email' triggers detection by name alone (no source)."""
    ds = MagicMock()
    ds.columns = [_mock_column("customer_email"), _mock_column("order_id")]
    r = risk_privacy.compute_pii_detected(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier <= 3
    assert r.raw_value["pii_columns_count"] >= 1


def test_pii_measure_many_pii_columns_high_risk() -> None:
    """5+ recognizable PII columns → tier 1."""
    ds = MagicMock()
    ds.columns = [
        _mock_column("email"),
        _mock_column("phone"),
        _mock_column("cccd"),
        _mock_column("ip_address"),
        _mock_column("mst"),  # tax → VN_TAX
        _mock_column("card_last4"),  # → CC_LAST4 (name match)
    ]
    r = risk_privacy.compute_pii_detected(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 1
    assert r.raw_value["pii_columns_count"] >= 5


def test_security_access_control_passes_with_owner_and_classification() -> None:
    ds = MagicMock()
    ds.owner_id = 1
    ds.sensitivity_level = "internal"
    r = risk_security.compute_access_control(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 5


def test_security_access_control_fails_for_restricted_no_owner() -> None:
    ds = MagicMock()
    ds.owner_id = None
    ds.sensitivity_level = "restricted"
    r = risk_security.compute_access_control(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 0


# --- Aggregator: cross-measure veto (PII + consent) ----------------------


def _measure_mock(code, pillar, *, is_hard_veto=False, veto_cond=None):
    m = MagicMock(spec=ReadinessMeasure)
    m.code = code
    m.pillar = pillar
    m.is_hard_veto = is_hard_veto
    m.veto_condition = veto_cond
    return m


def test_veto_pii_lifted_when_consent_passes() -> None:
    """PII detected (low score) → veto would normally fire, but consent passes → lifted."""
    rows = [
        PerMeasureRow(
            measure=_measure_mock(
                "risk.privacy.pii_detected",
                "D",
                is_hard_veto=True,
                veto_cond={"requires": "risk.privacy.consent"},
            ),
            result=MeasureResult(tier=1, score=15.0),
        ),
        PerMeasureRow(
            measure=_measure_mock("risk.privacy.consent", "D"),
            result=MeasureResult(tier=5, score=100.0),  # DPIA approved
        ),
    ]
    profile = MagicMock()
    profile.pillar_weights = {"D": 1.0}
    profile.measure_weights = {}
    ds = MagicMock()
    ds.sensitivity_level = "confidential"
    agg = aggregate(rows, profile, ds)
    assert agg.veto_failed == []
    # Tier still low due to weakest-link, but veto didn't zero it
    assert agg.tier == 1


def test_veto_pii_fires_when_no_consent() -> None:
    rows = [
        PerMeasureRow(
            measure=_measure_mock(
                "risk.privacy.pii_detected",
                "D",
                is_hard_veto=True,
                veto_cond={"requires": "risk.privacy.consent"},
            ),
            result=MeasureResult(tier=1, score=15.0),
        ),
        PerMeasureRow(
            measure=_measure_mock("risk.privacy.consent", "D"),
            result=MeasureResult(tier=0, score=0.0),  # no DPIA
        ),
    ]
    profile = MagicMock()
    profile.pillar_weights = {"D": 1.0}
    profile.measure_weights = {}
    ds = MagicMock()
    ds.sensitivity_level = "confidential"
    agg = aggregate(rows, profile, ds)
    assert "risk.privacy.pii_detected" in agg.veto_failed
    assert agg.tier == 0


# --- DPIA flow (DB integration) ------------------------------------------


@pytest.fixture
def session() -> Session:
    return SessionLocal()


def test_dpia_create_draft_then_submit_then_approve(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset in DB")

    user = session.query(__import__("app.models.user", fromlist=["User"]).User).first()
    if not user:
        pytest.skip("No user in DB")

    dpia = DPIAAssessment(
        dataset_id=dataset.id,
        purpose="Phục vụ huấn luyện model recommendation cho user",
        legal_basis="legitimate_interest",
        data_subjects=["registered_customers"],
        data_categories=["EMAIL", "VN_PHONE"],
        risks="Nguy cơ rò rỉ thông tin liên lạc khi model train trên data thô",
        mitigations="Hash email/phone trước khi đưa vào pipeline",
        retention_days=365,
        status="draft",
    )
    session.add(dpia)
    session.commit()
    session.refresh(dpia)

    try:
        assert dpia.status == "draft"
        # submit
        dpia.status = "submitted"
        dpia.submitted_by = user.id
        dpia.submitted_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(dpia)
        assert dpia.status == "submitted"
        # approve
        dpia.status = "approved"
        dpia.approved_by = user.id
        dpia.approved_at = datetime.now(timezone.utc)
        dpia.expires_at = dpia.approved_at + timedelta(days=365)
        session.commit()
        session.refresh(dpia)
        assert dpia.status == "approved"
        assert dpia.expires_at is not None
    finally:
        session.delete(dpia)
        session.commit()


def test_consent_measure_with_approved_dpia(session: Session) -> None:
    """consent measure should pass when an approved, non-expired DPIA exists."""
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")

    dpia = DPIAAssessment(
        dataset_id=dataset.id,
        purpose="Test consent measure",
        legal_basis="consent",
        status="approved",
        approved_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
    )
    session.add(dpia)
    session.commit()

    try:
        ds_loaded = session.get(Dataset, dataset.id)
        ctx = MeasureContext(dataset=ds_loaded, source=None, connector=None)
        result = risk_privacy.compute_consent(ctx)
        assert result.tier == 5
        assert result.score == 100
        assert result.raw_value["dpia_id"] == dpia.id
    finally:
        session.delete(dpia)
        session.commit()


def test_consent_measure_with_expired_dpia(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")

    dpia = DPIAAssessment(
        dataset_id=dataset.id,
        purpose="Test expired consent",
        legal_basis="consent",
        status="approved",
        approved_at=datetime.now(timezone.utc) - timedelta(days=400),
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    session.add(dpia)
    session.commit()

    try:
        ds_loaded = session.get(Dataset, dataset.id)
        ctx = MeasureContext(dataset=ds_loaded, source=None, connector=None)
        result = risk_privacy.compute_consent(ctx)
        assert result.tier == 0
        assert "expired" in result.raw_value["reason"].lower()
    finally:
        session.delete(dpia)
        session.commit()


# --- Compliance mapper ---------------------------------------------------


def test_supported_frameworks_listed() -> None:
    fw = compliance_mapper.list_supported_frameworks()
    codes = {f["code"] for f in fw}
    assert {"pdpd", "gdpr", "iso_5259", "nist_ai_rmf"}.issubset(codes)


def test_compliance_mapper_status_logic_conforms() -> None:
    # Helper unit test on internal logic
    assert compliance_mapper._measure_status(5) == "conforms"
    assert compliance_mapper._measure_status(3) == "conforms"
    assert compliance_mapper._measure_status(2) == "partial"
    assert compliance_mapper._measure_status(1) == "gap"

    assert compliance_mapper._control_status(["conforms", "conforms"]) == "conforms"
    assert compliance_mapper._control_status(["conforms", "gap"]) == "partial"
    assert compliance_mapper._control_status(["gap", "gap"]) == "gap"
    assert compliance_mapper._control_status([]) == "not_applicable"


def test_compliance_report_for_assessment_pdpd(session: Session) -> None:
    """End-to-end: latest assessment → PDPD report shape."""
    from app.services.readiness.assess_service import assess as run_assess

    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")

    assessment = run_assess(session, dataset.id, computed_by="test")
    session.commit()

    try:
        report = compliance_mapper.generate_for_assessment(session, assessment.id, "pdpd")
        assert report.framework == "pdpd"
        assert report.overall_status in ("conforms", "partial", "gap", "non_compliant")
        # Should have at least 1 PDPD-tagged control (we have pdpd:art20, art27, etc.)
        assert len(report.controls) >= 1
        for c in report.controls:
            assert c.control_id.startswith("pdpd:")
            assert c.status in ("conforms", "partial", "gap", "not_applicable")
    finally:
        session.query(__import__("app.models.readiness_v2", fromlist=["ReadinessAssessmentV2"]).ReadinessAssessmentV2).filter_by(id=assessment.id).delete()
        session.commit()
