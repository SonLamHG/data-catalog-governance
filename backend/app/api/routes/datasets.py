from fastapi import APIRouter

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("")
def list_datasets():
    # Phase 2.2
    return {"message": "TODO"}


@router.get("/{dataset_id}")
def get_dataset(dataset_id: int):
    # Phase 2.2
    return {"message": "TODO"}


@router.patch("/{dataset_id}")
def update_dataset(dataset_id: int):
    # Phase 2.2
    return {"message": "TODO"}


@router.post("/import")
def import_datasets():
    # Phase 2.3
    return {"message": "TODO"}
