from fastapi import APIRouter

router = APIRouter(tags=["readiness"])


@router.get("/datasets/{dataset_id}/readiness")
def get_readiness(dataset_id: int):
    # Phase 3.3
    return {"message": "TODO"}


@router.post("/datasets/{dataset_id}/readiness/review")
def review_readiness(dataset_id: int):
    # Phase 3.3
    return {"message": "TODO"}
