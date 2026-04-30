"""Baseline lifecycle manager for profiling snapshots.

Auto-baseline rule (ADR Q6):
  - Auto-promote the 3rd successful snapshot for a dataset (if no baseline yet).
  - Picked snapshot = the one with median sample_size (proxy for "typical run").
    This avoids a freak first scan or a tiny test run becoming the baseline.

Manual override:
  - Steward / DQO calls promote_baseline(snapshot_id, reason).
  - Demotes any existing baseline; sets is_baseline=true on target.
  - Reason is required (audit trail).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from statistics import median

from sqlalchemy.orm import Session

from app.models.snapshot import ProfilingSnapshot
from app.models.user import User
from app.services import audit_service

log = logging.getLogger(__name__)


AUTO_BASELINE_THRESHOLD = 3  # nth snapshot triggers auto-baseline


def has_baseline(db: Session, dataset_id: int) -> bool:
    return (
        db.query(ProfilingSnapshot)
        .filter_by(dataset_id=dataset_id, is_baseline=True)
        .first()
        is not None
    )


def get_baseline(db: Session, dataset_id: int) -> ProfilingSnapshot | None:
    return (
        db.query(ProfilingSnapshot)
        .filter_by(dataset_id=dataset_id, is_baseline=True)
        .order_by(ProfilingSnapshot.captured_at.desc())
        .first()
    )


def list_snapshots(
    db: Session, dataset_id: int, limit: int = 30
) -> list[ProfilingSnapshot]:
    return (
        db.query(ProfilingSnapshot)
        .filter_by(dataset_id=dataset_id)
        .order_by(ProfilingSnapshot.captured_at.desc())
        .limit(limit)
        .all()
    )


def maybe_auto_baseline(db: Session, dataset_id: int) -> ProfilingSnapshot | None:
    """Run after each new snapshot. If criteria met, promote median snapshot."""
    if has_baseline(db, dataset_id):
        return None

    snapshots = (
        db.query(ProfilingSnapshot)
        .filter_by(dataset_id=dataset_id)
        .order_by(ProfilingSnapshot.captured_at.asc())
        .all()
    )
    if len(snapshots) < AUTO_BASELINE_THRESHOLD:
        return None

    sizes = [s.sample_size for s in snapshots]
    med = median(sorted(sizes))
    # Find the snapshot closest to median sample_size
    chosen = min(snapshots, key=lambda s: abs(s.sample_size - med))

    chosen.is_baseline = True
    chosen.baseline_promoted_at = datetime.now(timezone.utc)
    chosen.baseline_promote_reason = (
        f"Auto-baseline at snapshot #{AUTO_BASELINE_THRESHOLD} "
        f"(median sample_size={int(med)})"
    )
    db.flush()
    log.info(
        "Auto-baseline for dataset %d: snapshot %d (sample_size=%d)",
        dataset_id,
        chosen.id,
        chosen.sample_size,
    )
    return chosen


def promote_baseline(
    db: Session,
    snapshot_id: int,
    actor: User,
    reason: str,
) -> ProfilingSnapshot:
    """Manually promote a snapshot to baseline. Demotes any existing baseline."""
    if not reason or len(reason.strip()) < 5:
        raise ValueError("Promote reason required (min 5 chars)")

    snapshot = db.get(ProfilingSnapshot, snapshot_id)
    if snapshot is None:
        raise ValueError(f"Snapshot {snapshot_id} not found")

    # Demote existing baseline (idempotent if none).
    db.query(ProfilingSnapshot).filter_by(
        dataset_id=snapshot.dataset_id, is_baseline=True
    ).update(
        {
            "is_baseline": False,
            # Keep promote metadata as historical record (don't clear).
        },
        synchronize_session=False,
    )

    snapshot.is_baseline = True
    snapshot.baseline_promoted_by = actor.id
    snapshot.baseline_promoted_at = datetime.now(timezone.utc)
    snapshot.baseline_promote_reason = reason

    audit_service.log(
        db,
        actor_id=actor.id,
        action="snapshot_promote_baseline",
        entity_type="profiling_snapshot",
        entity_id=snapshot.id,
        payload={"dataset_id": snapshot.dataset_id, "reason": reason},
    )
    db.flush()
    return snapshot
