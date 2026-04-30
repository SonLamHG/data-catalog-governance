"""Pillar E — Reproducibility.

For Phase 4: pass when the dataset has at least 1 baseline snapshot.
Phase 5+ may extend to require versioned schema + immutable storage.
"""
from __future__ import annotations

from sqlalchemy.orm import object_session

from app.models.snapshot import ProfilingSnapshot
from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext, bool_to_result


def compute_reproducibility(ctx: MeasureContext) -> MeasureResult:
    session = object_session(ctx.dataset)
    if session is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "Detached dataset"},
            method_used="computed",
        )

    has_baseline = (
        session.query(ProfilingSnapshot)
        .filter_by(dataset_id=ctx.dataset.id, is_baseline=True)
        .first()
        is not None
    )
    snapshot_count = (
        session.query(ProfilingSnapshot)
        .filter_by(dataset_id=ctx.dataset.id)
        .count()
    )

    return bool_to_result(
        has_baseline,
        raw_value={
            "has_baseline": has_baseline,
            "snapshot_count": snapshot_count,
        },
    )
