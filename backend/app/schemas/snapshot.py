"""Snapshot + baseline + drift schemas."""
from datetime import datetime

from pydantic import BaseModel, Field


class SnapshotSummary(BaseModel):
    id: int
    dataset_id: int
    assessment_id: int | None
    total_rows: int
    sample_size: int
    is_baseline: bool
    captured_at: datetime
    baseline_promoted_at: datetime | None
    baseline_promoted_by: int | None
    baseline_promote_reason: str | None
    column_count: int

    model_config = {"from_attributes": True}


class SnapshotDetail(SnapshotSummary):
    column_stats: dict


class PromoteBaselineRequest(BaseModel):
    reason: str = Field(min_length=5)


class DriftPoint(BaseModel):
    snapshot_id: int
    captured_at: datetime
    average_psi: float
    severity: str
    per_column: dict[str, float]


class DriftHistory(BaseModel):
    dataset_id: int
    baseline_snapshot_id: int | None
    points: list[DriftPoint]
