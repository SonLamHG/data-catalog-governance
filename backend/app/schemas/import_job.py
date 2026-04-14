from datetime import datetime

from pydantic import BaseModel

from app.schemas.enums import ImportJobStatus


class ImportError(BaseModel):
    row: int
    message: str


class ImportJobResult(BaseModel):
    id: int
    filename: str
    status: ImportJobStatus
    total_rows: int
    processed_rows: int
    errors: list[ImportError] | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}
