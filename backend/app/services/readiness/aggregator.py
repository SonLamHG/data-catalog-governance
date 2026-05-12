"""Aggregator: combines per-measure results into pillar + overall tier/score.

Decision (ADR Q4): hybrid scheme.
  - tier  = min(pillar_tiers)        ← weakest-link, qualifying semantic
  - score = Σ measure_score × weight ← weighted, progress semantic
  - hard_veto: any measure with is_hard_veto=true and failed veto_condition
               forces overall tier=0 regardless of other scores

Per-measure weight comes from the active profile's `measure_weights` map
(default 1.0). Pillar weights also come from the profile (must sum to 1.0
— validated in seed script).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.dataset import Dataset
from app.models.readiness_v2 import ReadinessMeasure, ReadinessProfile
from app.services.readiness.measure_registry import MeasureResult


@dataclass(frozen=True)
class PerMeasureRow:
    measure: ReadinessMeasure
    result: MeasureResult


@dataclass(frozen=True)
class PillarSummary:
    tier: int
    score: float
    measure_count: int

    def as_dict(self) -> dict[str, Any]:
        return {"tier": self.tier, "score": round(self.score, 2), "measure_count": self.measure_count}


@dataclass(frozen=True)
class AggregateResult:
    tier: int
    score: float
    pillar_scores: dict[str, PillarSummary]
    veto_failed: list[str]


def _check_veto(
    measure: ReadinessMeasure,
    result: MeasureResult,
    dataset: Dataset,
    rows: list["PerMeasureRow"],
) -> bool:
    """Return True if this measure's veto condition is *triggered* (= veto fail).

    Conditions supported:
      {"requires": "<other_measure_code>"}        — applies ONLY when this measure
                                                    itself is failing (score<50).
                                                    Veto lifted if the named measure
                                                    passes (score>=50).
                                                    Intent: "PII detected → veto
                                                    unless consent measure passes."
      {"applies_to_sensitivity": ["confidential","restricted"]}
                                                  — only veto for matching sensitivity.
    Default rule when no `requires`: veto fires when this measure's own score < 50.
    """
    if not measure.is_hard_veto:
        return False
    cond = measure.veto_condition or {}

    # Sensitivity gate: only veto if dataset matches sensitivity scope.
    sens_scope = cond.get("applies_to_sensitivity")
    if sens_scope and dataset.sensitivity_level not in sens_scope:
        return False

    # Cross-measure dependency: precondition is that THIS measure itself is failing
    # (e.g. PII actually detected). A passing pii_detected score means there's
    # nothing for consent to gate against. Then, if failing, the named measure
    # (e.g. consent) can LIFT the veto by passing.
    requires_code = cond.get("requires")
    if requires_code:
        if result.score >= 50:
            return False  # this measure itself is healthy → no veto to lift
        for r in rows:
            if r.measure.code == requires_code:
                return r.result.score < 50
        # If required measure not present in this assessment → veto stands.
        return True

    # Default rule: failing the measure (score < 50) triggers veto.
    return result.score < 50


def aggregate(
    rows: list[PerMeasureRow],
    profile: ReadinessProfile,
    dataset: Dataset,
) -> AggregateResult:
    """Compute pillar and overall summaries from per-measure rows."""
    if not rows:
        return AggregateResult(
            tier=0,
            score=0.0,
            pillar_scores={p: PillarSummary(0, 0.0, 0) for p in "ABCDE"},
            veto_failed=[],
        )

    pillar_weights = profile.pillar_weights or {}
    measure_weights = profile.measure_weights or {}

    # ---- Per-pillar aggregation -----------------------------------------
    by_pillar: dict[str, list[PerMeasureRow]] = {}
    for row in rows:
        by_pillar.setdefault(row.measure.pillar, []).append(row)

    pillar_summaries: dict[str, PillarSummary] = {}
    for p in "ABCDE":
        pillar_rows = by_pillar.get(p, [])
        if not pillar_rows:
            pillar_summaries[p] = PillarSummary(tier=0, score=0.0, measure_count=0)
            continue

        # Weighted score within pillar.
        weighted_sum = 0.0
        weight_sum = 0.0
        tiers = []
        for r in pillar_rows:
            w = float(measure_weights.get(r.measure.code, 1.0))
            weighted_sum += r.result.score * w
            weight_sum += w
            tiers.append(r.result.tier)
        pillar_score = weighted_sum / weight_sum if weight_sum > 0 else 0.0
        pillar_tier = min(tiers) if tiers else 0
        pillar_summaries[p] = PillarSummary(
            tier=pillar_tier,
            score=pillar_score,
            measure_count=len(pillar_rows),
        )

    # ---- Veto check ------------------------------------------------------
    veto_failed: list[str] = []
    for row in rows:
        if _check_veto(row.measure, row.result, dataset, rows):
            veto_failed.append(row.measure.code)

    # ---- Overall tier (weakest-link of pillars that have measures) ------
    populated_pillars = [s for s in pillar_summaries.values() if s.measure_count > 0]
    if not populated_pillars:
        overall_tier = 0
    elif veto_failed:
        overall_tier = 0
    else:
        overall_tier = min(s.tier for s in populated_pillars)

    # ---- Overall score (weighted by pillar_weights, normalized by populated pillars) ----
    weight_sum = 0.0
    weighted = 0.0
    for p in "ABCDE":
        s = pillar_summaries[p]
        if s.measure_count == 0:
            continue
        w = float(pillar_weights.get(p, 0.0))
        weighted += s.score * w
        weight_sum += w
    overall_score = weighted / weight_sum if weight_sum > 0 else 0.0

    return AggregateResult(
        tier=overall_tier,
        score=overall_score,
        pillar_scores=pillar_summaries,
        veto_failed=veto_failed,
    )
