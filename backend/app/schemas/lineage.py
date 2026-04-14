from datetime import datetime

from pydantic import BaseModel


class LineageEdge(BaseModel):
    id: int
    source_dataset_id: int | None = None
    source_dataset_name: str | None = None
    source_system: str
    source_reference: str | None = None
    target_dataset_id: int
    target_dataset_name: str | None = None
    edge_type: str
    confidence: float | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
