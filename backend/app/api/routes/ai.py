import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.dataset import Dataset
from app.models.user import User
from app.models.sensitivity import SensitivityClassification
from app.schemas.sensitivity import (
    BatchClassifyItem,
    BatchClassifyRequest,
    SensitivityResult,
    SensitivityReviewRequest,
)
from app.schemas.suggest import SuggestMetadataRequest, SuggestMetadataResponse
from pydantic import BaseModel
from datetime import datetime
from app.services import (
    classification_service,
    enrichment_service,
    policy_service,
    readiness_service,
    suggest_service,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai"])


class PendingClassificationItem(BaseModel):
    classification_id: int
    dataset_id: int
    dataset_name: str
    label: str
    confidence: float
    classified_at: datetime
    explanation: str


@router.get("/classify/pending", response_model=list[PendingClassificationItem])
def list_pending_classifications(
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """List sensitivity classifications still awaiting reviewer decision.

    Returns the most recent pending classifications across all datasets so a
    steward has a single queue to work through (separate from per-dataset
    detail page). Capped at 100 to keep response light — the dashboard's
    `pending_sensitivity_review` counter shows the true total.
    """
    rows = (
        db.query(SensitivityClassification, Dataset)
        .join(Dataset, Dataset.id == SensitivityClassification.dataset_id)
        .filter(SensitivityClassification.review_status == "pending")
        .order_by(SensitivityClassification.classified_at.desc())
        .limit(limit)
        .all()
    )
    return [
        PendingClassificationItem(
            classification_id=c.id,
            dataset_id=c.dataset_id,
            dataset_name=ds.name,
            label=c.label,
            confidence=c.confidence,
            classified_at=c.classified_at,
            explanation=c.explanation,
        )
        for c, ds in rows
    ]


@router.post("/suggest-metadata", response_model=SuggestMetadataResponse)
def suggest_metadata(
    body: SuggestMetadataRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Suggest dataset metadata from a freshly-introspected schema.

    Stateless — no DB writes, no Dataset row required. Used by the connector
    wizard to prefill `dataset_name`, `tags`, etc. before the user clicks
    Register. Falls back to a deterministic heuristic if OPENAI_API_KEY is
    not configured so the FE button always returns something.
    """
    result = suggest_service.suggest_metadata(
        source_table=body.source_table,
        source_system=body.source_system,
        columns=[c.model_dump() for c in body.columns],
        sample_rows=body.sample_rows,
        db=db,
    )
    return SuggestMetadataResponse(**result)


@router.post("/enrich/{dataset_id}")
def enrich_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Trigger AI metadata enrichment, then auto-classify sensitivity.

    Enrichment and classification are committed in separate transactions so that
    enrichment results are always saved even if classification fails.
    """
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    try:
        result = enrichment_service.enrich_dataset(db, dataset_id)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        db.rollback()
        log.error("Enrichment failed for dataset %d: %s", dataset_id, exc)
        raise HTTPException(status_code=500, detail="Enrichment failed")

    # Auto-classify after enrichment so sensitivity_level is set before any
    # subsequent readiness assessment (sequence: enrichment → classification → readiness).
    try:
        classification_service.classify_sensitivity(db, dataset_id)
        try:
            policy_service.detect_violations(db, dataset_id)
        except Exception as exc:
            log.warning("Violation detection failed for dataset %d: %s", dataset_id, exc)
        db.commit()
    except Exception as exc:
        db.rollback()
        log.warning("Auto-classification failed after enrichment for dataset %d: %s", dataset_id, exc)

    return {"dataset_id": dataset_id, "status": "completed", "result": result}


@router.post("/classify/{dataset_id}", response_model=SensitivityResult)
def classify_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Trigger AI sensitivity classification for a dataset.

    Uses a hybrid rules + LLM approach:
    - Rules scan column names/descriptions for PII signals (always runs)
    - GPT-4o provides nuanced classification if OPENAI_API_KEY is configured
    - LLM result is merged with rules floor (LLM cannot downgrade below rules)

    Creates a new SensitivityClassification record on each call (full audit trail).
    Also updates dataset.sensitivity_level (denormalized field).

    Returns the classification result. If confidence < 0.7, review_status is
    set to "pending" and a data steward should review via the review endpoint.
    """
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    try:
        classification = classification_service.classify_sensitivity(db, dataset_id)
        try:
            readiness_service.assess_readiness(db, dataset_id)
        except Exception as exc:
            log.warning("Readiness re-assessment failed for dataset %d: %s", dataset_id, exc)
        try:
            policy_service.detect_violations(db, dataset_id)
        except Exception as exc:
            log.warning("Violation detection failed for dataset %d: %s", dataset_id, exc)
        db.commit()
        db.refresh(classification)
        return classification
    except ValueError as exc:
        code = 404 if "not found" in str(exc).lower() else 400
        raise HTTPException(status_code=code, detail=str(exc))
    except Exception as exc:
        db.rollback()
        log.error("Classification failed for dataset %d: %s", dataset_id, exc)
        raise HTTPException(status_code=500, detail="Classification failed")


@router.patch("/classify/{classification_id}/review", response_model=SensitivityResult)
def review_classification(
    classification_id: int,
    body: SensitivityReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Apply a human review decision to an existing classification.

    Allows data stewards to approve, reject, or override the AI-generated label.
    If override_label is provided, dataset.sensitivity_level is also updated.
    """
    try:
        classification = classification_service.review_classification(
            db,
            classification_id=classification_id,
            review_status=body.review_status.value,
            reviewer_id=current_user.id,
            override_label=body.override_label.value if body.override_label else None,
        )
        db.commit()
        db.refresh(classification)
        return classification
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        db.rollback()
        log.error("Review failed for classification %d: %s", classification_id, exc)
        raise HTTPException(status_code=500, detail="Review failed")


@router.post("/classify-batch", response_model=list[BatchClassifyItem])
def classify_batch(
    body: BatchClassifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Classify multiple datasets in a single request (max 20 at a time).

    Each dataset is classified independently. Partial failures are reported
    per item rather than failing the entire batch.
    """
    if len(body.dataset_ids) > 20:
        raise HTTPException(status_code=400, detail="Batch size exceeds limit of 20 datasets")

    results: list[BatchClassifyItem] = []
    for dataset_id in body.dataset_ids:
        ds = db.get(Dataset, dataset_id)
        if not ds:
            results.append(BatchClassifyItem(dataset_id=dataset_id, success=False, error="Dataset not found"))
            continue
        try:
            classification = classification_service.classify_sensitivity(db, dataset_id)
            try:
                readiness_service.assess_readiness(db, dataset_id)
            except Exception as exc:
                log.warning("Readiness re-assessment failed for dataset %d: %s", dataset_id, exc)
            try:
                policy_service.detect_violations(db, dataset_id)
            except Exception as exc:
                log.warning("Violation detection failed for dataset %d: %s", dataset_id, exc)
            db.commit()
            db.refresh(classification)
            results.append(
                BatchClassifyItem(
                    dataset_id=dataset_id,
                    success=True,
                    result=SensitivityResult.model_validate(classification),
                )
            )
        except Exception as exc:
            db.rollback()
            log.error("Batch classification failed for dataset %d: %s", dataset_id, exc)
            results.append(BatchClassifyItem(dataset_id=dataset_id, success=False, error=str(exc)))

    return results


@router.post("/assess-readiness/{dataset_id}")
def assess_readiness_endpoint(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Trigger rules-based readiness assessment."""
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    assessment = readiness_service.assess_readiness(db, dataset_id)
    try:
        policy_service.detect_violations(db, dataset_id)
    except Exception as exc:
        log.warning("Violation detection failed for dataset %d: %s", dataset_id, exc)
    db.commit()
    return {
        "dataset_id": dataset_id,
        "assessment_id": assessment.id,
        "overall_score": assessment.overall_score,
        "current_level": assessment.current_level,
        "status": "completed",
    }
