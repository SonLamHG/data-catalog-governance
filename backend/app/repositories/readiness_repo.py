from sqlalchemy.orm import Session, joinedload

from app.models.readiness import ReadinessAssessment, ReadinessDimensionScore


def create_assessment(
    db: Session,
    *,
    dataset_id: int,
    overall_score: float,
    current_level: str,
    confidence: float,
    blocking_gaps: list[str],
    recommended_actions: list[str],
    dimension_scores: list[dict],
    model_version: str = "rules-v1",
    prompt_version: str = "rules-v1",
) -> ReadinessAssessment:
    assessment = ReadinessAssessment(
        dataset_id=dataset_id,
        overall_score=overall_score,
        current_level=current_level,
        confidence=confidence,
        blocking_gaps_json=blocking_gaps,
        recommended_actions_json=recommended_actions,
        model_version=model_version,
        prompt_version=prompt_version,
    )
    db.add(assessment)
    db.flush()

    for dim in dimension_scores:
        db.add(
            ReadinessDimensionScore(
                readiness_assessment_id=assessment.id,
                dimension_name=dim["dimension_name"],
                score=dim["score"],
                explanation=dim.get("explanation"),
            )
        )
    db.flush()
    return assessment


def get_latest(db: Session, dataset_id: int) -> ReadinessAssessment | None:
    return (
        db.query(ReadinessAssessment)
        .options(joinedload(ReadinessAssessment.dimension_scores))
        .filter(ReadinessAssessment.dataset_id == dataset_id)
        .order_by(ReadinessAssessment.assessed_at.desc())
        .first()
    )
