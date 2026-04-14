from fastapi import APIRouter

router = APIRouter(tags=["governance"])


@router.get("/violations")
def list_violations():
    # Sprint 3
    return {"message": "TODO"}


@router.post("/datasets/{dataset_id}/sensitivity/review")
def review_sensitivity(dataset_id: int):
    # Sprint 3
    return {"message": "TODO"}
