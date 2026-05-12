"""Phase 2 acceptance tests — lifecycle, cert authority, Pillar C, SLA, PDF."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.dataset import Dataset
from app.models.readiness_v2 import ReadinessAssessmentV2, ReadinessProfile
from app.models.user import Role, User
from app.services.readiness import cert_authority, cert_pdf, sla_monitor
from app.services.readiness.lifecycle import (
    StateTransitionError,
    allowed_transitions_for,
    can_transition,
    transition,
)
from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext
from app.services.readiness.measures.governance import (
    owner as gov_owner,
    review_cadence as gov_review,
)


# --- Lifecycle state machine ----------------------------------------------


def test_lifecycle_allowed_transitions() -> None:
    assert can_transition("computed", "reviewing")
    assert can_transition("reviewing", "certified")
    assert can_transition("certified", "expired")
    assert can_transition("certified", "rejected")
    # Fast-path re-cert when measures still pass
    assert can_transition("expired", "reviewing")
    # Metadata-only fix shortcut after rejection
    assert can_transition("rejected", "reviewing")


def test_lifecycle_disallowed_transitions() -> None:
    assert not can_transition("computed", "certified")  # must go through reviewing
    assert not can_transition("reviewing", "expired")
    # Deprecated state names no longer accepted
    assert not can_transition("draft", "computed")
    assert not can_transition("reviewed", "certified")  # renamed → reviewing
    assert not can_transition("certified", "in_use")
    assert not can_transition("expired", "re_certify_required")


def test_lifecycle_allowed_list() -> None:
    assert "reviewing" in allowed_transitions_for("computed")
    # Unknown / deprecated state returns no transitions
    assert allowed_transitions_for("reviewed") == []


def test_lifecycle_transition_raises_on_illegal() -> None:
    a = MagicMock()
    a.id = 1
    a.state = "computed"
    user = MagicMock()
    user.id = 99
    db = MagicMock()
    with pytest.raises(StateTransitionError):
        transition(db, a, "certified", actor=user)  # computed → certified blocked


def test_lifecycle_transition_updates_state() -> None:
    a = MagicMock()
    a.id = 1
    a.state = "computed"
    user = MagicMock()
    user.id = 99
    db = MagicMock()
    res = transition(db, a, "reviewing", actor=user)
    assert res.from_state == "computed"
    assert res.to_state == "reviewing"
    assert a.state == "reviewing"
    db.add.assert_called()  # audit log entry added


# --- Cert authority matrix (Q5 — 5 cases) --------------------------------


def _user_with_roles(*role_names: str) -> User:
    """Build a mock User. MagicMock's `name` kwarg is reserved for repr — set after construction."""
    u = MagicMock(spec=User)
    roles = []
    for n in role_names:
        r = MagicMock()
        r.name = n
        roles.append(r)
    u.roles = roles
    return u


def _dataset(sensitivity: str | None) -> Dataset:
    d = MagicMock(spec=Dataset)
    d.sensitivity_level = sensitivity
    return d


def test_cert_steward_public_tier2_allowed() -> None:
    u = _user_with_roles("data_steward")
    d = _dataset("public")
    elig = cert_authority.evaluate(u, d, target_tier=2)
    assert elig.allowed is True


def test_cert_steward_restricted_tier2_blocked() -> None:
    u = _user_with_roles("data_steward")
    d = _dataset("restricted")
    elig = cert_authority.evaluate(u, d, target_tier=2)
    assert elig.allowed is False
    assert "DQO cosign" in elig.reason


def test_cert_dqo_restricted_tier4_allowed() -> None:
    u = _user_with_roles("dqo")
    d = _dataset("restricted")
    elig = cert_authority.evaluate(u, d, target_tier=4)
    assert elig.allowed is True


def test_cert_steward_restricted_tier4_blocked() -> None:
    u = _user_with_roles("data_steward")
    d = _dataset("restricted")
    elig = cert_authority.evaluate(u, d, target_tier=4)
    assert elig.allowed is False
    assert "DQO" in elig.reason


def test_cert_dqo_only_tier5_blocked() -> None:
    """Tier 5 requires DQO + executive (admin)."""
    u = _user_with_roles("dqo")
    d = _dataset("public")
    elig = cert_authority.evaluate(u, d, target_tier=5)
    assert elig.allowed is False
    assert "Executive" in elig.reason


def test_cert_dqo_admin_tier5_allowed() -> None:
    u = _user_with_roles("dqo", "admin")
    d = _dataset("public")
    elig = cert_authority.evaluate(u, d, target_tier=5)
    assert elig.allowed is True


def test_cert_invalid_tier_returns_not_allowed() -> None:
    u = _user_with_roles("admin")
    d = _dataset("public")
    elig = cert_authority.evaluate(u, d, target_tier=0)
    assert elig.allowed is False
    elig = cert_authority.evaluate(u, d, target_tier=6)
    assert elig.allowed is False


def test_cert_expiry_days_per_sensitivity() -> None:
    assert cert_authority.expiry_days_for("public") == 365
    assert cert_authority.expiry_days_for("internal") == 180
    assert cert_authority.expiry_days_for("confidential") == 90
    assert cert_authority.expiry_days_for("restricted") == 30
    assert cert_authority.expiry_days_for(None) == 180  # default


