"""DPIA workflow endpoints.

Flow:
  POST /datasets/{id}/dpia              — create DPIA (draft or submit)
  POST /dpia/{id}/submit                — transition draft → submitted
  POST /dpia/{id}/review                — DQO/admin: approve|reject
  GET  /datasets/{id}/dpia              — list DPIAs for dataset
  GET  /dpia/{id}                       — single DPIA
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.models.dataset import Dataset
from app.models.dpia import DPIAAssessment
from app.models.user import User
from app.schemas.dpia import DPIACreate, DPIAResponse, DPIAReview
from app.services import audit_service

router = APIRouter(tags=["dpia"])


@router.post("/datasets/{dataset_id}/dpia", response_model=DPIAResponse)
def create_dpia(
    dataset_id: int,
    body: DPIACreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward"))],
):
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_id} not found")

    now = datetime.now(timezone.utc)
    dpia = DPIAAssessment(
        dataset_id=dataset_id,
        purpose=body.purpose,
        legal_basis=body.legal_basis.value,
        data_subjects=body.data_subjects,
        data_categories=body.data_categories,
        risks=body.risks,
        mitigations=body.mitigations,
        retention_days=body.retention_days,
        status="submitted" if body.submit else "draft",
        submitted_by=current_user.id if body.submit else None,
        submitted_at=now if body.submit else None,
    )
    db.add(dpia)
    db.flush()

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="dpia_create",
        entity_type="dpia_assessment",
        entity_id=dpia.id,
        payload={"dataset_id": dataset_id, "submitted": body.submit},
    )
    db.commit()
    db.refresh(dpia)
    return dpia


@router.post("/dpia/{dpia_id}/submit", response_model=DPIAResponse)
def submit_dpia(
    dpia_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "data_steward"))],
):
    dpia = db.get(DPIAAssessment, dpia_id)
    if not dpia:
        raise HTTPException(status_code=404, detail="DPIA not found")
    if dpia.status != "draft":
        raise HTTPException(status_code=400, detail=f"Only draft DPIAs can be submitted (current: {dpia.status})")

    dpia.status = "submitted"
    dpia.submitted_by = current_user.id
    dpia.submitted_at = datetime.now(timezone.utc)

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="dpia_submit",
        entity_type="dpia_assessment",
        entity_id=dpia.id,
        payload={},
    )
    db.commit()
    db.refresh(dpia)
    return dpia


@router.post("/dpia/{dpia_id}/review", response_model=DPIAResponse)
def review_dpia(
    dpia_id: int,
    body: DPIAReview,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "dqo"))],
):
    dpia = db.get(DPIAAssessment, dpia_id)
    if not dpia:
        raise HTTPException(status_code=404, detail="DPIA not found")
    if dpia.status != "submitted":
        raise HTTPException(
            status_code=400,
            detail=f"Only submitted DPIAs can be reviewed (current: {dpia.status})",
        )

    now = datetime.now(timezone.utc)
    if body.decision == "approve":
        dpia.status = "approved"
        dpia.approved_by = current_user.id
        dpia.approved_at = now
        dpia.expires_at = now + timedelta(days=body.expiry_days)
        dpia.rejection_reason = None
    else:
        dpia.status = "rejected"
        dpia.rejection_reason = body.reason

    audit_service.log(
        db,
        actor_id=current_user.id,
        action=f"dpia_{body.decision}",
        entity_type="dpia_assessment",
        entity_id=dpia.id,
        payload={"reason": body.reason},
    )
    db.commit()
    db.refresh(dpia)
    return dpia


@router.get("/datasets/{dataset_id}/dpia", response_model=list[DPIAResponse])
def list_dpia(
    dataset_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    return (
        db.query(DPIAAssessment)
        .filter_by(dataset_id=dataset_id)
        .order_by(DPIAAssessment.created_at.desc())
        .all()
    )


@router.get("/dpia/{dpia_id}", response_model=DPIAResponse)
def get_dpia(
    dpia_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    dpia = db.get(DPIAAssessment, dpia_id)
    if not dpia:
        raise HTTPException(status_code=404, detail="DPIA not found")
    return dpia
