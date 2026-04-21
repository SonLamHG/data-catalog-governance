"""Audit logging service — records who did what to which entity."""

from sqlalchemy.orm import Session

from app.models.governance import AuditLog


def log(
    db: Session,
    *,
    actor_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    payload: dict | None = None,
) -> AuditLog:
    """Create an audit log entry.

    Actions: import, enrich, classify, assess_readiness, review_sensitivity,
             review_readiness, update_dataset, override_sensitivity
    Entity types: dataset, sensitivity_classification, readiness_assessment, import_job
    """
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload_json=payload,
    )
    db.add(entry)
    db.flush()
    return entry
