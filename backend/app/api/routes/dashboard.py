from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.dashboard import DashboardMetrics
from app.services import policy_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardMetrics)
def get_dashboard(db: Session = Depends(get_db)):
    metrics = policy_service.get_dashboard_metrics(db)
    return DashboardMetrics(**metrics)
