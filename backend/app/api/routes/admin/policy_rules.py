import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.policy_rule import PolicyRule
from app.models.user import User

log = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


class PolicyRuleCreate(BaseModel):
    name: str
    label: str | None = None
    enabled: bool = True
    severity: str = "medium"
    params: dict | None = None


class PolicyRuleUpdate(BaseModel):
    enabled: bool | None = None
    severity: str | None = None
    params: dict | None = None
    label: str | None = None


@router.get("/policy-rules")
def list_policy_rules(db: Session = Depends(get_db), current_user: User = Depends(require_role("admin", "data_steward"))):
    rows = db.query(PolicyRule).all()
    return [
        {
            "name": r.name,
            "label": r.label,
            "enabled": r.enabled,
            "severity": r.severity,
            "params": r.params,
            "updated_by": r.updated_by,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


@router.patch("/policy-rules/{name}")
def update_policy_rule(name: str, body: PolicyRuleUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_role("admin", "data_steward"))):
    r = db.query(PolicyRule).filter(PolicyRule.name == name).first()
    if r is None:
        # create new
        r = PolicyRule(name=name)
        db.add(r)

    # allowed fields: enabled, severity, params, label
    if body.enabled is not None:
        r.enabled = bool(body.enabled)
    if body.severity is not None:
        r.severity = body.severity
    if body.params is not None:
        r.params = body.params
    if body.label is not None:
        r.label = body.label

    r.updated_by = current_user.id
    r.updated_at = datetime.utcnow()
    db.flush()
    db.commit()
    return {"name": r.name, "enabled": r.enabled, "severity": r.severity, "params": r.params}


@router.post("/policy-rules")
def create_policy_rule(body: PolicyRuleCreate, db: Session = Depends(get_db), current_user: User = Depends(require_role("admin", "data_steward"))):
    # Check if rule already exists
    existing = db.query(PolicyRule).filter(PolicyRule.name == body.name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Rule '{body.name}' already exists")
    
    r = PolicyRule(
        name=body.name,
        label=body.label,
        enabled=body.enabled,
        severity=body.severity,
        params=body.params,
        updated_by=current_user.id,
        updated_at=datetime.utcnow(),
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return {
        "name": r.name,
        "label": r.label,
        "enabled": r.enabled,
        "severity": r.severity,
        "params": r.params,
        "updated_by": r.updated_by,
        "updated_at": r.updated_at,
    }


@router.delete("/policy-rules/{name}")
def delete_policy_rule(name: str, db: Session = Depends(get_db), current_user: User = Depends(require_role("admin", "data_steward"))):
    r = db.query(PolicyRule).filter(PolicyRule.name == name).first()
    if r is None:
        raise HTTPException(status_code=404, detail=f"Rule '{name}' not found")
    
    db.delete(r)
    db.commit()
    return {"message": f"Rule '{name}' deleted successfully"}
