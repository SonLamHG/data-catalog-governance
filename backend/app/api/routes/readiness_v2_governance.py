"""Phase 2 governance endpoints — transitions, certify, certificate PDF, SLA.

Mounted alongside readiness_v2 router under /api/v1/readiness.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db, require_role
from app.models.dataset import Dataset
from app.models.readiness_v2 import (
    ReadinessAssessmentV2,
    ReadinessMeasureResult,
)
from app.models.user import User
from app.schemas.readiness_v2 import (
    AssessmentV2Response,
    CertEligibilityResponse,
    CertifyRequest,
    SlaRunResponse,
    TransitionRequest,
)
from app.services.readiness import cert_authority, cert_pdf, sla_monitor
from app.services.readiness.lifecycle import (
    StateTransitionError,
    allowed_transitions_for,
    transition,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/readiness", tags=["readiness-v2-governance"])


# --- Eligibility check (read-only) ---------------------------------------


@router.get(
    "/datasets/{dataset_id}/cert-eligibility",
    response_model=CertEligibilityResponse,
)
def cert_eligibility(
    dataset_id: int,
    target_tier: Annotated[int, Query(ge=1, le=5)],
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Check whether the current user may certify dataset to target_tier."""
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_id} not found")

    elig = cert_authority.evaluate(current_user, dataset, target_tier)
    return CertEligibilityResponse(
        allowed=elig.allowed,
        reason=elig.reason,
        required_roles=list(elig.required_roles),
    )


# --- State transition -----------------------------------------------------


@router.post(
    "/assessments/{assessment_id}/transition",
    response_model=AssessmentV2Response,
)
def transition_state(
    assessment_id: int,
    body: TransitionRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward", "dqo"))],
):
    """Apply a lifecycle transition (review/reject/in_use). Certification has its own endpoint."""
    assessment = _load_assessment(db, assessment_id)

    if body.to_state.value == "certified":
        raise HTTPException(
            status_code=400,
            detail="Use POST /readiness/assessments/{id}/certify for certification",
        )

    try:
        transition(db, assessment, body.to_state.value, actor=current_user, reason=body.reason)
    except StateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.commit()
    db.refresh(assessment)
    return _to_response(db, assessment)


# --- Certify --------------------------------------------------------------


@router.post(
    "/assessments/{assessment_id}/certify",
    response_model=AssessmentV2Response,
)
def certify(
    assessment_id: int,
    body: CertifyRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward", "dqo"))],
):
    """Certify an assessment to a target tier.

    Rules enforced:
    1. Cert authority matrix (Q5).
    2. Assessment must be in `reviewed` state.
    3. Target tier must equal assessment.tier (cannot certify higher than computed).
    4. Steward must tick the confirm_checklist box.
    """
    assessment = _load_assessment(db, assessment_id)
    dataset = db.get(Dataset, assessment.dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    if not body.confirm_checklist:
        raise HTTPException(
            status_code=400, detail="confirm_checklist must be true (steward must acknowledge)"
        )

    if assessment.state != "reviewed":
        raise HTTPException(
            status_code=400,
            detail=f"Assessment must be in 'reviewed' state to certify (current: {assessment.state}). "
            f"Allowed next states: {allowed_transitions_for(assessment.state)}",
        )

    if body.target_tier > assessment.tier:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot certify higher than computed tier "
            f"(computed={assessment.tier}, requested={body.target_tier})",
        )

    elig = cert_authority.evaluate(current_user, dataset, body.target_tier)
    if not elig.allowed:
        raise HTTPException(status_code=403, detail=elig.reason)

    # All checks pass — apply state + signature + expiry.
    expiry_days = cert_authority.expiry_days_for(dataset.sensitivity_level)
    now = datetime.now(timezone.utc)

    try:
        transition(db, assessment, "certified", actor=current_user, reason=body.notes)
    except StateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    assessment.certified_by = current_user.id
    assessment.certified_at = now
    assessment.expires_at = now + timedelta(days=expiry_days)

    db.commit()
    db.refresh(assessment)
    return _to_response(db, assessment)


# --- Certificate PDF ------------------------------------------------------


@router.get("/assessments/{assessment_id}/certificate.pdf")
def download_certificate(
    assessment_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Download a PDF certificate for a certified assessment."""
    assessment = _load_assessment(db, assessment_id)
    if assessment.state not in ("certified", "in_use", "expired"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot generate certificate for non-certified assessment (state={assessment.state})",
        )
    if assessment.certified_by is None:
        raise HTTPException(
            status_code=400, detail="Assessment is not certified by anyone"
        )

    dataset = db.get(Dataset, assessment.dataset_id)
    certifier = db.get(User, assessment.certified_by)
    if not dataset or not certifier:
        raise HTTPException(status_code=500, detail="Dataset or certifier missing")

    pdf_bytes = cert_pdf.generate_certificate(
        dataset=dataset,
        assessment=assessment,
        certifier=certifier,
        profile_name=assessment.profile.name if assessment.profile else "—",
    )
    filename = f"readiness_cert_{dataset.slug}_{assessment_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- SLA monitor (admin manual trigger) -----------------------------------


@router.post("/sla/run", response_model=SlaRunResponse)
def run_sla(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "dqo"))],
):
    """Manually trigger SLA scan. Phase 4 will run this on cron."""
    result = sla_monitor.run(db)
    db.commit()
    return SlaRunResponse(
        expired_count=result.expired_count,
        violations_created=result.violations_created,
        skipped_already_expired=result.skipped_already_expired,
        expired_assessment_ids=result.expired_assessment_ids,
    )


# --- Helpers --------------------------------------------------------------


def _load_assessment(db: Session, assessment_id: int) -> ReadinessAssessmentV2:
    a = (
        db.query(ReadinessAssessmentV2)
        .options(
            joinedload(ReadinessAssessmentV2.profile),
            joinedload(ReadinessAssessmentV2.measure_results)
            .joinedload(ReadinessMeasureResult.measure),
        )
        .filter_by(id=assessment_id)
        .one_or_none()
    )
    if a is None:
        raise HTTPException(status_code=404, detail=f"Assessment {assessment_id} not found")
    return a


def _to_response(db: Session, assessment: ReadinessAssessmentV2) -> AssessmentV2Response:
    # Re-use the helper from readiness_v2 module.
    from app.api.routes.readiness_v2 import _to_response as _v2_resp

    return _v2_resp(db, assessment)
