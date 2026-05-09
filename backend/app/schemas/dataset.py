from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import OwnerTeam
from app.schemas.enums import DatasetStatus, ReadinessLevel, SensitivityLabel
from app.schemas.lineage import LineageEdge
from app.schemas.readiness import ReadinessResult
from app.schemas.sensitivity import SensitivityResult


class ColumnSchema(BaseModel):
    id: int
    column_name: str
    data_type: str
    nullable: bool
    description: str | None = None
    sample_hint: str | None = None

    model_config = {"from_attributes": True}


class DatasetSummary(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    business_description: str | None = None
    source_system: str
    owner: OwnerTeam | None = None
    sensitivity_level: SensitivityLabel | None = None
    readiness_level: ReadinessLevel | None = None
    readiness_score: float | None = None
    tags: list[str]
    status: DatasetStatus
    updated_at: datetime

    model_config = {"from_attributes": True}


class DatasetDetail(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    business_description: str | None = None
    source_system: str
    owner: OwnerTeam | None = None
    tags: list[str]
    status: DatasetStatus
    # Summary-level fields — always present, safe to show without full access
    sensitivity_level: SensitivityLabel | None = None
    readiness_level: ReadinessLevel | None = None
    readiness_score: float | None = None
    # Detailed fields — redacted when access_denied=True
    columns: list[ColumnSchema]
    sensitivity: SensitivityResult | None = None
    readiness: ReadinessResult | None = None
    lineage_incoming: list[LineageEdge]
    lineage_outgoing: list[LineageEdge]
    last_scanned_at: datetime | None = None
    last_reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    access_denied: bool = False

    model_config = {"from_attributes": True}


class DatasetUpdateRequest(BaseModel):
    description: str | None = None
    owner_id: int | None = None
    tags: list[str] | None = None
    status: DatasetStatus | None = None
