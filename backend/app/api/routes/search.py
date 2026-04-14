from fastapi import APIRouter

router = APIRouter(tags=["search"])


@router.get("/search")
def search_datasets():
    # Phase 2.4
    return {"message": "TODO"}


@router.get("/filters")
def get_filters():
    # Phase 2.4
    return {"message": "TODO"}
