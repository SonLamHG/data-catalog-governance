"""Pillar D — Security measures.

risk.security.access_control: Asserted from catalog state.
  - Dataset has owner assigned (proxy for accountable principal)
  - Sensitivity classified (so policy engine can enforce)
  - For confidential/restricted, additionally requires owner

Phase 5 will integrate with actual source access logs (e.g. Snowflake
GRANTs, AWS IAM policies) — Phase 3 is asserted.
"""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext, bool_to_result


def compute_access_control(ctx: MeasureContext) -> MeasureResult:
    has_owner = bool(ctx.dataset.owner_id)
    has_sensitivity = bool(ctx.dataset.sensitivity_level)
    sens = (ctx.dataset.sensitivity_level or "").lower()
    needs_strong = sens in ("confidential", "restricted")

    if needs_strong:
        passed = has_owner and has_sensitivity
    else:
        passed = has_sensitivity  # at least classification

    return bool_to_result(
        passed,
        raw_value={
            "has_owner": has_owner,
            "has_sensitivity_classification": has_sensitivity,
            "sensitivity_level": sens or None,
            "requires_strong_controls": needs_strong,
            "passed": passed,
        },
        method="asserted",
    )
