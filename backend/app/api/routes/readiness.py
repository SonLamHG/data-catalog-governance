from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.user import User
from app.repositories import readiness_repo
from app.schemas.readiness import ReadinessDimensionScore, ReadinessResult, ReadinessReviewRequest
from app.services import audit_service, readiness_service

router = APIRouter(tags=["readiness"])


@router.get("/datasets/{dataset_id}/readiness", response_model=ReadinessResult)
def get_readiness(dataset_id: int, db: Session = Depends(get_db)):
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
