from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.dataset import Dataset
from app.models.user import User
from app.services import readiness_service

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/enrich/{dataset_id}")
def enrich_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Trigger AI metadata enrichment. Person 3 will implement the actual service."""
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    # TODO: Person 3 implements enrichment_service.enrich_dataset()
    return {"dataset_id": dataset_id, "status": "not_implemented", "message": "Enrichment service pending implementation"}


@router.post("/classify/{dataset_id}")
def classify_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Trigger AI sensitivity classification. Person 3 will implement the actual service."""
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    # TODO: Person 3 implements classification_service.classify_sensitivity()
    return {"dataset_id": dataset_id, "status": "not_implemented", "message": "Classification service pending implementation"}


@router.post("/assess-readiness/{dataset_id}")
def assess_readiness_endpoint(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Trigger rules-based readiness assessment."""
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    assessment = readiness_service.assess_readiness(db, dataset_id)
    db.commit()
    return {
        "dataset_id": dataset_id,
        "assessment_id": assessment.id,
        "overall_score": assessment.overall_score,
        "current_level": assessment.current_level,
        "status": "completed",
    }
