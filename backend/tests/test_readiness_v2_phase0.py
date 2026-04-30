"""Phase 0 acceptance tests — registry + seed + adapter API."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.readiness_v2 import ReadinessMeasure, ReadinessProfile
from app.services.readiness.measure_registry import (
    ESSENTIAL_MEASURES,
    ESSENTIAL_PROFILES,
    all_measures,
    all_profiles,
    get_measure,
    get_profile,
    measures_by_pillar,
)


# --- Registry pure-Python tests (no DB) -----------------------------------


def test_registry_has_15_essential_measures() -> None:
    assert len(ESSENTIAL_MEASURES) == 18


def test_registry_pillar_distribution() -> None:
    by_pillar = measures_by_pillar()
    assert len(by_pillar["A"]) == 4
    assert len(by_pillar["B"]) == 4
    assert len(by_pillar["C"]) == 3
    assert len(by_pillar["D"]) == 3  # bumped from 2 in Phase 3 (+ consent)
    assert len(by_pillar["E"]) == 4  # bumped Phase 4 (+ drift.feature, balance)


def test_registry_has_4_profiles_with_one_default() -> None:
    assert len(ESSENTIAL_PROFILES) == 4
    defaults = [p for p in ESSENTIAL_PROFILES if p.is_default]
    assert len(defaults) == 1, f"Expected exactly one default, got {[d.code for d in defaults]}"
    assert defaults[0].code == "analytics_bi"


def test_profile_pillar_weights_sum_to_one() -> None:
    for p in ESSENTIAL_PROFILES:
        total = sum(p.pillar_weights.values())
        assert abs(total - 1.0) < 0.01, (
            f"Profile {p.code}: pillar_weights sum to {total}, expected 1.0"
        )


def test_get_measure_lookup() -> None:
    m = get_measure("completeness.record")
    assert m.pillar == "A"
    assert m.method == "computed"
    assert "iso_5259-2:6.3.1" in m.compliance_tags


def test_get_profile_lookup() -> None:
    p = get_profile("ml_training")
    assert p.pillar_weights["A"] == 0.30


def test_hard_veto_measures_have_conditions() -> None:
    """All measures marked is_hard_veto=True must declare a veto_condition."""
    for m in ESSENTIAL_MEASURES:
        if m.is_hard_veto:
            assert m.veto_condition is not None, (
                f"{m.code}: is_hard_veto=True requires veto_condition"
            )


def test_pillar_method_values_valid() -> None:
    for m in ESSENTIAL_MEASURES:
        assert m.pillar in {"A", "B", "C", "D", "E"}
        assert m.method in {"computed", "asserted", "inferred"}


def test_all_measures_returns_immutable() -> None:
    """Registry must return tuple, not list — protects against caller mutation."""
    assert isinstance(all_measures(), tuple)
    assert isinstance(all_profiles(), tuple)


# --- DB-integration tests (require seeded DB) -----------------------------


def _seeded_session() -> Session:
    """Get session assuming seed_readiness_v2.run() has been executed."""
    return SessionLocal()


def test_seed_creates_15_measures_in_db() -> None:
    """Test name kept for backward compat. Actual count grows each phase."""
    db = _seeded_session()
    try:
        n = db.query(ReadinessMeasure).count()
        assert n == 18, f"Expected 18 measures (Phase4: 15 + consent + drift.feature + balance), got {n}"
    finally:
        db.close()


def test_seed_creates_4_profiles_in_db() -> None:
    db = _seeded_session()
    try:
        n = db.query(ReadinessProfile).count()
        assert n == 4, f"Expected 4 profiles in DB, got {n}"
    finally:
        db.close()


def test_seed_exactly_one_default_profile_in_db() -> None:
    db = _seeded_session()
    try:
        defaults = db.query(ReadinessProfile).filter_by(is_default=True).all()
        assert len(defaults) == 1
        assert defaults[0].code == "analytics_bi"
    finally:
        db.close()


def test_seed_pillar_distribution_in_db() -> None:
    db = _seeded_session()
    try:
        from sqlalchemy import func

        rows = (
            db.query(ReadinessMeasure.pillar, func.count(ReadinessMeasure.id))
            .group_by(ReadinessMeasure.pillar)
            .all()
        )
        dist = dict(rows)
        assert dist == {"A": 4, "B": 4, "C": 3, "D": 3, "E": 4}
    finally:
        db.close()


def test_seed_compliance_tags_persisted() -> None:
    db = _seeded_session()
    try:
        m = db.query(ReadinessMeasure).filter_by(code="risk.privacy.pii_detected").one()
        assert m.compliance_tags is not None
        assert "pdpd:art20" in m.compliance_tags
    finally:
        db.close()
