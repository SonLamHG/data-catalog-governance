"""Pydantic schemas for AI-Readiness v2.

Naming: V2 suffix to distinguish from legacy app.schemas.readiness.
"""
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, computed_field


# --- Enums ----------------------------------------------------------------


class Pillar(str, Enum):
    A = "A"  # Intrinsic Data Quality
    B = "B"  # Documentation & Findability
    C = "C"  # Governance & Trust
    D = "D"  # AI Risk Readiness
    E = "E"  # ML Operational Fitness


class MeasureMethod(str, Enum):
    computed = "computed"
    asserted = "asserted"
    inferred = "inferred"


class AssessmentState(str, Enum):
    draft = "draft"
    computed = "computed"
    reviewed = "reviewed"
    certified = "certified"
    rejected = "rejected"
    in_use = "in_use"
    expired = "expired"
    re_certify_required = "re_certify_required"


# --- Profile --------------------------------------------------------------


class ProfileResponse(BaseModel):
    id: int
    code: str
    name: str
    description: str | None = None
    pillar_weights: dict[str, float]
    measure_weights: dict[str, float]
    is_default: bool
    active: bool

    model_config = {"from_attributes": True}


# --- Measure registry -----------------------------------------------------


class MeasureResponse(BaseModel):
    id: int
    code: str
    pillar: Pillar
    name_vi: str
    name_en: str | None = None
    description: str | None = None
    method: MeasureMethod
    unit: str | None = None
    tier_thresholds: dict[str, float] | None = None
    is_hard_veto: bool
    compliance_tags: list[str] | None = None
    active: bool

    model_config = {"from_attributes": True}


# --- Measure result -------------------------------------------------------


class MeasureResultResponse(BaseModel):
    id: int
    measure_id: int
    measure_code: str  # denormalized for FE convenience
    measure_pillar: Pillar
    tier: int = Field(ge=0, le=5)
    score: float
    raw_value: dict[str, Any] | None = None
    evidence: dict[str, Any] | None = None
    method_used: MeasureMethod | None = None
    computed_at: datetime

    model_config = {"from_attributes": True}


# --- Pillar score (nested in assessment) ----------------------------------


class PillarScore(BaseModel):
    tier: int = Field(ge=0, le=5)
    score: float
    measure_count: int


# --- Assessment -----------------------------------------------------------


class AssessmentV2Response(BaseModel):
    id: int
    dataset_id: int
    profile_id: int
    profile_code: str  # denormalized
    tier: int = Field(ge=0, le=5)
    score: float
    veto_failed: list[str] | None = None
    pillar_scores: dict[str, PillarScore]
    state: AssessmentState
    certified_by: int | None = None
    certified_at: datetime | None = None
    expires_at: datetime | None = None
    computed_at: datetime
    computed_by: str | None = None

    measure_results: list[MeasureResultResponse] = []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_veto(self) -> bool:
        return bool(self.veto_failed)

    model_config = {"from_attributes": True}


class AssessmentRequest(BaseModel):
    """Body for POST /datasets/{id}/readiness/assess."""
    profile_code: str | None = None  # if None, use default profile
    force_recompute: bool = False


class TransitionRequest(BaseModel):
    """Body for POST /assessments/{id}/transition."""
    to_state: AssessmentState
    reason: str | None = None


class CertifyRequest(BaseModel):
    """Body for POST /assessments/{id}/certify."""
    target_tier: int = Field(ge=1, le=5)
    confirm_checklist: bool = False  # FE forces user to tick a checkbox
    notes: str | None = None


class CertEligibilityResponse(BaseModel):
    allowed: bool
    reason: str
    required_roles: list[str]


class SlaRunResponse(BaseModel):
    expired_count: int
    violations_created: int
    skipped_already_expired: int
    expired_assessment_ids: list[int]


# --- Evidence -------------------------------------------------------------


class EvidenceResponse(BaseModel):
    id: int
    evidence_type: str
    url: str | None = None
    uploaded_by: int | None = None
    uploaded_at: datetime
    metadata_json: dict[str, Any] | None = None

    model_config = {"from_attributes": True}
