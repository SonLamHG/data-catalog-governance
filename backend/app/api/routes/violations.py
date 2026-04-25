import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.dataset import Dataset
from app.models.governance import PolicyViolation
from app.models.sensitivity import SensitivityClassification
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.dashboard import PolicyViolation as PolicyViolationSchema
from app.schemas.sensitivity import SensitivityResult, SensitivityReviewRequest
from app.services import audit_service, policy_service, readiness_service

log = logging.getLogger(__name__)

router = APIRouter(tags=["governance"])


@router.get("/violations", response_model=PaginatedResponse[PolicyViolationSchema])
def list_violations(
    page: int = 1,
    page_size: int = 20,
    severity: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(PolicyViolation).join(Dataset)

    if severity:
        query = query.filter(PolicyViolation.severity == severity)

    total = query.count()
    violations = (
        query.order_by(PolicyViolation.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for v in violations:
        ds = db.get(Dataset, v.dataset_id)
        items.append(
            PolicyViolationSchema(
                id=v.id,
                dataset_id=v.dataset_id,
                dataset_name=ds.name if ds else "unknown",
                violation_type=v.violation_type,
                severity=v.severity,
                message=v.message,
                status=v.status,
                created_at=v.created_at,
            )
        )

    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/datasets/{dataset_id}/sensitivity/review", response_model=SensitivityResult)
def review_sensitivity(
    dataset_id: int,
    body: SensitivityReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    # Get latest classification for this dataset
    classification = (
        db.query(SensitivityClassification)
        .filter(SensitivityClassification.dataset_id == dataset_id)
        .order_by(SensitivityClassification.classified_at.desc())
        .first()
    )
    if not classification:
        raise HTTPException(status_code=404, detail="No sensitivity classification found for this dataset")

    # Update review
    classification.review_status = body.review_status.value
    classification.reviewed_by = current_user.id

    # Override label if reviewer disagrees
    if body.override_label is not None:
        classification.label = body.override_label.value
        # Update denormalized field on dataset
        dataset = db.get(Dataset, dataset_id)
        if dataset:
            dataset.sensitivity_level = body.override_label.value

    db.flush()

    # Re-assess readiness since sensitivity may have changed
    try:
        readiness_service.assess_readiness(db, dataset_id)
    except Exception:
        pass  # Don't fail review if readiness re-assessment fails

    # Re-evaluate policy violations — label override may fix or trigger rules
    try:
        policy_service.detect_violations(db, dataset_id)
    except Exception:
        pass

    # Audit log
    audit_service.log(
        db,
        actor_id=current_user.id,
        action="override_sensitivity" if body.override_label else "review_sensitivity",
        entity_type="sensitivity_classification",
        entity_id=classification.id,
        payload={"review_status": body.review_status.value, "override_label": body.override_label.value if body.override_label else None},
    )

    db.commit()
    db.refresh(classification)

    return SensitivityResult.model_validate(classification)


@router.post("/violations/detect/{dataset_id}")
def trigger_detection(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Re-run the violation rule engine for a single dataset.

    Useful after metadata edits (e.g. owner assigned, status changed) to refresh
    which violations are open. Idempotent — duplicates are suppressed and fixed
    violations are auto-resolved.
    """
    try:
        result = policy_service.detect_violations(db, dataset_id)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        db.rollback()
        log.error("Violation detection failed for dataset %d: %s", dataset_id, exc)
        raise HTTPException(status_code=500, detail="Violation detection failed")

    return {
        "dataset_id": dataset_id,
        "created": len(result["created"]),
        "resolved": len(result["resolved"]),
        "unchanged": len(result["unchanged"]),
    }


@router.post("/violations/detect-all")
def trigger_detection_all(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """Run the violation rule engine across every dataset (admin only).

    Use to backfill violations for datasets imported before the engine existed,
    or after governance rule changes.
    """
    try:
        totals = policy_service.detect_violations_for_all(db)
        db.commit()
    except Exception as exc:
        db.rollback()
        log.error("Bulk violation detection failed: %s", exc)
        raise HTTPException(status_code=500, detail="Bulk detection failed")

    return totals
