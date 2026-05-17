"""Schemas for GET /datasets/{id}/preview — sampled rows with masking.

The response carries enough metadata for the FE to render an honest UI:
  - which columns were masked and why (so users don't think the data is broken)
  - whether the rows are a sample or the full table
  - the sampling strategy used (random / stratified / full)
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class PreviewColumnMeta(BaseModel):
    column_name: str
    data_type: str
    pii_type: str        # one of masking_service.PIIType values
    masked: bool         # True ⇒ values in this column are transformed


class DatasetPreviewResponse(BaseModel):
    dataset_id: int
    columns: list[PreviewColumnMeta]
    rows: list[dict[str, Any]]
    total_rows: int
    sample_size: int
    sampling_strategy: str          # "full" | "random" | "stratified"
    masked_for_role: bool           # False when caller is in UNMASKED_ROLES
    masking_disclosure: str | None = None  # short note to render under the table