# --- Pillar C measures ----------------------------------------------------


def test_governance_owner_with_owner() -> None:
    ds = MagicMock()
    ds.owner = MagicMock()
    ds.owner.name = "Analytics Team"
    ds.owner_id = 1
    r = gov_owner.compute_owner(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 5 and r.score == 100


def test_governance_owner_no_owner() -> None:
    ds = MagicMock()
    ds.owner = None
    ds.owner_id = None
    r = gov_owner.compute_owner(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 0 and r.score == 0


def test_governance_review_cadence_never_reviewed() -> None:
    ds = MagicMock()
    ds.last_reviewed_at = None
    ds.sensitivity_level = "internal"
    r = gov_review.compute_review_cadence(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 0
    assert "never reviewed" in r.raw_value["reason"].lower()


def test_governance_review_cadence_recent() -> None:
    ds = MagicMock()
    ds.last_reviewed_at = datetime.now(timezone.utc) - timedelta(days=2)
    ds.sensitivity_level = "internal"
    r = gov_review.compute_review_cadence(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 5 and r.score == 100


def test_governance_review_cadence_overdue_restricted() -> None:
    ds = MagicMock()
    # Restricted SLA is 30 days; review 100 days old should drop tier significantly.
    ds.last_reviewed_at = datetime.now(timezone.utc) - timedelta(days=100)
    ds.sensitivity_level = "restricted"
    r = gov_review.compute_review_cadence(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier <= 2
    assert r.score < 50


# --- SLA monitor ----------------------------------------------------------


def test_sla_monitor_expires_certified_past_expiry() -> None:
    """Integration test against real DB. Creates an expired cert, runs monitor."""
    db = SessionLocal()
    try:
        # Find any dataset + default profile
        dataset = db.query(Dataset).first()
        if not dataset:
            pytest.skip("No dataset")
        profile = db.query(ReadinessProfile).filter_by(is_default=True).first()
        if not profile:
            pytest.skip("No profile")

        a = ReadinessAssessmentV2(
            dataset_id=dataset.id,
            profile_id=profile.id,
            tier=3,
            score=75.0,
            pillar_scores={"A": {"tier": 3, "score": 75.0, "measure_count": 4}},
            state="certified",
            certified_at=datetime.now(timezone.utc) - timedelta(days=200),
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),  # expired yesterday
            computed_by="test",
        )
        db.add(a)
        db.commit()
        db.refresh(a)

        result = sla_monitor.run(db)
        db.commit()

        assert result.expired_count >= 1
        assert a.id in result.expired_assessment_ids

        db.refresh(a)
        assert a.state == "expired"
    finally:
        try:
            db.delete(a)
            db.commit()
        except Exception:
            db.rollback()
        db.close()


def test_sla_monitor_idempotent() -> None:
    """Re-running SLA on already-expired doesn't double-count."""
    db = SessionLocal()
    try:
        dataset = db.query(Dataset).first()
        profile = db.query(ReadinessProfile).filter_by(is_default=True).first()
        if not dataset or not profile:
            pytest.skip("No dataset/profile")

        a = ReadinessAssessmentV2(
            dataset_id=dataset.id,
            profile_id=profile.id,
            tier=2,
            score=60.0,
            pillar_scores={},
            state="certified",
            certified_at=datetime.now(timezone.utc) - timedelta(days=100),
            expires_at=datetime.now(timezone.utc) - timedelta(days=2),
        )
        db.add(a)
        db.commit()
        db.refresh(a)

        r1 = sla_monitor.run(db)
        db.commit()
        r2 = sla_monitor.run(db)
        db.commit()

        assert r1.expired_count >= 1
        assert r2.expired_count == 0  # second run finds nothing new to expire
    finally:
        try:
            db.delete(a)
            db.commit()
        except Exception:
            db.rollback()
        db.close()


# --- PDF generation -------------------------------------------------------


def test_pdf_generation_produces_pdf_bytes() -> None:
    dataset = MagicMock()
    dataset.name = "ecom_orders"
    dataset.slug = "ecom-orders"
    dataset.source_system = "Warehouse"
    dataset.sensitivity_level = "internal"

    assessment = MagicMock()
    assessment.id = 42
    assessment.tier = 3
    assessment.score = 75.5
    assessment.pillar_scores = {
        "A": {"tier": 3, "score": 70.0, "measure_count": 4},
        "B": {"tier": 4, "score": 85.0, "measure_count": 4},
        "C": {"tier": 3, "score": 65.0, "measure_count": 3},
        "D": {"tier": 5, "score": 95.0, "measure_count": 2},
        "E": {"tier": 3, "score": 60.0, "measure_count": 2},
    }
    assessment.veto_failed = None
    assessment.certified_at = datetime.now(timezone.utc)
    assessment.expires_at = datetime.now(timezone.utc) + timedelta(days=180)

    certifier = MagicMock()
    certifier.full_name = "Data Steward"
    certifier.email = "steward@example.com"

    pdf = cert_pdf.generate_certificate(
        dataset=dataset,
        assessment=assessment,
        certifier=certifier,
        profile_name="Analytics & BI",
    )
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000  # plausibly real content
