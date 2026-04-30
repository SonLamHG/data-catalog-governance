"""Pillar E — Volume sufficiency.

Heuristic: rows ≥ 10k = sufficient for most ML use-cases. Reproducibility
of the threshold is a project decision; cap chosen for e-commerce datasets.
Steward can override the threshold per-dataset via source connection metadata
(future hook).
"""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext, bool_to_result


MIN_ROWS_FOR_ML = 10_000


def compute_volume(ctx: MeasureContext) -> MeasureResult:
    if ctx.source is None or ctx.connector is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "No source connection — cannot count rows"},
            method_used="computed",
        )
    try:
        total = ctx.connector.count(ctx.source.source_table)
    except Exception as exc:  # noqa: BLE001
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": f"Count failed: {exc}"},
            method_used="computed",
        )

    passed = total >= MIN_ROWS_FOR_ML
    return bool_to_result(
        passed,
        raw_value={
            "row_count": total,
            "threshold": MIN_ROWS_FOR_ML,
            "passed": passed,
        },
    )
