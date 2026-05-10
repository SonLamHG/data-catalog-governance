from datetime import datetime
from typing import Any

from pydantic import BaseModel


class DatasetEnrichmentResult(BaseModel):
    id: int
    business_description: str | None = None
    tags: list[str] | None = None
    suggested_owner_team: str | None = None
    use_case_summary: str | None = None
    full_metadata: dict[str, Any] | None = None
    model_version: str
    prompt_version: str
    enriched_at: datetime

    model_config = {"from_attributes": True}
