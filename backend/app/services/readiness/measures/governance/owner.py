"""Pillar C — Owner assignment (DAMA + ISO/IEC 5259-5 §5.2)."""
from __future__ import annotations

from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext, bool_to_result


def compute_owner(ctx: MeasureContext) -> MeasureResult:
    """Dataset has an active owner assigned."""
    owner = getattr(ctx.dataset, "owner", None)
    has_owner = owner is not None and bool(getattr(owner, "name", "").strip())
    return bool_to_result(
        has_owner,
        raw_value={
            "has_owner": has_owner,
            "owner_id": ctx.dataset.owner_id,
            "owner_name": owner.name if owner else None,
        },
    )
