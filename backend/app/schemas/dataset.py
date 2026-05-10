from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import OwnerTeam
from app.schemas.enums import DatasetStatus, ReadinessLevel, SensitivityLabel
from app.schemas.enrichment import DatasetEnrichmentResult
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
    enrichment: DatasetEnrichmentResult | None = None
    lineage_incoming: list[LineageEdge]
    lineage_outgoing: list[LineageEdge]
    last_scanned_at: datetime | None = None
    last_reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    access_denied: bool = False

    model_config = {"from_attributes": True}


class DatasetUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    owner_id: int | None = None
    tags: list[str] | None = None
    status: DatasetStatus | None = None


class DatasetDeleteResponse(BaseModel):
    """Counts of rows removed by the cascade delete + CSV file outcome.

    Used by FE to render a confirmation summary ("Removed 12 columns, 1
    connection, 4 lineage edges, 6 audit job rows ...").
    """
    dataset_id: int
    dataset_name: str
    columns: int
    source_connection_removed: bool
    lineage_edges: int
    column_lineage_edges: int
    readiness_assessments: int
    sensitivity_classifications: int
    policy_violations: int
    ai_job_runs: int
    csv_file_unlinked: bool
