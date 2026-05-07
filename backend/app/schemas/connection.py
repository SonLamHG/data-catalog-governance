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
