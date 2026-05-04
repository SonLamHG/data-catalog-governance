from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.models.user import Role, User, UserIdentity
from app.schemas.auth import GoogleLoginRequest, LoginRequest, TokenResponse, UserInfo

router = APIRouter(prefix="/auth", tags=["auth"])


def _make_user_info(user: User) -> UserInfo:
    return UserInfo(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        roles=[r.name for r in user.roles],
        is_active=user.is_active,
        avatar_url=user.avatar_url,
    )


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).first()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=_make_user_info(user))


@router.post("/google", response_model=TokenResponse)
def google_login(body: GoogleLoginRequest, db: Session = Depends(get_db)):
    # Verify id_token with Google tokeninfo endpoint
    try:
        r = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": body.credential},
            timeout=10.0,
        )
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Could not reach Google")

    if r.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google token")

    info = r.json()

    # Validate audience to prevent token theft from other apps
    if settings.GOOGLE_CLIENT_ID and info.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token audience mismatch")

    google_sub: str = info["sub"]
    email: str = info.get("email", "")
    full_name: str = info.get("name", email.split("@")[0])
    avatar_url: str | None = info.get("picture")

    # Lookup by SSO identity first
    identity = (
        db.query(UserIdentity).filter_by(provider="google", provider_sub=google_sub).first()
    )

    if identity:
        user = identity.user
    else:
        # Check if a local (seeded) user with same email exists — link the identity
        user = db.query(User).filter(User.email == email).first()
        if not user:
            # New user: create with default viewer role
            viewer_role = db.query(Role).filter(Role.name == "viewer").first()
            user = User(
                email=email,
                full_name=full_name,
                avatar_url=avatar_url,
                password_hash=None,
            )
            if viewer_role:
                user.roles.append(viewer_role)
            db.add(user)
            db.flush()

        db.add(UserIdentity(user_id=user.id, provider="google", provider_sub=google_sub))

    user.last_login = datetime.now(timezone.utc)
    if avatar_url:
        user.avatar_url = avatar_url
    db.commit()
    db.refresh(user)

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=_make_user_info(user))


@router.get("/me", response_model=UserInfo)
def me(current_user: User = Depends(get_current_user)):
    return _make_user_info(current_user)
