from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db  # noqa: F401 — re-export for routes
from app.core.security import decode_access_token
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)

RESTRICTED_SENSITIVITY = {"confidential", "restricted"}
GOVERNANCE_ROLES = {"admin", "data_steward", "dqo", "auditor"}


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def check_dataset_access(dataset_id: int, current_user: User, db: Session) -> None:
    """Raise 403 if the dataset is confidential/restricted and the user has no approved access request."""
    from app.models.access_request import AccessRequest
    from app.models.dataset import Dataset

    ds = db.get(Dataset, dataset_id)
    if not ds:
        return  # 404 handled by route

    if (ds.sensitivity_level or "").lower() not in RESTRICTED_SENSITIVITY:
        return  # public/internal — allow all authenticated users

    user_roles = {r.name for r in current_user.roles}
    if user_roles & GOVERNANCE_ROLES:
        return  # governance roles bypass access check

    approved = (
        db.query(AccessRequest)
        .filter_by(
            dataset_id=dataset_id,
            requester_id=current_user.id,
            status="approved",
        )
        .first()
    )
    if not approved:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access not granted. Submit an access request for this dataset.",
        )


def require_role(*allowed_roles: str) -> Callable:
    """Dependency that checks if current user has one of the allowed roles.

    Usage: current_user: User = Depends(require_role("admin", "data_steward"))
    """

    def checker(current_user: User = Depends(get_current_user)) -> User:
        user_roles = {r.name for r in current_user.roles}
        if not user_roles & set(allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of: {', '.join(allowed_roles)}",
            )
        return current_user

    return checker
