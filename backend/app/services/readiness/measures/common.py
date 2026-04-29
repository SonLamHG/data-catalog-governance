"""Shared helpers for measure compute functions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.services.readiness.measure_registry import MeasureResult

if TYPE_CHECKING:
    from app.models.dataset import Dataset
    from app.models.dataset_source import DatasetSourceConnection
    from app.services.readiness.connectors.base import Connector


@dataclass
class MeasureContext:
    """Bundle passed to every compute fn — avoids long signatures."""
    dataset: "Dataset"
    source: "DatasetSourceConnection | None"
    connector: "Connector | None"
    options: dict | None = None


def score_to_tier(score: float, thresholds: dict[str, float]) -> int:
    """Map a 0-100 score to tier 0-5 using ascending thresholds.

    `thresholds` like {"1": 20, "2": 40, "3": 60, "4": 80, "5": 95} —
    score >= thresholds[k] qualifies for tier int(k).

    For "lower is better" (e.g. days), pass thresholds where higher key
    has *lower* numeric value: {"5": 7, "4": 30, "3": 90, "2": 180, "1": 365}.
    Caller invokes `days_to_tier` instead in that case.
    """
    tier = 0
    for tier_str, threshold in sorted(thresholds.items(), key=lambda x: int(x[0])):
        if score >= threshold:
            tier = int(tier_str)
    return tier


def days_to_tier(days: float, thresholds: dict[str, float]) -> int:
    """For 'lower is better' measures (e.g. days since last update).

    `thresholds` like {"5": 7, "4": 30, "3": 90, "2": 180, "1": 365}:
    days <= thresholds["5"] → tier 5, etc. Above the loosest = tier 0.
    """
    # Sort tiers high → low so we accept the highest tier whose threshold we meet.
    tier = 0
    for tier_str, threshold in sorted(thresholds.items(), key=lambda x: -int(x[0])):
        if days <= threshold:
            tier = int(tier_str)
            break
    return tier


def days_to_score(days: float, sla_days: float) -> float:
    """Convert 'days since' to 0-100 score where days <= sla = 100, then linear decay."""
    if days <= 0:
        return 100.0
    if days <= sla_days:
        return 100.0
    # Linear decay: 100% at SLA, 0% at 4×SLA
    decay_ratio = (days - sla_days) / (3 * sla_days)
    return max(0.0, min(100.0, 100.0 * (1.0 - decay_ratio)))


def bool_to_result(
    passed: bool,
    *,
    raw_value: dict | None = None,
    method: str = "computed",
) -> MeasureResult:
    """Boolean measures always tier 5 if passed, 0 if failed."""
    return MeasureResult(
        tier=5 if passed else 0,
        score=100.0 if passed else 0.0,
        raw_value=raw_value or {"passed": passed},
        method_used=method,
    )


def reason_evidence(reason: str) -> dict:
    """Standard evidence shape for explanatory reasons."""
    return {"reason": reason}
