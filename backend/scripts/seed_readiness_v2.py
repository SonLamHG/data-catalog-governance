"""Seed readiness_v2 catalog — measures + profiles.

Idempotent: running multiple times updates existing rows by code, doesn't duplicate.

Usage:
  python -m backend.scripts.seed_readiness_v2
  # or from backend/:
  python scripts/seed_readiness_v2.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly: `python scripts/seed_readiness_v2.py` from backend/
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.readiness_v2 import ReadinessMeasure, ReadinessProfile
from app.services.readiness.measure_registry import (
    ESSENTIAL_MEASURES,
    ESSENTIAL_PROFILES,
    MeasureDefinition,
    ProfileDefinition,
)


def upsert_measure(db: Session, m: MeasureDefinition) -> str:
    existing = db.query(ReadinessMeasure).filter_by(code=m.code).one_or_none()
    if existing:
        existing.pillar = m.pillar
        existing.name_vi = m.name_vi
        existing.name_en = m.name_en
        existing.description = m.description
        existing.method = m.method
        existing.unit = m.unit
        existing.tier_thresholds = m.tier_thresholds
        existing.is_hard_veto = m.is_hard_veto
        existing.veto_condition = m.veto_condition
        existing.compliance_tags = list(m.compliance_tags) if m.compliance_tags else None
        existing.active = True
        return "updated"
    db.add(
        ReadinessMeasure(
            code=m.code,
            pillar=m.pillar,
            name_vi=m.name_vi,
            name_en=m.name_en,
            description=m.description,
            method=m.method,
            unit=m.unit,
            tier_thresholds=m.tier_thresholds,
            is_hard_veto=m.is_hard_veto,
            veto_condition=m.veto_condition,
            compliance_tags=list(m.compliance_tags) if m.compliance_tags else None,
            active=True,
        )
    )
    return "inserted"


def upsert_profile(db: Session, p: ProfileDefinition) -> str:
    existing = db.query(ReadinessProfile).filter_by(code=p.code).one_or_none()
    if existing:
        existing.name = p.name
        existing.description = p.description
        existing.pillar_weights = p.pillar_weights
        existing.measure_weights = p.measure_weights
        existing.is_default = p.is_default
        existing.active = True
        return "updated"
    db.add(
        ReadinessProfile(
            code=p.code,
            name=p.name,
            description=p.description,
            pillar_weights=p.pillar_weights,
            measure_weights=p.measure_weights,
            is_default=p.is_default,
            active=True,
        )
    )
    return "inserted"


def run(db: Session | None = None) -> dict[str, int]:
    own_session = db is None
    db = db or SessionLocal()
    counts = {"measures_inserted": 0, "measures_updated": 0,
              "profiles_inserted": 0, "profiles_updated": 0}

    try:
        for m in ESSENTIAL_MEASURES:
            action = upsert_measure(db, m)
            counts[f"measures_{action}"] += 1

        for p in ESSENTIAL_PROFILES:
            action = upsert_profile(db, p)
            counts[f"profiles_{action}"] += 1

        # Flush so validation queries see in-flight inserts (autoflush is off).
        db.flush()

        # Validate exactly 1 default profile
        defaults = db.query(ReadinessProfile).filter_by(is_default=True).count()
        if defaults != 1:
            raise ValueError(
                f"Exactly one profile must be is_default=True, found {defaults}"
            )

        # Validate pillar weights sum to ~1.0 per profile
        for p in db.query(ReadinessProfile).all():
            total = sum(p.pillar_weights.values())
            if abs(total - 1.0) > 0.01:
                raise ValueError(
                    f"Profile {p.code}: pillar_weights sum to {total}, expected 1.0"
                )

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        if own_session:
            db.close()

    return counts


def main() -> None:
    print("Seeding readiness_v2 catalog…")
    counts = run()
    print(f"Measures inserted: {counts['measures_inserted']}, updated: {counts['measures_updated']}")
    print(f"Profiles inserted: {counts['profiles_inserted']}, updated: {counts['profiles_updated']}")

    # Distribution by pillar
    db = SessionLocal()
    try:
        from sqlalchemy import func
        rows = (
            db.query(ReadinessMeasure.pillar, func.count(ReadinessMeasure.id))
            .group_by(ReadinessMeasure.pillar)
            .order_by(ReadinessMeasure.pillar)
            .all()
        )
        print("Pillar distribution:")
        for pillar, n in rows:
            print(f"  {pillar}: {n}")
    finally:
        db.close()
    print("Done.")


if __name__ == "__main__":
    main()
