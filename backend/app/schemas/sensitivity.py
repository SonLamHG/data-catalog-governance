from datetime import datetime

from pydantic import BaseModel, computed_field, field_validator

from app.schemas.enums import ReviewStatus, SensitivityLabel


class SensitivityResult(BaseModel):
    id: int
    label: SensitivityLabel
    confidence: float
    explanation: str
    evidence_json: list[str] | None = None
    model_version: str
    prompt_version: str
    review_status: ReviewStatus
    reviewed_by: int | None = None
    classified_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def evidence(self) -> list[str]:
        return self.evidence_json or []

    model_config = {"from_attributes": True}


class SensitivityReviewRequest(BaseModel):
    classification_id: int
    review_status: ReviewStatus
    override_label: SensitivityLabel | None = None
    comment: str | None = None
