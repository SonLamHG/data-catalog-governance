from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.user import User
from app.repositories import ai_usage_repo
from app.schemas.ai_usage import AIUsageLogRead, AIUsageSummary

router = APIRouter(prefix="/ai-cost", tags=["ai-cost"])


@router.get("/summary", response_model=AIUsageSummary)
def get_cost_summary(
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin", "data_steward")),
):
    data = ai_usage_repo.get_summary(db, start_date=start_date, end_date=end_date)
    return AIUsageSummary(**data)


@router.get("/logs", response_model=list[AIUsageLogRead])
def get_cost_logs(
    operation_type: str | None = Query(None, description="Filter by operation: classification | enrichment"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin", "data_steward")),
):
    return ai_usage_repo.get_logs(db, operation_type=operation_type, limit=limit, offset=offset)
