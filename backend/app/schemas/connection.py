"""Pydantic schemas for connection test + register-from-connection flow.

Phase 1: Postgres-only. Wizard sequence on the FE:
  1. POST /connections/test  → preview schema, no persist
  2. POST /datasets/from-connection  → create dataset + columns + source link
"""
from datetime import datetime

from pydantic import BaseModel, Field


class ConnectionTestRequest(BaseModel):
    connector_type: str = Field(..., description="postgres | snowflake | bigquery | s3")
    dsn: str = Field(..., description="Driver connection string. Plaintext until Phase 4 vault.")
    source_table: str = Field(..., description="schema.table or table (defaults to public schema)")


class DiscoveredColumnPreview(BaseModel):
    name: str
    data_type: str
    nullable: bool
    ordinal_position: int
    comment: str | None = None


class ConnectionTestResponse(BaseModel):
    ok: bool
    connector_type: str
    source_table: str
    total_rows: int | None = None
    columns: list[DiscoveredColumnPreview] = []
    error: str | None = None


class ListTablesRequest(BaseModel):
    """Step-1 wizard probe — no source_table required (we're discovering it)."""
    connector_type: str
    dsn: str


class ListTablesResponse(BaseModel):
    """Returned by /connections/list-tables. Errors come back as ok=false
    rather than 500 so the wizard can show field-level validation."""
    ok: bool
    connector_type: str
    tables: list[str] = []
    error: str | None = None


class RegisterFromConnectionRequest(BaseModel):
    # connection
    connector_type: str
    dsn: str
    source_table: str
    # business metadata (Connector can't infer these — admin supplies)
    dataset_name: str = Field(..., description="Catalog name; must be unique")
    description: str | None = None
    business_description: str | None = None
    source_system: str = Field(..., description="OMS | CRM | PIM | ... (logical, not the DSN)")
    owner_team: str | None = None
    tags: list[str] = []
    # optional source-config knobs (admin can fill later via PATCH)
    primary_key_columns: list[str] | None = None
    mandatory_columns: list[str] | None = None
    freshness_column: str | None = None
    freshness_sla_days: int | None = None


class RegisterFromConnectionResponse(BaseModel):
    dataset_id: int
    dataset_name: str
    columns_created: int
    columns_updated: int
    connection_id: int
    created_at: datetime
    # Phase 8 — auto-fire scoring jobs. Null means "not fired" (either
    # disabled, no key, or a fresh result existed within skip-recent window).
    assess_job_id: int | None = None
    classify_job_id: int | None = None


# ---- Phase 2 — lifecycle CRUD --------------------------------------------


class LastCrawlSummary(BaseModel):
    """Summary of the most recent scheduled crawl for this connection.

    Sourced from `ai_job_runs` rows with `job_type='connection_crawl'`. Empty
    (None) when no crawl has run yet.
    """
    completed_at: datetime
    status: str  # completed | failed
    drift_detected: bool
    columns_added: int
    columns_removed: int
    columns_type_changed: int
    columns_nullable_changed: int


class ConnectionRead(BaseModel):
    id: int
    dataset_id: int
    dataset_name: str
    connector_type: str
    # `dsn` masked for transit (Phase 4 vault); we ship a redacted version
    dsn_masked: str
    source_table: str
    primary_key_columns: list[str] | None = None
    mandatory_columns: list[str] | None = None
    freshness_column: str | None = None
    freshness_sla_days: int | None = None
    sample_size_cap: int
    active: bool
    last_health_check_at: datetime | None = None
    last_health_status: str | None = None
    last_health_error: str | None = None
    last_crawl: LastCrawlSummary | None = None
    created_at: datetime


class ConnectionUpdateRequest(BaseModel):
    """Editable fields. DSN/source_table/connector_type intentionally excluded —
    those define identity; recreate via /datasets/from-connection if you must
    change them. Avoids accidentally re-pointing an existing dataset."""
    primary_key_columns: list[str] | None = None
    mandatory_columns: list[str] | None = None
    freshness_column: str | None = None
    freshness_sla_days: int | None = None
    sample_size_cap: int | None = None
    active: bool | None = None


class ConnectionHealthResponse(BaseModel):
    connection_id: int
    status: str  # ok | failed | unauthorized | timeout
    error: str | None = None
    total_rows: int | None = None
    checked_at: datetime


class SchemaDiffEntry(BaseModel):
    column_name: str
    change: str  # added | removed | type_changed | nullable_changed
    before: dict | None = None  # {data_type, nullable} when applicable
    after: dict | None = None


class ResyncSchemaResponse(BaseModel):
    connection_id: int
    dataset_id: int
    columns_added: int
    columns_removed: int  # NOT actually deleted — just reported
    columns_type_changed: int
    columns_nullable_changed: int
    diff: list[SchemaDiffEntry]
    resynced_at: datetime


# ---- Phase 6 — CSV upload ------------------------------------------------


class UploadCsvResponse(BaseModel):
    """Returned after the file lands and the catalog row is created."""
    dataset_id: int
    dataset_name: str
    connection_id: int
    columns_created: int
    file_size_bytes: int
    stored_path: str  # absolute path on the catalog host (admin debug aid)
    created_at: datetime
    # Phase 8 — same auto-scoring fields as RegisterFromConnectionResponse
    assess_job_id: int | None = None
    classify_job_id: int | None = None
