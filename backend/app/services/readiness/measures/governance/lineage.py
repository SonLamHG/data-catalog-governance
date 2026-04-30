"""Pillar C — Lineage completeness (ISO/IEC 5259-2 §7.4 traceability).

Score reflects how well the dataset's upstream provenance is documented:
  - 0 incoming edges → 0%
  - source_system declared but no edges → 30%
  - has direct upstream edges → 70-100% based on count
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.lineage import LineageEdge
from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import MeasureContext, score_to_tier


def compute_lineage_completeness(ctx: MeasureContext) -> MeasureResult:
    measure = get_measure("governance.lineage_completeness")

    # We need a session — pull from the dataset's relationship.
    # ctx.dataset is bound to a session; access columns triggers lazy load.
    # For lineage we query directly via the session that owns the dataset.
    from sqlalchemy.orm import object_session

    session: Session | None = object_session(ctx.dataset)
    if session is None:
        # Fallback: rely on session-less heuristic (source_system only)
        score = 30.0 if ctx.dataset.source_system else 0.0
        return MeasureResult(
            tier=score_to_tier(score, measure.tier_thresholds),
            score=score,
            raw_value={
                "incoming_edges": 0,
                "reason": "Detached dataset; cannot query lineage",
            },
            method_used="computed",
        )

    incoming_count = (
        session.query(LineageEdge)
        .filter(LineageEdge.target_dataset_id == ctx.dataset.id)
        .count()
    )

    has_source = bool(ctx.dataset.source_system)

    # Scoring:
    # - 0 edges, no source_system → 0
    # - 0 edges but source_system declared → 30 (we know origin, just no traced flow)
    # - 1 edge → 70
    # - 2+ edges → 100
    if incoming_count == 0:
        score = 30.0 if has_source else 0.0
    elif incoming_count == 1:
        score = 70.0
    else:
        score = 100.0

    tier = score_to_tier(score, measure.tier_thresholds)
    return MeasureResult(
        tier=tier,
        score=score,
        raw_value={
            "incoming_edges": incoming_count,
            "has_source_system": has_source,
            "source_system": ctx.dataset.source_system,
        },
        method_used="computed",
    )
