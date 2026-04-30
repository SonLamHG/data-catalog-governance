"""Audit log schemas."""
from datetime import datetime

from pydantic import BaseModel


class AuditLogEntry(BaseModel):
    id: int
    actor_id: int
    actor_email: str | None = None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: int
    payload_json: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogPage(BaseModel):
    items: list[AuditLogEntry]
    total: int
    page: int
    page_size: int
    total_pages: int
