"""Schemas for async background jobs (Phase 3 Connector roadmap).

Reuses the existing `ai_job_runs` table — no new migration needed. The status
endpoint returns a polished view (with `assessment_id` extracted from
`result_json`) so the FE can render progress + completion together.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


JobStatus = Literal["pending", "running", "completed", "failed"]


class ScanJobAccepted(BaseModel):
    """Returned by 202 Accepted from async assess endpoint."""
    job_id: int
    dataset_id: int
    status: JobStatus
    status_url: str  # ready-to-use path the FE can poll


class ScanJobStatus(BaseModel):
    job_id: int
    dataset_id: int
    job_type: str
    status: JobStatus
    started_at: datetime
    completed_at: datetime | None = None
    # Populated when status='completed' — assessment_id lets FE redirect
    assessment_id: int | None = None
    tier: int | None = None
    score: float | None = None
    # Populated when status='failed' — error class + message
    error: str | None = None
    error_type: str | None = None
