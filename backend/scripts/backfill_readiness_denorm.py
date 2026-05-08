"""One-shot backfill: copy V2 readiness tier/score onto the dataset row.

Usage (dry-run first):
    python -m scripts.backfill_readiness_denorm --dry-run
    python -m scripts.backfill_readiness_denorm --apply

What it does:
  - For each dataset that has at least one ReadinessAssessmentV2 row, picks
    the latest by `computed_at` and writes its `score` and (tier-mapped)
    `level` onto `datasets.readiness_score` / `datasets.readiness_level`.
  - The dataset list view reads those denormalized columns directly; pre-fix,
    the V2 assess service never populated them, so connector-imported rows
    rendered "0" in the UI.

Idempotent — already-in-sync rows are skipped.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import and_, func

from app.core.database import SessionLocal
from app.models.dataset import Dataset
from app.models.readiness_v2 import ReadinessAssessmentV2
from app.services.readiness.assess_service import _TIER_TO_LEVEL


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Actually write changes")
    parser.add_argument("--dry-run", action="store_true", help="No-op (default)")
    args = parser.parse_args()

    apply = args.apply and not args.dry_run

    db = SessionLocal()
    try:
        latest = (
            db.query(
                ReadinessAssessmentV2.dataset_id.label("dataset_id"),
                func.max(ReadinessAssessmentV2.computed_at).label("max_at"),
            )
            .group_by(ReadinessAssessmentV2.dataset_id)
            .subquery()
        )

        rows = (
            db.query(Dataset, ReadinessAssessmentV2)
            .join(ReadinessAssessmentV2, ReadinessAssessmentV2.dataset_id == Dataset.id)
            .join(
                latest,
                and_(
                    ReadinessAssessmentV2.dataset_id == latest.c.dataset_id,
                    ReadinessAssessmentV2.computed_at == latest.c.max_at,
                ),
            )
            .all()
        )

        if not rows:
            print("No V2 assessments found — nothing to backfill.")
            return 0

        updated = 0
        skipped = 0
        for dataset, assessment in rows:
            new_score = round(float(assessment.score), 2)
            new_level = _TIER_TO_LEVEL.get(assessment.tier, "not_assessed")

            current_score = (
                round(float(dataset.readiness_score), 2)
                if dataset.readiness_score is not None
                else None
            )
            if current_score == new_score and dataset.readiness_level == new_level:
                skipped += 1
                continue

            print(
                f"  ds={dataset.id:>4} {dataset.name:<32}"
                f" score: {current_score!r:>8} -> {new_score:<6}"
                f" level: {dataset.readiness_level!r:>16} -> {new_level}"
            )
            if apply:
                dataset.readiness_score = new_score
                dataset.readiness_level = new_level
            updated += 1

        if apply:
            db.commit()
            print(f"\nApplied: {updated} updated, {skipped} already in sync.")
        else:
            print(f"\nDry-run: would update {updated}, skip {skipped}. Re-run with --apply.")

        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
