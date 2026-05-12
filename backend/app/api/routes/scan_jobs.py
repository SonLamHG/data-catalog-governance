"""Status endpoint for background jobs (Phase 3 Connector roadmap).

Backed by `ai_job_runs`. Single endpoint; FE polls every 1-2s while pending or
running. Once completed/failed the row is terminal — no need to keep polling.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.operations import AIJobRun
from app.models.user import User
from app.schemas.scan_job import ScanJobStatus

router = APIRouter(prefix="/scan-jobs", tags=["scan-jobs"])


@router.get("/{job_id}", response_model=ScanJobStatus)
def get_scan_job(
    job_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Return current status of a background job.

    Open to any authenticated user — having the job_id implies you triggered
    or were referred to it. Tightening to creator-only requires storing
    actor_id on AIJobRun (Phase 4 hardening).
    """
    job = db.get(AIJobRun, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    result = job.result_json or {}
    return ScanJobStatus(
        job_id=job.id,
        dataset_id=job.dataset_id,
        job_type=job.job_type,
        status=job.status,  # type: ignore[arg-type]
        started_at=job.started_at,
        completed_at=job.completed_at,
        assessment_id=result.get("assessment_id"),
        tier=result.get("tier"),
        score=result.get("score"),
        error=result.get("error"),
        error_type=result.get("error_type"),
    )
