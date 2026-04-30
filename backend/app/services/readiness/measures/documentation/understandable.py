"""Pillar B — Understandable measures (ISO/IEC 5259-2 §7.2).

Metadata-only.
"""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    bool_to_result,
    score_to_tier,
)


MIN_BUSINESS_DESC_CHARS = 50
MIN_COLUMN_DESC_CHARS = 10


def compute_business_desc(ctx: MeasureContext) -> MeasureResult:
    """Has business_description ≥ 50 chars and distinct from technical description."""
    biz = (ctx.dataset.business_description or "").strip()
    tech = (ctx.dataset.description or "").strip()

    has_biz = len(biz) >= MIN_BUSINESS_DESC_CHARS
    distinct = biz != tech if has_biz else False
    passed = has_biz and (distinct or not tech)

    return bool_to_result(
        passed,
        raw_value={
            "business_description_length": len(biz),
            "min_required": MIN_BUSINESS_DESC_CHARS,
            "distinct_from_technical": distinct,
            "has_business_description": has_biz,
        },
    )


def compute_column_docs(ctx: MeasureContext) -> MeasureResult:
    """% columns whose description ≥ 10 chars."""
    measure = get_measure("understandable.column_docs")
    cols = ctx.dataset.columns or []
    if not cols:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"column_count": 0, "reason": "Dataset has no schema columns"},
            method_used="computed",
        )

    documented = sum(
        1 for c in cols if c.description and len(c.description.strip()) >= MIN_COLUMN_DESC_CHARS
    )
    score = (documented / len(cols)) * 100.0
    tier = score_to_tier(score, measure.tier_thresholds)
    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "documented_count": documented,
            "total_columns": len(cols),
            "documentation_ratio": round(documented / len(cols), 4),
            "min_chars": MIN_COLUMN_DESC_CHARS,
        },
        method_used="computed",
    )
