from datetime import datetime

from pydantic import BaseModel, computed_field, field_validator

from app.schemas.enums import PersonalDataCategory, ReviewStatus, SensitivityLabel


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

    # ISO/IEC 27701:2019 — personal data categorisation
    personal_data_category: PersonalDataCategory | None = None
    # ISO reference controls applied to this classification
    iso_controls: list[str] | None = None
    # Applicable regulatory frameworks (GDPR, PDPA, PCI-DSS, HIPAA, …)
    applicable_regulations: list[str] | None = None
    # ISO/IEC 27002:2022 A.5.13 — handling instructions
    handling_instructions: str | None = None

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


class BatchClassifyRequest(BaseModel):
    dataset_ids: list[int]


class BatchClassifyItem(BaseModel):
    dataset_id: int
    success: bool
    result: SensitivityResult | None = None
    error: str | None = None
