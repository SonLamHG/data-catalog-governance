"""Pillar C — Review cadence compliance (ISO/IEC 5259-3 §6.3).

Checks days since last_reviewed_at vs SLA per sensitivity level.
Reuses the cert_authority expiry policy as the SLA cadence.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.readiness.cert_authority import expiry_days_for
from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    days_to_score,
    days_to_tier,
    reason_evidence,
)


def compute_review_cadence(ctx: MeasureContext) -> MeasureResult:
    measure = get_measure("governance.review_cadence")
    sla_days = expiry_days_for(ctx.dataset.sensitivity_level)

    last_reviewed = ctx.dataset.last_reviewed_at
    if last_reviewed is None:
        # Never reviewed — return 0 with explanatory reason.
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={
                "sla_days": sla_days,
                "sensitivity": ctx.dataset.sensitivity_level,
                "reason": "Dataset never reviewed (last_reviewed_at is null)",
            },
            method_used="computed",
        )

    if last_reviewed.tzinfo is None:
        last_reviewed = last_reviewed.replace(tzinfo=timezone.utc)
    days = (datetime.now(timezone.utc) - last_reviewed).total_seconds() / 86400.0

    score = days_to_score(days, sla_days)
    tier = days_to_tier(days, measure.tier_thresholds)
    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "last_reviewed_at": last_reviewed.isoformat(),
            "days_since": round(days, 2),
            "sla_days": sla_days,
            "sensitivity": ctx.dataset.sensitivity_level,
        },
        method_used="computed",
    )
