from datetime import datetime

from pydantic import BaseModel


class AccessRequestCreate(BaseModel):
    reason: str
    intended_use: str
    urgency: str = "medium"


class AccessRequestResolve(BaseModel):
    status: str  # "approved" | "rejected"
    note: str | None = None


class AccessRequestResponse(BaseModel):
    id: int
    dataset_id: int
    dataset_name: str | None = None
    requester_id: int
    requester_email: str | None = None
    requester_name: str | None = None
    reason: str
    intended_use: str
    urgency: str
    status: str
    note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    resolved_by: int | None = None

    model_config = {"from_attributes": True}
