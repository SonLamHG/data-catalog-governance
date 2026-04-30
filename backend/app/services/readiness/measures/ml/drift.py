"""Pillar E — Feature drift vs baseline (PSI).

Compares the latest captured snapshot to the baseline snapshot. PSI is
averaged across columns (excluding _other_ artifacts). Lower PSI = better.

If no baseline yet, returns tier 0 with explanatory reason — measure
becomes meaningful only after baseline is set (auto after 3 snapshots
or manually promoted).
"""
from __future__ import annotations

from sqlalchemy.orm import object_session

from app.models.snapshot import ProfilingSnapshot
from app.services.readiness.drift import (
    PSI_THRESHOLD_MILD,
    PSI_THRESHOLD_SEVERE,
    psi_from_histograms,
    psi_from_value_counts,
)
from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import MeasureContext


def _psi_to_score_and_tier(avg_psi: float) -> tuple[float, int]:
    """Map average PSI to a 0-100 score (inverse) and tier.

    PSI 0.0 → 100; PSI 0.5 → 0; linear in between.
    Tiers from registry thresholds (interpreted as 'PSI ceiling per tier').
    """
    measure = get_measure("ml.drift.feature")
    score = max(0.0, 100.0 * (1.0 - avg_psi / 0.5))

    # Tier mapping: registry has {5: 0.05, 4: 0.10, 3: 0.20, 2: 0.30, 1: 0.50}
    # → tier = highest k such that avg_psi <= threshold
    tier = 0
    for tier_str, ceiling in sorted(
        measure.tier_thresholds.items(), key=lambda x: -int(x[0])
    ):
        if avg_psi <= ceiling:
            tier = int(tier_str)
            break
    return round(score, 2), tier


def compute_drift_feature(ctx: MeasureContext) -> MeasureResult:
    session = object_session(ctx.dataset)
    if session is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "Detached dataset"},
            method_used="computed",
        )

    # Need a baseline + a current snapshot.
    baseline = (
        session.query(ProfilingSnapshot)
        .filter_by(dataset_id=ctx.dataset.id, is_baseline=True)
        .order_by(ProfilingSnapshot.captured_at.desc())
        .first()
    )
    if baseline is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "No baseline snapshot — drift not measurable"},
            method_used="computed",
        )

    # Latest non-baseline snapshot OR latest in general
    current = (
        session.query(ProfilingSnapshot)
        .filter_by(dataset_id=ctx.dataset.id)
        .order_by(ProfilingSnapshot.captured_at.desc())
        .first()
    )
    if current is None or current.id == baseline.id:
        # Only one snapshot exists and it IS the baseline → no drift to measure
        return MeasureResult(
            tier=5,
            score=100.0,
            raw_value={"reason": "Only baseline exists; no comparison snapshot yet"},
            method_used="computed",
        )

    # Compare per column
    base_cols: dict = baseline.column_stats or {}
    curr_cols: dict = current.column_stats or {}
    common = set(base_cols) & set(curr_cols)
    if not common:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "No common columns between baseline and current"},
            method_used="computed",
        )

    per_column_psi = {}
    psi_values = []
    for col in sorted(common):
        b = base_cols[col]
        c = curr_cols[col]
        if b.get("type") != c.get("type"):
            continue  # type drift — skip column for PSI calc
        if b.get("type") == "numeric":
            res = psi_from_histograms(b.get("histogram", {}), c.get("histogram", {}))
        elif b.get("type") == "categorical":
            res = psi_from_value_counts(
                b.get("value_counts", {}), c.get("value_counts", {})
            )
        else:
            continue
        per_column_psi[col] = res.psi
        psi_values.append(res.psi)

    if not psi_values:
        return MeasureResult(
            tier=5,
            score=100.0,
            raw_value={"reason": "No comparable columns; treated as no drift"},
            method_used="computed",
        )

    avg_psi = sum(psi_values) / len(psi_values)
    score, tier = _psi_to_score_and_tier(avg_psi)

    return MeasureResult(
        tier=tier,
        score=score,
        raw_value={
            "average_psi": round(avg_psi, 4),
            "per_column_psi": {k: round(v, 4) for k, v in per_column_psi.items()},
            "baseline_snapshot_id": baseline.id,
            "baseline_captured_at": baseline.captured_at.isoformat(),
            "current_snapshot_id": current.id,
            "current_captured_at": current.captured_at.isoformat(),
            "thresholds": {
                "mild": PSI_THRESHOLD_MILD,
                "severe": PSI_THRESHOLD_SEVERE,
            },
        },
        method_used="computed",
    )
