from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.enums import ColumnTransformationType, LineageEdgeType


class LineageEdge(BaseModel):
    """Response schema for a lineage edge (OpenLineage-aligned).

    `run_id`, `job_namespace`, `job_name`, `transformation_sql`, `facets` map to
    OpenLineage RunEvent fields. `created_by_*` is the PROV Agent.
    """

    id: int
    source_dataset_id: int | None = None
    source_dataset_name: str | None = None
    source_system: str
    source_reference: str | None = None
    target_dataset_id: int
    target_dataset_name: str | None = None
    edge_type: LineageEdgeType
    confidence: float | None = None

    run_id: UUID | None = None
    job_namespace: str | None = None
    job_name: str | None = None

    created_by_id: int | None = None
    created_by_name: str | None = None

    transformation_sql: str | None = None
    facets: dict = Field(default_factory=dict)

    created_at: datetime

    model_config = {"from_attributes": True}


class LineageEdgeCreate(BaseModel):
    """Input schema for POST /lineage — manual edge registration."""

    source_dataset_id: int | None = None
    source_system: str = Field(..., min_length=1, max_length=100)
    source_reference: str | None = Field(None, max_length=255)
    target_dataset_id: int
    edge_type: LineageEdgeType = LineageEdgeType.derived
    confidence: float | None = Field(None, ge=0.0, le=1.0)
    transformation_sql: str | None = None
    job_namespace: str | None = Field(None, max_length=100)
    job_name: str | None = Field(None, max_length=150)
    facets: dict | None = None

    @model_validator(mode="after")
    def _check_source_present(self) -> "LineageEdgeCreate":
        if self.source_dataset_id is None and not self.source_reference:
            # External sources may not have a dataset_id but should at least have a reference
            # Allow source_system alone (e.g. "manual"), but warn via empty reference handling
            pass
        if self.source_dataset_id == self.target_dataset_id:
            raise ValueError("source_dataset_id and target_dataset_id must differ")
        return self


class LineageEdgeUpdate(BaseModel):
    """Input schema for PATCH /lineage/{id} — only mutable fields."""

    edge_type: LineageEdgeType | None = None
    confidence: float | None = Field(None, ge=0.0, le=1.0)
    transformation_sql: str | None = None
    facets: dict | None = None


class ColumnLineageEdgeRead(BaseModel):
    """Response schema for a column-level lineage edge."""

    id: int
    lineage_edge_id: int
    source_column_id: int | None = None
    source_column_name: str | None = None
    source_field_name: str | None = None
    target_column_id: int
    target_column_name: str | None = None
    transformation_type: ColumnTransformationType
    transformation_description: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ColumnLineageMapping(BaseModel):
    """Single column mapping (input element of the bulk POST body)."""

    target_column_id: int
    source_column_id: int | None = None
    source_field_name: str | None = Field(None, max_length=150)
    transformation_type: ColumnTransformationType = ColumnTransformationType.identity
    transformation_description: str | None = None

    @model_validator(mode="after")
    def _check_source(self) -> "ColumnLineageMapping":
        if self.source_column_id is None and not self.source_field_name:
            raise ValueError(
                "Provide either source_column_id (internal) or source_field_name (external)"
            )
        return self


class ColumnLineageBulkCreate(BaseModel):
    """Input for POST /lineage/{edge_id}/columns."""

    mappings: list[ColumnLineageMapping] = Field(..., min_length=1)
    replace_existing: bool = False  # if True, delete current mappings first


class LineageGraphNode(BaseModel):
    """Node in a multi-hop lineage subgraph response."""

    key: str  # "ds:<id>" or "sys:<system>"
    dataset_id: int | None = None
    name: str
    source_system: str | None = None
    is_root: bool = False
    depth: int  # min hops from root


class LineageGraphResponse(BaseModel):
    """Multi-hop traversal response — flat list of nodes + edges."""

    root_dataset_id: int
    direction: str  # "upstream" or "downstream"
    max_depth: int
    nodes: list[LineageGraphNode]
    edges: list[LineageEdge]
