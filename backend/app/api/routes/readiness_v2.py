"""Read/write endpoints for AI-Readiness v2.

Mounted under /api/v1 alongside the legacy readiness router. The legacy GET
endpoint at /datasets/{id}/readiness already accepts ?version=v2 (defined in
routes/readiness.py); this router adds the new write/list endpoints.
"""
from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db, require_role
from app.models.readiness_v2 import (
    ReadinessAssessmentV2,
    ReadinessMeasure,
    ReadinessMeasureResult,
    ReadinessProfile,
)
from app.models.user import User
from app.schemas.readiness_v2 import (
    AssessmentRequest,
    AssessmentV2Response,
    MeasureResponse,
    MeasureResultResponse,
    PillarScore,
    ProfileResponse,
)
from app.schemas.scan_job import ScanJobAccepted
from app.services.readiness.assess_service import assess as run_assess
from app.workers.tasks import enqueue_assess

log = logging.getLogger(__name__)

router = APIRouter(prefix="/readiness", tags=["readiness-v2"])


# --- Profile / measure catalog (read) -------------------------------------


@router.get("/profiles", response_model=list[ProfileResponse])
def list_profiles(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """List all active profiles."""
    return (
        db.query(ReadinessProfile)
        .filter_by(active=True)
        .order_by(ReadinessProfile.code)
        .all()
    )


@router.get("/measures", response_model=list[MeasureResponse])
def list_measures(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    pillar: str | None = Query(None, pattern="^[A-E]$"),
):
    """List measure registry. Optional `pillar` filter (A-E)."""
    q = db.query(ReadinessMeasure).filter_by(active=True)
    if pillar:
        q = q.filter_by(pillar=pillar)
    return q.order_by(ReadinessMeasure.pillar, ReadinessMeasure.code).all()


# --- Assess (write) -------------------------------------------------------


@router.post("/datasets/{dataset_id}/assess", response_model=AssessmentV2Response)
def assess_dataset(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward"))],
    body: AssessmentRequest = Body(default_factory=AssessmentRequest),
):
    """Run a v2 readiness assessment on the given dataset (synchronous).

    Returns the full assessment with all measure results. For large datasets
    where the 30s API budget is tight, prefer the async variant below.
    """
    try:
        assessment = run_assess(
            db, dataset_id, profile_code=body.profile_code, computed_by=f"user:{current_user.id}"
        )
        db.commit()
        db.refresh(assessment)
    except ValueError as exc:
        msg = str(exc)
        code = 404 if "not found" in msg.lower() else 400
        raise HTTPException(status_code=code, detail=msg)
    except Exception as exc:  # noqa: BLE001
        log.exception("Assessment failed for dataset %d", dataset_id)
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Assessment failed: {exc}")

    return _to_response(db, assessment)


@router.post(
    "/datasets/{dataset_id}/assess/async",
    response_model=ScanJobAccepted,
    status_code=202,
)
def assess_dataset_async(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward"))],
    body: AssessmentRequest = Body(default_factory=AssessmentRequest),
):
    """Enqueue a readiness assessment, return 202 + job_id for polling.

    In dev/test (`CELERY_TASK_ALWAYS_EAGER=True`), the task runs inline before
    this returns — the returned `status` may already be `completed`. Either
    way, the FE polls `status_url` to fetch the final result.
    """
    job = enqueue_assess(
        db,
        dataset_id=dataset_id,
        profile_code=body.profile_code,
        computed_by=f"user:{current_user.id}",
    )
    return ScanJobAccepted(
        job_id=job.id,
        dataset_id=dataset_id,
        status=job.status,
        status_url=f"/api/v1/scan-jobs/{job.id}",
    )


# --- History --------------------------------------------------------------


@router.get(
    "/datasets/{dataset_id}/history",
    response_model=list[AssessmentV2Response],
)
def assessment_history(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    profile: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
):
    """List recent assessments for a dataset (newest first)."""
    q = (
        db.query(ReadinessAssessmentV2)
        .options(
            joinedload(ReadinessAssessmentV2.measure_results)
            .joinedload(ReadinessMeasureResult.measure),
            joinedload(ReadinessAssessmentV2.profile),
        )
        .filter_by(dataset_id=dataset_id)
    )
    if profile:
        prof = db.query(ReadinessProfile).filter_by(code=profile).one_or_none()
        if not prof:
            raise HTTPException(status_code=404, detail=f"Profile not found: {profile}")
        q = q.filter_by(profile_id=prof.id)

    items = q.order_by(ReadinessAssessmentV2.computed_at.desc()).limit(limit).all()
    return [_to_response(db, a) for a in items]


@router.get(
    "/datasets/{dataset_id}/measures/{measure_code}/history",
    response_model=list[MeasureResultResponse],
)
def measure_history(
    dataset_id: int,
    measure_code: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    profile: str | None = Query(None),
    limit: int = Query(30, ge=1, le=200),
):
    """Timeline of one measure for one dataset (for sparkline UI)."""
    measure = db.query(ReadinessMeasure).filter_by(code=measure_code).one_or_none()
    if measure is None:
        raise HTTPException(status_code=404, detail=f"Measure not found: {measure_code}")

    q = (
        db.query(ReadinessMeasureResult)
        .join(ReadinessAssessmentV2, ReadinessMeasureResult.assessment_id == ReadinessAssessmentV2.id)
        .filter(
            ReadinessAssessmentV2.dataset_id == dataset_id,
            ReadinessMeasureResult.measure_id == measure.id,
        )
    )
    if profile:
        prof = db.query(ReadinessProfile).filter_by(code=profile).one_or_none()
        if not prof:
            raise HTTPException(status_code=404, detail=f"Profile not found: {profile}")
        q = q.filter(ReadinessAssessmentV2.profile_id == prof.id)

    rows = (
        q.order_by(ReadinessAssessmentV2.computed_at.desc())
        .limit(limit)
        .all()
    )
    return [
        MeasureResultResponse(
            id=r.id,
            measure_id=r.measure_id,
            measure_code=measure.code,
            measure_pillar=measure.pillar,
            tier=r.tier,
            score=r.score,
            raw_value=r.raw_value,
            evidence=r.evidence,
            method_used=r.method_used,
            computed_at=r.computed_at,
        )
        for r in rows
    ]


# --- Helpers --------------------------------------------------------------


def _resolve_user_name(db: Session, user_id: int | None) -> str | None:
    if not user_id:
        return None
    u = db.get(User, user_id)
    if u is None:
        return None
    return u.full_name or u.email


def _resolve_computed_by_name(db: Session, computed_by: str | None) -> str | None:
    """Translate `computed_by` tag (e.g. 'user:42', 'system', 'seed:foo') to a
    human label. Returns None when no friendlier rendering exists.

    Non-human triggers (cron SLA, bulk seed scripts, batch jobs, tests) are
    all surfaced as "Hệ thống" — the audit log keeps the precise tag for
    forensics, but the UI doesn't need to distinguish.
    """
    if not computed_by:
        return None
    if computed_by == "system":
        return "Hệ thống"
    if computed_by.startswith("user:"):
        try:
            uid = int(computed_by.split(":", 1)[1])
        except ValueError:
            return None
        return _resolve_user_name(db, uid)
    if (
        computed_by.startswith("seed_demo_diversity")
        or computed_by.startswith("seed:")
        or computed_by.startswith("seed_")
        or computed_by.startswith("test:")
        or computed_by.startswith("batch:")
    ):
        return "Hệ thống"
    return None


def _to_response(db: Session, assessment: ReadinessAssessmentV2) -> AssessmentV2Response:
    # Make sure relationships are loaded.
    if assessment.profile is None:
        db.refresh(assessment, attribute_names=["profile"])
    profile_code = assessment.profile.code

    pillar_scores = {
        k: PillarScore(**v) if isinstance(v, dict) else v
        for k, v in (assessment.pillar_scores or {}).items()
    }
    measure_results = [
        MeasureResultResponse(
            id=r.id,
            measure_id=r.measure_id,
            measure_code=r.measure.code,
            measure_pillar=r.measure.pillar,
            tier=r.tier,
            score=r.score,
            raw_value=r.raw_value,
            evidence=r.evidence,
            method_used=r.method_used,
            computed_at=r.computed_at,
        )
        for r in assessment.measure_results
    ]
    return AssessmentV2Response(
        id=assessment.id,
        dataset_id=assessment.dataset_id,
        profile_id=assessment.profile_id,
        profile_code=profile_code,
        tier=assessment.tier,
        score=assessment.score,
        veto_failed=assessment.veto_failed,
        pillar_scores=pillar_scores,
        state=assessment.state,
        certified_by=assessment.certified_by,
        certified_by_name=_resolve_user_name(db, assessment.certified_by),
        certified_at=assessment.certified_at,
        expires_at=assessment.expires_at,
        computed_at=assessment.computed_at,
        computed_by=assessment.computed_by,
        computed_by_name=_resolve_computed_by_name(db, assessment.computed_by),
        measure_results=measure_results,
    )
