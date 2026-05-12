"""Pillar A — Currentness/freshness (ISO/IEC 5259-2 §6.5).

Days since the freshness column's MAX value vs SLA per dataset.
SLA falls back to dataset-level default if not declared on source connection.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    days_to_score,
    days_to_tier,
    reason_evidence,
)

DEFAULT_SLA_DAYS = 30


def compute_freshness(ctx: MeasureContext) -> MeasureResult:
    measure = get_measure("currentness.freshness")

    if ctx.source is None or ctx.connector is None:
        # Fallback: use catalog's last_scanned_at metadata when no source.
        last = ctx.dataset.last_scanned_at
        if last is None:
            return MeasureResult(
                tier=0,
                score=0.0,
                raw_value=reason_evidence(
                    "No source connection and no last_scanned_at metadata"
                ),
                method_used="computed",
            )
        days = _days_since(last)
        score = days_to_score(days, DEFAULT_SLA_DAYS)
        tier = days_to_tier(days, measure.tier_thresholds)
        return MeasureResult(
            tier=tier,
            score=round(score, 2),
            raw_value={
                "source": "catalog.last_scanned_at",
                "days_since": round(days, 2),
                "sla_days": DEFAULT_SLA_DAYS,
            },
            method_used="computed",
        )

    if not ctx.source.freshness_column:
        # Static / reference table — fall back to catalog metadata.
        last = ctx.dataset.last_scanned_at
        if last is None:
            return MeasureResult(
                tier=0,
                score=0.0,
                raw_value=reason_evidence(
                    "No freshness_column declared on source and no last_scanned_at metadata"
                ),
                method_used="computed",
            )
        days = _days_since(last)
        score = days_to_score(days, DEFAULT_SLA_DAYS)
        tier = days_to_tier(days, measure.tier_thresholds)
        return MeasureResult(
            tier=tier,
            score=round(score, 2),
            raw_value={
                "source": "catalog.last_scanned_at (no freshness_column on source)",
                "days_since": round(days, 2),
                "sla_days": DEFAULT_SLA_DAYS,
            },
            method_used="computed",
        )

    last = ctx.connector.last_modified(ctx.source.source_table, ctx.source.freshness_column)
    if last is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence(
                f"freshness_column {ctx.source.freshness_column!r} returned NULL"
            ),
            method_used="computed",
        )

    days = _days_since(last)
    sla = ctx.source.freshness_sla_days or DEFAULT_SLA_DAYS
    score = days_to_score(days, sla)
    tier = days_to_tier(days, measure.tier_thresholds)

    return MeasureResult(
        tier=tier,
        score=round(score, 2),
        raw_value={
            "freshness_column": ctx.source.freshness_column,
            "last_value": last.isoformat(),
            "days_since": round(days, 2),
            "sla_days": sla,
        },
        method_used="computed",
    )


def _days_since(when: datetime) -> float:
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    delta = datetime.now(timezone.utc) - when
    return delta.total_seconds() / 86400.0
