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


# ---- Phase 8 — auto-classify on register --------------------------------


@celery_app.task(name="ai20k.classify_dataset", bind=True)
def classify_dataset_task(
    self,
    *,
    job_id: int,
    dataset_id: int,
    computed_by: str,
) -> dict:
    """Run sensitivity classification in the background.

    Mirror of `assess_dataset_task` but for the classification flow. Catalog
    auto-fires this on register (when `AUTO_CLASSIFY_ON_REGISTER=True`). The
    underlying service runs rules + LLM merge and persists a
    SensitivityClassification row.
    """
    from app.services.classification_service import classify_sensitivity

    db = SessionLocal()
    try:
        job = db.get(AIJobRun, job_id)
        if job is None:
            log.warning("classify_dataset_task: AIJobRun %d missing", job_id)
            return {"status": "missing_job", "job_id": job_id}

        job.status = "running"
        db.commit()

        try:
            classification = classify_sensitivity(db, dataset_id)
            db.commit()
            db.refresh(classification)

            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            job.result_json = {
                "classification_id": classification.id,
                "label": classification.label,
                "confidence": (
                    float(classification.confidence)
                    if classification.confidence is not None
                    else None
                ),
                "personal_data_category": classification.personal_data_category,
                "model_version": classification.model_version,
            }
            db.commit()

            return {
                "status": "completed",
                "job_id": job_id,
                "classification_id": classification.id,
                "label": classification.label,
            }
        except Exception as exc:  # noqa: BLE001
            log.exception(
                "classify_dataset_task failed: dataset=%d job=%d",
                dataset_id, job_id,
            )
            db.rollback()
            job = db.get(AIJobRun, job_id)
            if job is not None:
                job.status = "failed"
                job.completed_at = datetime.now(timezone.utc)
                job.result_json = {
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                }
                db.commit()
            raise
    finally:
        db.close()


def enqueue_classify(
    db,
    *,
    dataset_id: int,
    computed_by: str,
) -> AIJobRun:
    """Helper: create AIJobRun + dispatch classify task."""
    job = AIJobRun(
        dataset_id=dataset_id,
        job_type="sensitivity_classify",
        status="pending",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    classify_dataset_task.delay(
        job_id=job.id,
        dataset_id=dataset_id,
        computed_by=computed_by,
    )
    db.refresh(job)
    return job


# ---- Phase 5 — scheduled crawler ----------------------------------------


@celery_app.task(name="ai20k.crawl_connection")
def crawl_connection_task(*, connection_id: int) -> dict:
    """Re-discover schema for one connection. Records an `ai_job_runs` entry
    (job_type='connection_crawl') so audit + history queries work uniformly.

    Failure modes:
      - Connection deleted before pickup → returns {status: 'missing'}
      - Connector unreachable → job marked failed, last_health_status updated
        as side-effect of the inner resync_schema()
      - Schema drift detected → job completes; counts in result_json
    """
    from app.models.dataset_source import DatasetSourceConnection
    from app.services import connection_service
    from app.services.readiness.connectors import ConnectorError

    db = SessionLocal()
    try:
        conn = db.get(DatasetSourceConnection, connection_id)
        if conn is None:
            return {"status": "missing", "connection_id": connection_id}
        dataset_id = conn.dataset_id

        job = AIJobRun(
            dataset_id=dataset_id,
            job_type="connection_crawl",
            status="running",
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        try:
            # actor_id=None tells resync_schema to skip the audit log; the
            # AIJobRun row we just wrote is the canonical record for crawler
            # runs (audit log is reserved for human-initiated changes).
            result = connection_service.resync_schema(
                db, connection_id=connection_id, actor_id=None
            )
        except ConnectorError as exc:
            log.warning(
                "crawl_connection_task: connection %d unreachable: %s",
                connection_id, exc,
            )
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            job.result_json = {"error": str(exc), "error_type": type(exc).__name__}
            db.commit()
            return {
                "status": "failed",
                "connection_id": connection_id,
                "error": str(exc),
            }
        except Exception as exc:  # noqa: BLE001
            log.exception("crawl_connection_task: connection %d crashed", connection_id)
            db.rollback()
            job = db.get(AIJobRun, job.id)
            if job is not None:
                job.status = "failed"
                job.completed_at = datetime.now(timezone.utc)
                job.result_json = {
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                }
                db.commit()
            raise

        # Success → store drift counts so the scheduler can summarise overnight runs.
        if result is None:
            # Connection vanished mid-task; resync returns None.
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            job.result_json = {"error": "connection_disappeared"}
            db.commit()
            return {"status": "failed", "connection_id": connection_id}

        job.status = "completed"
        job.completed_at = datetime.now(timezone.utc)
        job.result_json = {
            "columns_added": result.columns_added,
            "columns_removed": result.columns_removed,
            "columns_type_changed": result.columns_type_changed,
            "columns_nullable_changed": result.columns_nullable_changed,
            "drift_detected": (
                result.columns_added
                + result.columns_removed
                + result.columns_type_changed
                + result.columns_nullable_changed
            )
            > 0,
        }
        db.commit()

        return {
            "status": "completed",
            "connection_id": connection_id,
            "drift_detected": job.result_json["drift_detected"],
            "columns_added": result.columns_added,
            "columns_removed": result.columns_removed,
            "columns_type_changed": result.columns_type_changed,
            "columns_nullable_changed": result.columns_nullable_changed,
        }
    finally:
        db.close()


@celery_app.task(name="ai20k.crawl_all_active")
def crawl_all_active_task() -> dict:
    """Beat-scheduled fan-out: dispatch crawl_connection_task for every active
    connection. Returns a summary so beat logs are useful.

    Inactive connections (`active=False`) are skipped — operators disable
    those when a source is being decommissioned.
    """
    from app.models.dataset_source import DatasetSourceConnection

    db = SessionLocal()
    try:
        ids = [
            row.id
            for row in db.query(DatasetSourceConnection)
            .filter(DatasetSourceConnection.active.is_(True))
            .all()
        ]
        for cid in ids:
            crawl_connection_task.delay(connection_id=cid)
        return {"dispatched": len(ids), "connection_ids": ids}
    finally:
        db.close()


@celery_app.task(name="ai20k.health_check_all")
def health_check_all_task() -> dict:
    """Beat-scheduled fan-out: probe every active connection. Cheap because
    the underlying connector.count() is one SQL.
    """
    from app.models.dataset_source import DatasetSourceConnection
    from app.services import connection_service

    db = SessionLocal()
    try:
        ids = [
            row.id
            for row in db.query(DatasetSourceConnection)
            .filter(DatasetSourceConnection.active.is_(True))
            .all()
        ]
        results: dict[str, int] = {"ok": 0, "failed": 0, "unauthorized": 0, "timeout": 0}
        for cid in ids:
            r = connection_service.health_check(db, connection_id=cid)
            if r is not None:
                results[r.status] = results.get(r.status, 0) + 1
        return {"checked": len(ids), "by_status": results}
    finally:
        db.close()
