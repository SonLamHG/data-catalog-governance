"""Phase 3 async profiling tests — Celery eager-mode end-to-end.

In test/dev mode `CELERY_TASK_ALWAYS_EAGER=True`, so `task.delay()` runs the
task body inline. We assert:
  - eager dispatch creates AIJobRun + completes it with assessment_id
  - failure path marks job as failed with error payload
  - /assess/async returns 202 envelope
  - /scan-jobs/{id} returns the polished status shape
  - RBAC on async assess
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import SessionLocal, get_db
from app.main import app
from app.models.dataset import Dataset
from app.models.operations import AIJobRun
from app.models.readiness_v2 import ReadinessAssessmentV2
from app.workers.celery_app import celery_app
from app.workers.tasks import assess_dataset_task, enqueue_assess


# ---------------------------------------------------------------------------
# Sanity: eager mode is active in test config
# ---------------------------------------------------------------------------


def test_celery_app_in_eager_mode():
    """Tests rely on `task.delay()` running synchronously."""
    assert celery_app.conf.task_always_eager is True
    assert celery_app.conf.task_eager_propagates is True


# ---------------------------------------------------------------------------
# Task happy path — uses real DB
# ---------------------------------------------------------------------------


def _seeded_session() -> Session:
    return SessionLocal()


def _cleanup(job_ids: list[int], assessment_ids: list[int]) -> None:
    db = SessionLocal()
    try:
        if assessment_ids:
            db.query(ReadinessAssessmentV2).filter(
                ReadinessAssessmentV2.id.in_(assessment_ids)
            ).delete(synchronize_session=False)
        if job_ids:
            db.query(AIJobRun).filter(AIJobRun.id.in_(job_ids)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def test_enqueue_assess_eager_runs_to_completion():
    db = _seeded_session()
    job_ids: list[int] = []
    assessment_ids: list[int] = []
    try:
        ds = db.query(Dataset).first()
        if ds is None:
            pytest.skip("No dataset in DB")

        job = enqueue_assess(
            db, dataset_id=ds.id, profile_code=None, computed_by="test"
        )
        job_ids.append(job.id)

        # Eager mode → the task already finished by the time enqueue returns
        assert job.status == "completed", f"job stuck at {job.status}"
        assert job.completed_at is not None
        assert job.result_json is not None
        assert "assessment_id" in job.result_json
        assessment_ids.append(job.result_json["assessment_id"])
        assert isinstance(job.result_json["tier"], int)
        assert 0 <= job.result_json["tier"] <= 5
    finally:
        db.close()
        _cleanup(job_ids, assessment_ids)


def test_task_failure_marks_job_failed():
    """Force run_assess to raise; ensure job is marked failed with error."""
    db = _seeded_session()
    job_ids: list[int] = []
    try:
        ds = db.query(Dataset).first()
        if ds is None:
            pytest.skip("No dataset in DB")

        # Pre-create the AIJobRun ourselves so we can call the task directly
        job = AIJobRun(dataset_id=ds.id, job_type="readiness_assess", status="pending")
        db.add(job)
        db.commit()
        db.refresh(job)
        job_ids.append(job.id)

        with patch(
            # Task uses lazy `from ... import assess as run_assess` — patch the
            # source so the import inside the task picks up the mock.
            "app.services.readiness.assess_service.assess",
            side_effect=RuntimeError("boom in test"),
        ):
            with pytest.raises(RuntimeError):
                # Call via .apply() in eager mode — this propagates the exception
                # because task_eager_propagates=True
                assess_dataset_task.apply(
                    kwargs={
                        "job_id": job.id,
                        "dataset_id": ds.id,
                        "profile_code": None,
                        "computed_by": "test",
                    }
                ).get()

        # Re-read job state
        db.expire_all()
        refreshed = db.get(AIJobRun, job.id)
        assert refreshed.status == "failed"
        assert refreshed.completed_at is not None
        assert refreshed.result_json is not None
        assert "error" in refreshed.result_json
        assert refreshed.result_json["error_type"] == "RuntimeError"
    finally:
        db.close()
        _cleanup(job_ids, [])


def test_task_handles_missing_job():
    """If AIJobRun was deleted before pickup, task returns gracefully."""
    result = assess_dataset_task.apply(
        kwargs={
            "job_id": 9_999_999,
            "dataset_id": 1,
            "profile_code": None,
            "computed_by": "test",
        }
    ).get()
    assert result["status"] == "missing_job"


# ---------------------------------------------------------------------------
# Routes — async assess + scan-job status
# ---------------------------------------------------------------------------


def _user(role: str = "data_steward", uid: int = 1):
    user = MagicMock()
    user.id = uid
    user.is_active = True
    user.full_name = "Test User"
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


@pytest.fixture
def real_db():
    """Real session — async tests need actual rows for AIJobRun lifecycle."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client_steward(real_db: Session):
    app.dependency_overrides[get_db] = lambda: real_db
    app.dependency_overrides[get_current_user] = lambda: _user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_viewer(real_db: Session):
    app.dependency_overrides[get_db] = lambda: real_db
    app.dependency_overrides[get_current_user] = lambda: _user("viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def test_assess_async_requires_steward_role(client_viewer):
    resp = client_viewer.post(
        "/api/v1/readiness/datasets/1/assess/async",
        json={"profile_code": None},
    )
    assert resp.status_code == 403


def test_assess_async_returns_202_and_completes(client_steward, real_db):
    ds = real_db.query(Dataset).first()
    if ds is None:
        pytest.skip("No dataset in DB")

    resp = client_steward.post(
        f"/api/v1/readiness/datasets/{ds.id}/assess/async",
        json={"profile_code": None},
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["dataset_id"] == ds.id
    assert body["status"] in ("pending", "completed")
    assert body["status_url"].endswith(f"/scan-jobs/{body['job_id']}")

    # In eager mode, the task already ran. Poll the status endpoint.
    job_id = body["job_id"]
    status_resp = client_steward.get(f"/api/v1/scan-jobs/{job_id}")
    assert status_resp.status_code == 200
    status_body = status_resp.json()
    assert status_body["status"] == "completed"
    assert status_body["assessment_id"] is not None
    assert isinstance(status_body["tier"], int)

    # Cleanup
    real_db.query(ReadinessAssessmentV2).filter_by(
        id=status_body["assessment_id"]
    ).delete()
    real_db.query(AIJobRun).filter_by(id=job_id).delete()
    real_db.commit()


def test_scan_job_status_404(client_steward):
    resp = client_steward.get("/api/v1/scan-jobs/9999999")
    assert resp.status_code == 404
