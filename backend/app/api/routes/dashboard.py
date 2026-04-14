from fastapi import APIRouter

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def get_dashboard():
    # Sprint 3
    return {"message": "TODO"}
