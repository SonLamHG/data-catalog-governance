"""Audit log query endpoint (Phase 5).

Read-only. Restricted to admin + auditor roles. Filters: actor, action,
entity_type, entity_id, date range. Paginated for large logs.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.governance import AuditLog
from app.models.user import User
from app.schemas.audit import AuditLogEntry, AuditLogPage

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/logs", response_model=AuditLogPage)
def list_audit_logs(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "auditor"))],
    actor_id: int | None = Query(None),
    action: str | None = Query(None, description="Substring match"),
    entity_type: str | None = Query(None),
    entity_id: int | None = Query(None),
    since: datetime | None = Query(None, description="ISO 8601, inclusive"),
    until: datetime | None = Query(None, description="ISO 8601, exclusive"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    q = db.query(AuditLog)
    if actor_id is not None:
        q = q.filter(AuditLog.actor_id == actor_id)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        q = q.filter(AuditLog.entity_id == entity_id)
    if since:
        q = q.filter(AuditLog.created_at >= since)
    if until:
        q = q.filter(AuditLog.created_at < until)

    total = q.count()
    items = (
        q.order_by(desc(AuditLog.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Eager-load actor info via separate query (avoids per-row N+1).
    actor_ids = {it.actor_id for it in items}
    actors = (
        {u.id: u for u in db.query(User).filter(User.id.in_(actor_ids)).all()}
        if actor_ids
        else {}
    )

    entries = [
        AuditLogEntry(
            id=it.id,
            actor_id=it.actor_id,
            actor_email=actors.get(it.actor_id).email if actors.get(it.actor_id) else None,
            actor_name=actors.get(it.actor_id).full_name if actors.get(it.actor_id) else None,
            action=it.action,
            entity_type=it.entity_type,
            entity_id=it.entity_id,
            payload_json=it.payload_json,
            created_at=it.created_at,
        )
        for it in items
    ]

    return AuditLogPage(
        items=entries,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, (total + page_size - 1) // page_size),
    )


@router.get("/actions", response_model=list[str])
def distinct_actions(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "auditor"))],
):
    """List of all action values seen — feeds the FE filter dropdown."""
    rows = db.query(AuditLog.action).distinct().order_by(AuditLog.action).all()
    return [r[0] for r in rows]


@router.get("/entity-types", response_model=list[str])
def distinct_entity_types(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role("admin", "auditor"))],
):
    rows = (
        db.query(AuditLog.entity_type)
        .distinct()
        .order_by(AuditLog.entity_type)
        .all()
    )
    return [r[0] for r in rows]
