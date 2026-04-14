from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login():
    # Phase 2.1
    return {"message": "TODO"}


@router.get("/me")
def me():
    # Phase 2.1
    return {"message": "TODO"}
