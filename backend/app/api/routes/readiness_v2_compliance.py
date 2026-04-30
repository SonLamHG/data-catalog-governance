"""Compliance reporting endpoints for v2 readiness assessments."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.readiness_v2 import ReadinessAssessmentV2
from app.models.user import User
from app.services.readiness import compliance_mapper

router = APIRouter(prefix="/readiness", tags=["readiness-v2-compliance"])


@router.get("/frameworks")
def list_frameworks(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """List supported compliance frameworks (PDPD, GDPR, ISO 5259, etc.)."""
    return compliance_mapper.list_supported_frameworks()


@router.get("/datasets/{dataset_id}/compliance")
def dataset_compliance(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    framework: Annotated[str, Query(min_length=2)],
    profile: str | None = Query(None),
):
    """Compliance report for the latest assessment on this dataset×profile."""
    q = db.query(ReadinessAssessmentV2).filter_by(dataset_id=dataset_id)
    if profile:
        from app.models.readiness_v2 import ReadinessProfile

        prof = db.query(ReadinessProfile).filter_by(code=profile).one_or_none()
        if not prof:
            raise HTTPException(status_code=404, detail=f"Profile not found: {profile}")
        q = q.filter_by(profile_id=prof.id)
    assessment = q.order_by(ReadinessAssessmentV2.computed_at.desc()).first()

    if not assessment:
        raise HTTPException(
            status_code=404, detail="No assessment found for this dataset/profile"
        )

    report = compliance_mapper.generate_for_assessment(db, assessment.id, framework)
    return report.as_dict()


@router.get("/assessments/{assessment_id}/compliance")
def assessment_compliance(
    assessment_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    framework: Annotated[str, Query(min_length=2)],
):
    """Compliance report for a specific assessment ID + framework."""
    try:
        report = compliance_mapper.generate_for_assessment(db, assessment_id, framework)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return report.as_dict()
