from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.security import generate_api_key
from app.models.api_key import ApiKey
from app.models.user import User

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class ApiKeyCreateRequest(BaseModel):
    name: str
    description: str | None = None
    expires_in_days: int | None = None


class ApiKeyCreatedResponse(BaseModel):
    id: int
    name: str
    prefix: str
    key: str
    expires_at: datetime | None

    model_config = {"from_attributes": True}


class ApiKeyListItem(BaseModel):
    id: int
    name: str
    description: str | None
    prefix: str
    is_active: bool
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None

    model_config = {"from_attributes": True}


@router.post("", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_api_key(
    body: ApiKeyCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    full_key, prefix, key_hash = generate_api_key()
    expires_at = None
    if body.expires_in_days is not None:
        expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=body.expires_in_days)

    ak = ApiKey(
        user_id=current_user.id,
        name=body.name,
        description=body.description,
        prefix=prefix,
        key_hash=key_hash,
        is_active=True,
        created_at=datetime.utcnow(),
        expires_at=expires_at,
    )
    db.add(ak)
    db.commit()
    db.refresh(ak)

    return ApiKeyCreatedResponse(
        id=ak.id,
        name=ak.name,
        prefix=ak.prefix,
        key=full_key,
        expires_at=ak.expires_at,
    )


@router.get("", response_model=list[ApiKeyListItem])
def list_api_keys(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    keys = (
        db.query(ApiKey)
        .filter_by(user_id=current_user.id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [ApiKeyListItem.model_validate(k) for k in keys]


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_or_delete_api_key(
    key_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ak = db.get(ApiKey, key_id)
    if not ak:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    if ak.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your API key")
    if ak.is_active:
        ak.is_active = False
        db.commit()
    else:
        db.delete(ak)
        db.commit()
