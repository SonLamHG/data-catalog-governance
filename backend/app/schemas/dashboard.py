from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import OwnerTeam


class DashboardMetrics(BaseModel):
    total_datasets: int
    datasets_by_source: dict[str, int]
    datasets_by_sensitivity: dict[str, int]
    datasets_by_readiness_level: dict[str, int]
    avg_readiness_score: float | None = None
    datasets_missing_description: int
    datasets_missing_owner: int
    datasets_pending_review: int
    pending_readiness_review: int = 0
    pending_sensitivity_review: int = 0
    recent_violations_count: int


class FilterOptions(BaseModel):
    source_systems: list[str]
    owners: list[OwnerTeam]
    sensitivity_levels: list[str]
    readiness_levels: list[str]
    tags: list[str]


class PolicyViolation(BaseModel):
    id: int
    dataset_id: int
    dataset_name: str
    violation_type: str
    severity: str
    message: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
