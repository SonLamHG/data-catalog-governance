"""Pillar E — Class distribution balance via normalized entropy.

For e-commerce datasets we don't always have a designated `target` column,
so the heuristic is:
  1. If source connection declares `target_column`, compute entropy on it.
  2. Else, find the lowest-cardinality categorical column with 2-50 distinct
     values (a plausible target) and use it.
  3. Else, return tier 3 with explanation (cannot compute, neutral).

Normalized entropy = H / log(K) ∈ [0, 1].
  - 1.0 = perfectly balanced
  - <0.5 = severely imbalanced
"""
from __future__ import annotations

import math

from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import MeasureContext, score_to_tier


_MAX_CLASSES_FOR_TARGET_HEURISTIC = 50
_MIN_CLASSES_FOR_TARGET_HEURISTIC = 2


def _normalized_entropy(counts: list[int]) -> float:
    n = sum(counts)
    if n == 0 or len(counts) <= 1:
        return 1.0
    h = 0.0
    for c in counts:
        if c == 0:
            continue
        p = c / n
        h -= p * math.log(p)
    h_max = math.log(len(counts))
    return h / h_max if h_max > 0 else 1.0


def _pick_target_column_stats(column_stats: dict) -> tuple[str | None, dict | None]:
    """Find the most plausible target column from snapshot stats."""
    candidates = []
    for name, stats in column_stats.items():
        if stats.get("type") != "categorical":
            continue
        distinct = stats.get("distinct_count", 0)
        if (
            _MIN_CLASSES_FOR_TARGET_HEURISTIC
            <= distinct
            <= _MAX_CLASSES_FOR_TARGET_HEURISTIC
        ):
            candidates.append((distinct, name, stats))
    if not candidates:
        return None, None
    # Prefer lower cardinality (more likely to be a label)
    candidates.sort(key=lambda x: x[0])
    _, name, stats = candidates[0]
    return name, stats


def compute_balance(ctx: MeasureContext) -> MeasureResult:
    measure = get_measure("ml.balance")

    # Pull latest snapshot for the dataset.
    from sqlalchemy.orm import object_session
    from app.models.snapshot import ProfilingSnapshot

    session = object_session(ctx.dataset)
    if session is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "Detached dataset"},
            method_used="computed",
        )

    snapshot = (
        session.query(ProfilingSnapshot)
        .filter_by(dataset_id=ctx.dataset.id)
        .order_by(ProfilingSnapshot.captured_at.desc())
        .first()
    )
    if snapshot is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "No snapshot yet — run assess first"},
            method_used="computed",
        )

    target_name, target_stats = _pick_target_column_stats(snapshot.column_stats or {})
    if target_stats is None:
        # No plausible target column — return neutral tier 3.
        return MeasureResult(
            tier=3,
            score=70.0,
            raw_value={
                "reason": (
                    f"No categorical column with {_MIN_CLASSES_FOR_TARGET_HEURISTIC}-"
                    f"{_MAX_CLASSES_FOR_TARGET_HEURISTIC} classes — "
                    "cannot infer target. Assigned neutral tier."
                ),
            },
            method_used="computed",
        )

    counts = list(target_stats.get("value_counts", {}).values())
    if not counts:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={
                "reason": "Target column has no value_counts captured",
                "target_column": target_name,
            },
            method_used="computed",
        )

    entropy = _normalized_entropy(counts)
    score = entropy * 100.0
    tier = score_to_tier(entropy, measure.tier_thresholds)

    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "inferred_target_column": target_name,
            "class_count": len(counts),
            "normalized_entropy": round(entropy, 4),
            "value_counts": dict(
                list(target_stats.get("value_counts", {}).items())[:10]
            ),
        },
        method_used="computed",
    )
