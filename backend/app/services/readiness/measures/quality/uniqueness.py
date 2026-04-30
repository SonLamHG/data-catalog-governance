"""Pillar A — Uniqueness measures (ISO/IEC 5259-2 §6.7).

Phase 1: PK uniqueness only. Entity uniqueness (fuzzy) lands in Phase 4.
"""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    reason_evidence,
    score_to_tier,
)


def compute_pk(ctx: MeasureContext) -> MeasureResult:
    """% primary keys that are unique. 100% means no duplicates."""
    measure = get_measure("uniqueness.pk")

    if ctx.source is None or ctx.connector is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("No source connection configured"),
            method_used="computed",
        )

    pk_cols = ctx.source.primary_key_columns or []
    if not pk_cols:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence(
                "No primary_key_columns declared in source connection"
            ),
            method_used="computed",
        )

    total, unique = ctx.connector.primary_key_uniqueness(
        ctx.source.source_table, pk_cols
    )

    if total == 0:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={
                "primary_key_columns": pk_cols,
                "total_rows": 0,
                "unique_pk_count": 0,
                "reason": "Empty table — cannot evaluate",
            },
            method_used="computed",
        )

    score = (unique / total) * 100.0
    tier = score_to_tier(score, measure.tier_thresholds)
    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "primary_key_columns": pk_cols,
            "total_rows": total,
            "unique_pk_count": unique,
            "duplicate_pk_count": total - unique,
        },
        method_used="computed",
    )
