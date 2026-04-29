from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.models.readiness_v2 import ReadinessAssessmentV2, ReadinessProfile
from app.models.user import User
from app.repositories import readiness_repo
from app.schemas.readiness import ReadinessDimensionScore, ReadinessResult, ReadinessReviewRequest
from app.schemas.readiness_v2 import (
    AssessmentV2Response,
    MeasureResultResponse,
    PillarScore,
)
from app.services import audit_service, readiness_service

router = APIRouter(tags=["readiness"])


@router.get("/datasets/{dataset_id}/readiness")
def get_readiness(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    version: Literal["v1", "v2"] = Query(
        "v1",
        description="Schema version: v1 (legacy) or v2 (ISO 5259-aligned). Default v1 for backward compatibility.",
    ),
    profile: str | None = Query(
        None,
        description="Profile code (v2 only). If omitted, uses default profile.",
    ),
):
    """Get latest readiness assessment for a dataset.

    - `version=v1` (default): returns legacy ReadinessResult shape.
    - `version=v2`: returns AssessmentV2Response with tier+score+pillar breakdown
      per the selected `profile`.

    Auth required (Phase 0 hardening — was unauthenticated in v1).
    """
    if version == "v2":
        return _get_readiness_v2(db, dataset_id, profile)
    return _get_readiness_v1(db, dataset_id)


def _get_readiness_v1(db: Session, dataset_id: int) -> ReadinessResult:
    assessment = readiness_repo.get_latest(db, dataset_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="No readiness assessment found for this dataset")
    return ReadinessResult(
        id=assessment.id,
        overall_score=assessment.overall_score,
        current_level=assessment.current_level,
        confidence=assessment.confidence,
        dimension_scores=[
            ReadinessDimensionScore.model_validate(d) for d in assessment.dimension_scores
        ],
        blocking_gaps_json=assessment.blocking_gaps_json,
        recommended_actions_json=assessment.recommended_actions_json,
        model_version=assessment.model_version,
        prompt_version=assessment.prompt_version,
        review_status=assessment.review_status,
        reviewed_by=assessment.reviewed_by,
        assessed_at=assessment.assessed_at,
    )


def _get_readiness_v2(
    db: Session, dataset_id: int, profile_code: str | None
) -> AssessmentV2Response:
    """v2 latest assessment for (dataset, profile).

    Phase 0: only catalog query. The actual assess endpoint lands in Phase 1.
    Returns 404 if no v2 assessment yet (expected until Phase 1).
    """
    if profile_code is None:
        prof = db.query(ReadinessProfile).filter_by(is_default=True).first()
    else:
        prof = db.query(ReadinessProfile).filter_by(code=profile_code).first()
    if not prof:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_code or '<default>'}")

    assessment = (
        db.query(ReadinessAssessmentV2)
        .filter_by(dataset_id=dataset_id, profile_id=prof.id)
        .order_by(ReadinessAssessmentV2.computed_at.desc())
        .first()
    )
    if not assessment:
        raise HTTPException(
            status_code=404,
            detail=f"No v2 readiness assessment for dataset {dataset_id} (profile={prof.code})",
        )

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
        profile_code=prof.code,
        tier=assessment.tier,
        score=assessment.score,
        veto_failed=assessment.veto_failed,
        pillar_scores=pillar_scores,
        state=assessment.state,
        certified_by=assessment.certified_by,
        certified_at=assessment.certified_at,
        expires_at=assessment.expires_at,
        computed_at=assessment.computed_at,
        computed_by=assessment.computed_by,
        measure_results=measure_results,
    )


@router.post("/datasets/{dataset_id}/readiness/review", response_model=ReadinessResult)
def review_readiness(
    dataset_id: int,
    body: ReadinessReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    assessment = readiness_repo.get_latest(db, dataset_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="No readiness assessment found")

    assessment.review_status = body.review_status.value
    assessment.reviewed_by = current_user.id

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="review_readiness",
        entity_type="readiness_assessment",
        entity_id=assessment.id,
        payload={"review_status": body.review_status.value},
    )

    db.commit()
    db.refresh(assessment)

    return ReadinessResult(
        id=assessment.id,
        overall_score=assessment.overall_score,
        current_level=assessment.current_level,
        confidence=assessment.confidence,
        dimension_scores=[
            ReadinessDimensionScore.model_validate(d) for d in assessment.dimension_scores
        ],
        blocking_gaps_json=assessment.blocking_gaps_json,
        recommended_actions_json=assessment.recommended_actions_json,
        model_version=assessment.model_version,
        prompt_version=assessment.prompt_version,
        review_status=assessment.review_status,
        reviewed_by=assessment.reviewed_by,
        assessed_at=assessment.assessed_at,
    )
