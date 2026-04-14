from datetime import datetime

from pydantic import BaseModel, computed_field

from app.schemas.enums import ReadinessLevel, ReviewStatus


class ReadinessDimensionScore(BaseModel):
    dimension_name: str
    score: float
    explanation: str | None = None

    model_config = {"from_attributes": True}


class ReadinessResult(BaseModel):
    id: int
    overall_score: float
    current_level: ReadinessLevel
    confidence: float
    dimension_scores: list[ReadinessDimensionScore]
    blocking_gaps_json: list[str] | None = None
    recommended_actions_json: list[str] | None = None
    model_version: str
    prompt_version: str
    review_status: ReviewStatus
    reviewed_by: int | None = None
    assessed_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def blocking_gaps(self) -> list[str]:
        return self.blocking_gaps_json or []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def recommended_actions(self) -> list[str]:
        return self.recommended_actions_json or []

    model_config = {"from_attributes": True}


class ReadinessReviewRequest(BaseModel):
    assessment_id: int
    review_status: ReviewStatus
    comment: str | None = None
