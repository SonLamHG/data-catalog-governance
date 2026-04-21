from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.lineage import LineageEdge
from app.models.owner import Owner
from app.models.readiness import ReadinessAssessment
from app.models.sensitivity import SensitivityClassification


def get_datasets_paginated(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    source_system: str | None = None,
    sensitivity: str | None = None,
    readiness: str | None = None,
    owner_id: int | None = None,
    tag: str | None = None,
    q: str | None = None,
) -> tuple[list[Dataset], int]:
    # Build filter query on Dataset IDs first (no eager loading)
    filter_query = db.query(Dataset.id)

    if source_system:
        filter_query = filter_query.filter(Dataset.source_system == source_system)
    if sensitivity:
        filter_query = filter_query.filter(Dataset.sensitivity_level == sensitivity)
    if readiness:
        filter_query = filter_query.filter(Dataset.readiness_level == readiness)
    if owner_id:
        filter_query = filter_query.filter(Dataset.owner_id == owner_id)
    if tag:
        filter_query = filter_query.join(DatasetTag).filter(DatasetTag.tag == tag)
    if q:
        pattern = f"%{q}%"
        filter_query = filter_query.filter(
            or_(
                Dataset.name.ilike(pattern),
                Dataset.description.ilike(pattern),
                Dataset.business_description.ilike(pattern),
            )
        )

    # Count on distinct IDs to avoid duplicates from joins
    total = filter_query.distinct().count()

    # Get paginated IDs
    dataset_ids = [
        row[0]
        for row in filter_query.distinct()
        .order_by(Dataset.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    ]

    if not dataset_ids:
        return [], total

    # Load full objects with eager loading (no duplicate risk since IDs are distinct)
    datasets = (
        db.query(Dataset)
        .options(joinedload(Dataset.owner), joinedload(Dataset.tags))
        .filter(Dataset.id.in_(dataset_ids))
        .order_by(Dataset.id.desc())
        .all()
    )

    return datasets, total


def get_dataset_detail(db: Session, dataset_id: int) -> Dataset | None:
    return (
        db.query(Dataset)
        .options(
            joinedload(Dataset.owner),
            joinedload(Dataset.columns),
            joinedload(Dataset.tags),
            joinedload(Dataset.sensitivity_classifications),
            joinedload(Dataset.readiness_assessments).joinedload(
                ReadinessAssessment.dimension_scores
            ),
            joinedload(Dataset.lineage_as_target).joinedload(LineageEdge.source_dataset),
            joinedload(Dataset.lineage_as_source).joinedload(LineageEdge.target_dataset),
        )
        .filter(Dataset.id == dataset_id)
        .first()
    )


def get_latest_sensitivity(db: Session, dataset_id: int) -> SensitivityClassification | None:
    return (
        db.query(SensitivityClassification)
        .filter(SensitivityClassification.dataset_id == dataset_id)
        .order_by(SensitivityClassification.classified_at.desc())
        .first()
    )


def get_latest_readiness(db: Session, dataset_id: int) -> ReadinessAssessment | None:
    return (
        db.query(ReadinessAssessment)
        .options(joinedload(ReadinessAssessment.dimension_scores))
        .filter(ReadinessAssessment.dataset_id == dataset_id)
        .order_by(ReadinessAssessment.assessed_at.desc())
        .first()
    )
