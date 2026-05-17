from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.models.access_request import AccessRequest
from app.models.user import User
from app.schemas.access_advisor import AccessRecommendation
from app.schemas.access_request import AccessRequestCreate, AccessRequestResolve, AccessRequestResponse
from app.schemas.common import PaginatedResponse
from app.services import access_advisor_service

router = APIRouter(tags=["access-requests"])


def _build_response(req: AccessRequest) -> AccessRequestResponse:
    return AccessRequestResponse(
        id=req.id,
        dataset_id=req.dataset_id,
        dataset_name=req.dataset.name if req.dataset else None,
        requester_id=req.requester_id,
        requester_email=req.requester.email if req.requester else None,
        requester_name=req.requester.full_name if req.requester else None,
        reason=req.reason,
        intended_use=req.intended_use,
        urgency=req.urgency,
        status=req.status,
        note=req.note,
        created_at=req.created_at,
        resolved_at=req.resolved_at,
        resolved_by=req.resolved_by,
    )


@router.post(
    "/datasets/{dataset_id}/access-requests",
    response_model=AccessRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_access_request(
    dataset_id: int,
    body: AccessRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Check for existing pending request to prevent duplicates
    existing = (
        db.query(AccessRequest)
        .filter(
            AccessRequest.dataset_id == dataset_id,
            AccessRequest.requester_id == current_user.id,
            AccessRequest.status == "pending",
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending access request for this dataset",
        )

    req = AccessRequest(
        dataset_id=dataset_id,
        requester_id=current_user.id,
        reason=body.reason,
        intended_use=body.intended_use,
        urgency=body.urgency,
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return _build_response(req)


@router.get(
    "/datasets/{dataset_id}/access-requests",
    response_model=list[AccessRequestResponse],
)
def list_dataset_access_requests(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    requests = (
        db.query(AccessRequest)
        .filter(AccessRequest.dataset_id == dataset_id)
        .order_by(AccessRequest.created_at.desc())
        .all()
    )
    return [_build_response(r) for r in requests]


@router.get(
    "/access-requests/my",
    response_model=list[AccessRequestResponse],
)
def list_my_access_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    requests = (
        db.query(AccessRequest)
        .filter(AccessRequest.requester_id == current_user.id)
        .order_by(AccessRequest.created_at.desc())
        .all()
    )
    return [_build_response(r) for r in requests]


@router.get(
    "/access-requests",
    response_model=PaginatedResponse[AccessRequestResponse],
)
def list_all_access_requests(
    status_filter: str | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    q = db.query(AccessRequest)
    if status_filter:
        q = q.filter(AccessRequest.status == status_filter)
    total = q.count()
    items = q.order_by(AccessRequest.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=[_build_response(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/access-requests/{request_id}/ai-recommendation",
    response_model=AccessRecommendation,
)
def get_access_recommendation(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Advisory-only: returns an AI recommendation (approve / reject / review)
    plus reasoning to display next to the steward's decision buttons.

    Does NOT decide or pre-fill the action — the steward still clicks
    Approve or Reject explicitly. Source field tells the UI whether the
    hint came from LLM or the deterministic fallback so it can be labelled.
    """
    try:
        out = access_advisor_service.recommend(db, request_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return AccessRecommendation(**out)


@router.patch(
    "/access-requests/{request_id}",
    response_model=AccessRequestResponse,
)
def resolve_access_request(
    request_id: int,
    body: AccessRequestResolve,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    if body.status not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="status must be 'approved' or 'rejected'")

    req = db.get(AccessRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Access request not found")

    req.status = body.status
    req.note = body.note
    req.resolved_at = datetime.now(timezone.utc)
    req.resolved_by = current_user.id
    db.commit()
    db.refresh(req)
    return _build_response(req)
