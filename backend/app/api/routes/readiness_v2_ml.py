"""ML-fitness + drift endpoints (Phase 4)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.models.snapshot import ProfilingSnapshot
from app.models.user import User
from app.schemas.snapshot import (
    DriftHistory,
    DriftPoint,
    PromoteBaselineRequest,
    SnapshotDetail,
    SnapshotSummary,
)
from app.services.readiness import baseline_manager
from app.services.readiness.drift import psi_from_histograms, psi_from_value_counts

router = APIRouter(prefix="/readiness", tags=["readiness-v2-ml"])


def _summary(s: ProfilingSnapshot) -> SnapshotSummary:
    return SnapshotSummary(
        id=s.id,
        dataset_id=s.dataset_id,
        assessment_id=s.assessment_id,
        total_rows=s.total_rows,
        sample_size=s.sample_size,
        is_baseline=s.is_baseline,
        captured_at=s.captured_at,
        baseline_promoted_at=s.baseline_promoted_at,
        baseline_promoted_by=s.baseline_promoted_by,
        baseline_promote_reason=s.baseline_promote_reason,
        column_count=len(s.column_stats or {}),
    )


@router.get(
    "/datasets/{dataset_id}/snapshots",
    response_model=list[SnapshotSummary],
)
def list_snapshots(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(30, ge=1, le=200),
):
    items = baseline_manager.list_snapshots(db, dataset_id, limit=limit)
    return [_summary(s) for s in items]


@router.get(
    "/snapshots/{snapshot_id}",
    response_model=SnapshotDetail,
)
def get_snapshot(
    snapshot_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    s = db.get(ProfilingSnapshot, snapshot_id)
    if not s:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return SnapshotDetail(
        **_summary(s).model_dump(),
        column_stats=s.column_stats or {},
    )


@router.post(
    "/snapshots/{snapshot_id}/promote-baseline",
    response_model=SnapshotSummary,
)
def promote_baseline(
    snapshot_id: int,
    body: PromoteBaselineRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward", "dqo"))],
):
    try:
        snapshot = baseline_manager.promote_baseline(
            db, snapshot_id, current_user, body.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.commit()
    db.refresh(snapshot)
    return _summary(snapshot)


@router.get(
    "/datasets/{dataset_id}/drift",
    response_model=DriftHistory,
)
def drift_history(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(20, ge=1, le=100),
):
    """Compute PSI of each non-baseline snapshot vs the baseline.

    Used by the FE drift trend chart.
    """
    baseline = baseline_manager.get_baseline(db, dataset_id)
    if baseline is None:
        return DriftHistory(dataset_id=dataset_id, baseline_snapshot_id=None, points=[])

    others = (
        db.query(ProfilingSnapshot)
        .filter(
            ProfilingSnapshot.dataset_id == dataset_id,
            ProfilingSnapshot.id != baseline.id,
        )
        .order_by(ProfilingSnapshot.captured_at.desc())
        .limit(limit)
        .all()
    )

    points: list[DriftPoint] = []
    base_cols: dict = baseline.column_stats or {}
    for snap in others:
        curr_cols: dict = snap.column_stats or {}
        common = set(base_cols) & set(curr_cols)
        per_col: dict[str, float] = {}
        psi_values: list[float] = []
        for col in sorted(common):
            b = base_cols[col]
            c = curr_cols[col]
            if b.get("type") != c.get("type"):
                continue
            if b.get("type") == "numeric":
                res = psi_from_histograms(b.get("histogram", {}), c.get("histogram", {}))
            elif b.get("type") == "categorical":
                res = psi_from_value_counts(
                    b.get("value_counts", {}), c.get("value_counts", {})
                )
            else:
                continue
            per_col[col] = round(res.psi, 4)
            psi_values.append(res.psi)

        avg_psi = sum(psi_values) / len(psi_values) if psi_values else 0.0
        from app.services.readiness.drift import classify_drift

        points.append(
            DriftPoint(
                snapshot_id=snap.id,
                captured_at=snap.captured_at,
                average_psi=round(avg_psi, 4),
                severity=classify_drift(avg_psi),
                per_column=per_col,
            )
        )

    # Sort points oldest → newest for chart
    points.sort(key=lambda p: p.captured_at)
    return DriftHistory(
        dataset_id=dataset_id,
        baseline_snapshot_id=baseline.id,
        points=points,
    )
