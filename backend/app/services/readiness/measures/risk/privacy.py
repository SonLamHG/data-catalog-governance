"""Pillar D — Privacy measures.

  - risk.privacy.pii_detected:
      Scans column names + sample data for PII patterns. Score reflects how
      MUCH PII is in the dataset (more PII = higher risk = lower score).
      Hard-veto unless consent measure passes.

  - risk.privacy.consent:
      Asserted from DPIA approval status. Lifts the pii_detected veto when
      an approved, non-expired DPIA exists for the dataset.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import object_session

from app.models.dpia import DPIAAssessment
from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    bool_to_result,
    reason_evidence,
)
from app.services.readiness.pii import scan_columns


# Sample size cap for PII scanning per column. PII patterns are deterministic
# regex — small samples give reliable signal. Phase 4 may bump for high-volume
# tables.
_PII_SAMPLE_SIZE = 200


def compute_pii_detected(ctx: MeasureContext) -> MeasureResult:
    """Score = inverse of how many columns contain PII.

    Tier mapping (from registry):
      0 columns PII → tier 5 (no risk)
      1 column     → tier 3
      ≥5 columns   → tier 1
    """
    measure = get_measure("risk.privacy.pii_detected")
    columns = list(ctx.dataset.columns or [])
    if not columns:
        return MeasureResult(
            tier=5,  # no columns = no PII risk; trivially safe
            score=100.0,
            raw_value={"reason": "Dataset has no schema columns"},
            method_used="computed",
        )

    column_names = [c.column_name for c in columns]

    # Build sample dict: {column_name: [values]}
    samples: dict[str, list] = {name: [] for name in column_names}
    if ctx.connector and ctx.source:
        try:
            sample_result = ctx.connector.sample(
                ctx.source.source_table, _PII_SAMPLE_SIZE
            )
            for row in sample_result.rows:
                for name in column_names:
                    if name in row:
                        samples[name].append(row[name])
        except Exception:  # noqa: BLE001 — fall back to name-only scan
            pass  # samples remain empty; scan will use column name hints only

    detections = scan_columns(samples)
    pii_columns = [d for d in detections if d.detected_types]
    n_pii = len(pii_columns)

    # Map count → score (inverse)
    if n_pii == 0:
        score = 100.0
        tier = 5
    elif n_pii == 1:
        score = 70.0
        tier = 3
    elif n_pii <= 4:
        score = 40.0
        tier = 2
    else:
        score = 15.0
        tier = 1

    return MeasureResult(
        tier=tier,
        score=score,
        raw_value={
            "pii_columns_count": n_pii,
            "total_columns": len(columns),
            "detected": [
                {
                    "column": d.column_name,
                    "types": d.detected_types,
                    "by_name": d.column_name_match,
                    "by_sample": d.sample_match,
                    "sample_size": d.sample_size,
                }
                for d in pii_columns
            ],
            "scan_method": "regex+name_heuristic",
        },
        method_used="computed",
    )


def compute_consent(ctx: MeasureContext) -> MeasureResult:
    """True iff dataset has an approved, non-expired DPIA."""
    session = object_session(ctx.dataset)
    if session is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value=reason_evidence("Detached dataset; cannot query DPIA"),
            method_used="asserted",
        )

    now = datetime.now(timezone.utc)
    dpia = (
        session.query(DPIAAssessment)
        .filter(DPIAAssessment.dataset_id == ctx.dataset.id, DPIAAssessment.status == "approved")
        .order_by(DPIAAssessment.approved_at.desc())
        .first()
    )

    if dpia is None:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={"reason": "No approved DPIA found", "status": None},
            method_used="asserted",
        )

    if dpia.expires_at and dpia.expires_at < now:
        return MeasureResult(
            tier=0,
            score=0.0,
            raw_value={
                "reason": f"DPIA expired on {dpia.expires_at.isoformat()}",
                "status": "expired",
                "dpia_id": dpia.id,
            },
            method_used="asserted",
        )

    return bool_to_result(
        True,
        raw_value={
            "dpia_id": dpia.id,
            "legal_basis": dpia.legal_basis,
            "approved_at": dpia.approved_at.isoformat() if dpia.approved_at else None,
            "expires_at": dpia.expires_at.isoformat() if dpia.expires_at else None,
            "purpose": dpia.purpose[:200] if dpia.purpose else None,
        },
        method="asserted",
    )
