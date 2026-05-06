from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.models.user import Role, User, UserIdentity
from app.schemas.auth import GoogleLoginRequest, LoginRequest, TokenResponse, UserInfo

router = APIRouter(prefix="/auth", tags=["auth"])

# Reusable transport object — google-auth caches Google's public keys here,
# re-fetching only when they expire (~24 h). No network call per login.
_google_request = google_requests.Request()


def _verify_google_token(credential: str) -> dict:
    """Verify a Google ID token locally using cached public keys.

    Raises HTTP 401 if the token is invalid, expired, or has wrong audience.
    """
    audience = settings.GOOGLE_CLIENT_ID or None  # None → skip aud check
    try:
        return google_id_token.verify_oauth2_token(
            credential,
            _google_request,
            audience=audience,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Google token: {exc}",
        )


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
    # 1. Verify token locally — no external HTTP call per login
    info = _verify_google_token(body.credential)

    google_sub: str = info["sub"]
    email: str = info.get("email", "")
    full_name: str = info.get("name", email.split("@")[0])
    avatar_url: str | None = info.get("picture")

    # 2. Look up by SSO identity (eager-load user to avoid extra query)
    identity = (
        db.query(UserIdentity)
        .options(joinedload(UserIdentity.user))
        .filter_by(provider="google", provider_sub=google_sub)
        .first()
    )

    if identity:
        user = identity.user
    else:
        # 3. Find existing local user by email, or create a new one
        user = db.query(User).filter(User.email == email).first()
        if not user:
            # Race-safe creation: two concurrent requests with the same email
            # would both pass the check above; catch the resulting IntegrityError
            # from the unique constraint and re-fetch the winner's row.
            viewer_role = db.query(Role).filter(Role.name == "viewer").first()
            try:
                user = User(
                    email=email,
                    full_name=full_name,
                    avatar_url=avatar_url,
                    password_hash=None,
                )
                if viewer_role:
                    user.roles.append(viewer_role)
                db.add(user)
                db.flush()  # assigns user.id; raises IntegrityError on race
            except IntegrityError:
                db.rollback()
                user = db.query(User).filter(User.email == email).first()
                if not user:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="User creation conflict — please retry",
                    )

        # 4. Link the Google identity (guard against concurrent link as well)
        already_linked = (
            db.query(UserIdentity)
            .filter_by(provider="google", provider_sub=google_sub)
            .first()
        )
        if not already_linked:
            try:
                db.add(UserIdentity(user_id=user.id, provider="google", provider_sub=google_sub))
                db.flush()
            except IntegrityError:
                db.rollback()
                # Another request linked it concurrently — that's fine

    # 5. Update profile fields and commit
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
