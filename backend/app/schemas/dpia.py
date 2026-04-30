"""Pydantic schemas for DPIA workflow."""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class LegalBasis(str, Enum):
    consent = "consent"
    contract = "contract"
    legal_obligation = "legal_obligation"
    vital_interest = "vital_interest"
    public_task = "public_task"
    legitimate_interest = "legitimate_interest"


class DPIAStatus(str, Enum):
    draft = "draft"
    submitted = "submitted"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"


class DPIACreate(BaseModel):
    purpose: str = Field(min_length=10)
    legal_basis: LegalBasis
    data_subjects: list[str] | None = None
    data_categories: list[str] | None = None
    risks: str | None = None
    mitigations: str | None = None
    retention_days: int | None = Field(None, ge=1, le=3650)
    submit: bool = False  # if true, jump straight to submitted state


class DPIAReview(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str | None = None
    expiry_days: int = Field(default=365, ge=30, le=1825)


class DPIAResponse(BaseModel):
    id: int
    dataset_id: int
    purpose: str
    legal_basis: LegalBasis
    data_subjects: list[str] | None
    data_categories: list[str] | None
    risks: str | None
    mitigations: str | None
    retention_days: int | None
    status: DPIAStatus
    submitted_by: int | None
    submitted_at: datetime | None
    approved_by: int | None
    approved_at: datetime | None
    rejection_reason: str | None
    expires_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
