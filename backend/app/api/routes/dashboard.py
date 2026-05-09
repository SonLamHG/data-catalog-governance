from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.dataset import Dataset
from app.models.operations import AIJobRun
from app.schemas.dashboard import DashboardMetrics
from app.services import policy_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardMetrics)
def get_dashboard(db: Session = Depends(get_db)):
    metrics = policy_service.get_dashboard_metrics(db)
    return DashboardMetrics(**metrics)


# ---- Drift summary (Phase 5 surfacing) ----------------------------------


class DriftEvent(BaseModel):
    dataset_id: int
    dataset_name: str
    completed_at: datetime
    status: str  # completed | failed
    columns_added: int
    columns_removed: int
    columns_type_changed: int
    columns_nullable_changed: int


class DriftSummaryResponse(BaseModel):
    window_hours: int
    drift_events: list[DriftEvent]
    failed_crawls: list[DriftEvent]


@router.get("/drift-summary", response_model=DriftSummaryResponse)
def drift_summary(
    hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
):
    """Recent crawl outcomes — drift detected + failed crawls.

    Source: ai_job_runs (job_type='connection_crawl'). Dashboard widget reads
    from here so admin sees overnight events without paging through audit log.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = (
        db.query(AIJobRun, Dataset)
        .join(Dataset, Dataset.id == AIJobRun.dataset_id)
        .filter(
            AIJobRun.job_type == "connection_crawl",
            AIJobRun.completed_at.is_not(None),
            AIJobRun.completed_at >= since,
        )
        .order_by(AIJobRun.completed_at.desc())
        .limit(50)
        .all()
    )

    drift: list[DriftEvent] = []
    failed: list[DriftEvent] = []
    for job, ds in rows:
        rj = job.result_json or {}
        ev = DriftEvent(
            dataset_id=ds.id,
            dataset_name=ds.name,
            completed_at=job.completed_at,
            status=job.status,
            columns_added=int(rj.get("columns_added", 0)),
            columns_removed=int(rj.get("columns_removed", 0)),
            columns_type_changed=int(rj.get("columns_type_changed", 0)),
            columns_nullable_changed=int(rj.get("columns_nullable_changed", 0)),
        )
        if job.status == "failed":
            failed.append(ev)
        elif rj.get("drift_detected"):
            drift.append(ev)

    return DriftSummaryResponse(
        window_hours=hours, drift_events=drift, failed_crawls=failed
    )
