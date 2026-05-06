import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require_role
from app.models.user import Role, User, UserIdentity
from app.schemas.admin import (
    VALID_ROLES,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserUpdateRequest,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def _serialize(user: User) -> AdminUserItem:
    role = user.roles[0].name if user.roles else "viewer"
    providers = list({i.provider for i in user.identities})
    if user.password_hash:
        providers.append("local")
    return AdminUserItem(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role,
        is_active=user.is_active,
        avatar_url=user.avatar_url,
        last_login=user.last_login.isoformat() if user.last_login else None,
        auth_providers=sorted(providers),
        created_at=user.created_at.isoformat(),
    )


@router.get("/users", response_model=AdminUserListResponse)
def list_users(
    q: str | None = Query(None, description="Search by name or email"),
    role: str | None = Query(None),
    is_active: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin")),
):
    query = db.query(User)

    if q:
        like = f"%{q}%"
        query = query.filter(
            User.full_name.ilike(like) | User.email.ilike(like)
        )

    if is_active is not None:
        query = query.filter(User.is_active == is_active)

    if role:
        query = query.join(User.roles).filter(Role.name == role)

    total = query.count()
    users = (
        query.options(selectinload(User.roles), selectinload(User.identities))
        .order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return AdminUserListResponse(
        items=[_serialize(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.patch("/users/{user_id}", response_model=AdminUserItem)
def update_user(
    user_id: int,
    body: AdminUserUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role("admin")),
):
    user = (
        db.query(User)
        .options(selectinload(User.roles), selectinload(User.identities))
        .filter(User.id == user_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if body.is_active is False and user_id == current_admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account",
        )

    if body.role is not None:
        if user_id == current_admin.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot change your own role",
            )
        if body.role not in VALID_ROLES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}",
            )
        new_role = db.query(Role).filter(Role.name == body.role).first()
        if not new_role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Role '{body.role}' not found in DB")
        user.roles.clear()
        user.roles.append(new_role)

    if body.is_active is not None:
        user.is_active = body.is_active

    db.commit()
    db.refresh(user)
    return _serialize(user)
