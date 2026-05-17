from datetime import datetime

from pydantic import BaseModel


class AIUsageLogRead(BaseModel):
    id: int
    created_at: datetime
    operation_type: str
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    dataset_id: int | None
    duration_ms: float | None
    success: bool

    model_config = {"from_attributes": True}


class AIUsageSummary(BaseModel):
    total_calls: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_cost_usd: float
    avg_cost_per_call_usd: float
    by_operation: dict[str, dict]
    by_model: dict[str, dict]
