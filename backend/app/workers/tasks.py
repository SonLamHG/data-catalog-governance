"""Background task definitions.

Tasks open their own DB session — Celery workers run in separate processes
(or in eager-mode in the same thread but outside the FastAPI request scope),
so they can't reuse the request session. Always close in a finally.

Status reporting flows through `ai_job_runs` (existing table). Callers create
the row, hand its id to the task, and the task transitions:
  pending → running → completed | failed
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.models.operations import AIJobRun
from app.workers.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="ai20k.assess_dataset", bind=True)
def assess_dataset_task(
    self,
    *,
    job_id: int,
    dataset_id: int,
    profile_code: str | None,
    computed_by: str,
) -> dict:
    """Run a v2 readiness assessment in the background.

    Returns a small dict so eager-mode callers (and Celery result backend) can
    inspect the outcome without re-querying. The persisted source-of-truth is
    `ai_job_runs.result_json` — this return value is for convenience only.
    """
    # Import here to avoid pulling SQLAlchemy into the celery_app module
    # at import time (which is loaded by the worker boot).
    from app.services.readiness.assess_service import assess as run_assess

    db = SessionLocal()
    try:
        job = db.get(AIJobRun, job_id)
        if job is None:
            # Caller deleted the row before pickup — nothing to do.
            log.warning("assess_dataset_task: AIJobRun %d missing", job_id)
            return {"status": "missing_job", "job_id": job_id}

        job.status = "running"
        db.commit()

        try:
            assessment = run_assess(
                db, dataset_id, profile_code=profile_code, computed_by=computed_by
            )
            db.commit()
            db.refresh(assessment)

            # Score is a Numeric/Decimal in SQLAlchemy — JSON column needs float.
            score_float = float(assessment.score) if assessment.score is not None else None

            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            job.result_json = {
                "assessment_id": assessment.id,
                "tier": assessment.tier,
                "score": score_float,
                "profile_id": assessment.profile_id,
            }
            db.commit()

            return {
                "status": "completed",
                "job_id": job_id,
                "assessment_id": assessment.id,
                "tier": assessment.tier,
                "score": score_float,
            }
        except Exception as exc:  # noqa: BLE001 — record failure shape
            log.exception(
                "assess_dataset_task failed: dataset=%d job=%d", dataset_id, job_id
            )
            db.rollback()
            # Re-fetch job after rollback so we can update it
            job = db.get(AIJobRun, job_id)
            if job is not None:
                job.status = "failed"
                job.completed_at = datetime.now(timezone.utc)
                job.result_json = {
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                }
                db.commit()
            # Eager-mode callers get the exception via task_eager_propagates.
            # Async-mode callers see status='failed' via /scan-jobs/{id}.
            raise
    finally:
        db.close()


def enqueue_assess(
    db,
    *,
    dataset_id: int,
    profile_code: str | None,
    computed_by: str,
) -> AIJobRun:
    """Helper: create AIJobRun + dispatch task. Returns the row (with id).

    Caller is responsible for committing the row creation BEFORE dispatch so
    the worker can find the job by id. This helper handles that ordering.
    """
    job = AIJobRun(
        dataset_id=dataset_id,
        job_type="readiness_assess",
        status="pending",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    assess_dataset_task.delay(
        job_id=job.id,
        dataset_id=dataset_id,
        profile_code=profile_code,
        computed_by=computed_by,
    )
    # In eager mode the task already finished — refresh to get latest status.
    db.refresh(job)
    return job
