"""Pillar A — Completeness measures (ISO/IEC 5259-2 §6.3).

Two measures:
  - completeness.record: % rows where ALL mandatory_columns are non-null.
  - completeness.attribute: avg % non-null cells across all columns.
"""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    reason_evidence,
    score_to_tier,
)


def compute_record(ctx: MeasureContext) -> MeasureResult:
    """% rows that have ALL mandatory columns populated."""
    measure = get_measure("completeness.record")

    if ctx.source is None or ctx.connector is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("No source connection configured for dataset"),
            method_used="computed",
        )

    mandatory = ctx.source.mandatory_columns or []
    if not mandatory:
        # No mandatory cols declared — assume all columns are mandatory.
        mandatory = [c.column_name for c in ctx.dataset.columns if not c.nullable]

    if not mandatory:
        return MeasureResult(
            tier=3,
            score=70.0,
            raw_value=reason_evidence(
                "No mandatory columns declared; treated as default-acceptable"
            ),
            method_used="computed",
        )

    stats = ctx.connector.column_stats(ctx.source.source_table, mandatory)
    if not stats:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("Column stats unavailable"),
            method_used="computed",
        )

    # Approximation: % rows with all mandatory non-null ≈ product of per-col
    # non-null ratios. True conjunction needs row-level scan; this is the
    # cheap sample-based approximation acceptable in Phase 1.
    ratios = [
        s.non_null_count / s.total_count if s.total_count else 0.0
        for s in stats.values()
    ]
    completeness_ratio = 1.0
    for r in ratios:
        completeness_ratio *= r
    score = completeness_ratio * 100.0

    tier = score_to_tier(score, measure.tier_thresholds)
    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "mandatory_columns": mandatory,
            "per_column_non_null_ratio": {
                k: round(s.non_null_count / s.total_count if s.total_count else 0.0, 4)
                for k, s in stats.items()
            },
            "estimated_record_completeness": round(completeness_ratio, 4),
        },
        method_used="computed",
    )


def compute_attribute(ctx: MeasureContext) -> MeasureResult:
    """Average % non-null cells across all dataset columns."""
    measure = get_measure("completeness.attribute")

    if ctx.source is None or ctx.connector is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("No source connection configured"),
            method_used="computed",
        )

    columns = [c.column_name for c in ctx.dataset.columns]
    if not columns:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("Dataset has no schema columns"),
            method_used="computed",
        )

    stats = ctx.connector.column_stats(ctx.source.source_table, columns)
    if not stats:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("Column stats unavailable"),
            method_used="computed",
        )

    ratios = []
    per_col = {}
    for col, s in stats.items():
        if s.total_count:
            ratio = s.non_null_count / s.total_count
        else:
            ratio = 0.0
        ratios.append(ratio)
        per_col[col] = round(ratio, 4)

    avg_ratio = sum(ratios) / len(ratios) if ratios else 0.0
    score = avg_ratio * 100.0
    tier = score_to_tier(score, measure.tier_thresholds)

    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "average_non_null_ratio": round(avg_ratio, 4),
            "per_column": per_col,
            "column_count": len(columns),
        },
        method_used="computed",
    )
