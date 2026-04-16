"""Governance Policy Service — Sprint 3 implementation.

Handles:
  - Dashboard aggregation metrics
  - Policy violation detection
  - Risk flags
"""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.governance import PolicyViolation
from app.models.readiness import ReadinessAssessment
from app.models.sensitivity import SensitivityClassification


def get_dashboard_metrics(db: Session) -> dict:
    """Aggregate governance dashboard metrics."""
    total = db.query(Dataset).count()

    # By source system
    by_source = dict(
        db.query(Dataset.source_system, func.count())
        .group_by(Dataset.source_system)
        .all()
    )

    # By sensitivity
    by_sensitivity = dict(
        db.query(Dataset.sensitivity_level, func.count())
        .filter(Dataset.sensitivity_level.isnot(None))
        .group_by(Dataset.sensitivity_level)
        .all()
    )

    # By readiness level
    by_readiness = dict(
        db.query(Dataset.readiness_level, func.count())
        .filter(Dataset.readiness_level.isnot(None))
        .group_by(Dataset.readiness_level)
        .all()
    )

    # Avg readiness score
    avg_score = db.query(func.avg(Dataset.readiness_score)).scalar()

    # Missing fields
    missing_desc = db.query(Dataset).filter(
        (Dataset.business_description.is_(None)) | (Dataset.business_description == "")
    ).count()
    missing_owner = db.query(Dataset).filter(Dataset.owner_id.is_(None)).count()

    # Pending review
    pending_review = db.query(ReadinessAssessment).filter(
        ReadinessAssessment.review_status == "pending"
    ).count()
    pending_review += db.query(SensitivityClassification).filter(
        SensitivityClassification.review_status == "pending"
    ).count()

    # Violations
    violations_count = db.query(PolicyViolation).filter(
        PolicyViolation.status == "open"
    ).count()

    return {
        "total_datasets": total,
        "datasets_by_source": by_source,
        "datasets_by_sensitivity": by_sensitivity,
        "datasets_by_readiness_level": by_readiness,
        "avg_readiness_score": round(avg_score, 1) if avg_score else None,
        "datasets_missing_description": missing_desc,
        "datasets_missing_owner": missing_owner,
        "datasets_pending_review": pending_review,
        "recent_violations_count": violations_count,
    }
