"""Pillar B — Findable measures (FAIR + ISO/IEC 5259-2 §7.1).

Metadata-only — no source connection needed.
"""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    bool_to_result,
    score_to_tier,
)


def compute_identifier(ctx: MeasureContext) -> MeasureResult:
    """Dataset has a persistent identifier (slug + canonical URI implied)."""
    has_slug = bool(ctx.dataset.slug and ctx.dataset.slug.strip())
    has_name = bool(ctx.dataset.name and ctx.dataset.name.strip())
    passed = has_slug and has_name
    return bool_to_result(
        passed,
        raw_value={
            "has_slug": has_slug,
            "has_name": has_name,
            "slug": ctx.dataset.slug,
        },
    )


def compute_indexed(ctx: MeasureContext) -> MeasureResult:
    """Has ≥3 tags. Indexing in search engine is implicit (we search on demand)."""
    measure = get_measure("findable.indexed")
    tag_count = len(ctx.dataset.tags or [])

    # Score scales linearly: 0 tags = 0, 5+ tags = 100.
    if tag_count >= 5:
        score = 100.0
    elif tag_count == 0:
        score = 0.0
    else:
        score = (tag_count / 5.0) * 100.0

    tier = score_to_tier(score, measure.tier_thresholds)
    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "tag_count": tag_count,
            "tags": [t.tag for t in (ctx.dataset.tags or [])][:10],
        },
        method_used="computed",
    )
