from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.dataset import Dataset, DatasetTag
from app.models.owner import Owner
from app.repositories import dataset_repo
from app.schemas.common import OwnerTeam, PaginatedResponse
from app.schemas.dashboard import FilterOptions
from app.schemas.dataset import DatasetSummary

router = APIRouter(tags=["search"])


@router.get("/search", response_model=PaginatedResponse[DatasetSummary])
def search_datasets(
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
):
    datasets, total = dataset_repo.get_datasets_paginated(db, page=page, page_size=page_size, q=q)
    items = []
    for ds in datasets:
        items.append(
            DatasetSummary(
                id=ds.id,
                name=ds.name,
                slug=ds.slug,
                description=ds.description,
                business_description=ds.business_description,
                source_system=ds.source_system,
                owner=ds.owner,
                sensitivity_level=ds.sensitivity_level,
                readiness_level=ds.readiness_level,
                readiness_score=ds.readiness_score,
                tags=[t.tag for t in ds.tags],
                status=ds.status,
                updated_at=ds.updated_at,
            )
        )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/filters", response_model=FilterOptions)
def get_filters(db: Session = Depends(get_db)):
    source_systems = [r[0] for r in db.query(Dataset.source_system).distinct().all() if r[0]]

    owners = db.query(Owner).order_by(Owner.name).all()
    owner_list = [OwnerTeam.model_validate(o) for o in owners]

    sensitivity_levels = [
        r[0] for r in db.query(Dataset.sensitivity_level).distinct().all() if r[0]
    ]

    readiness_levels = [
        r[0] for r in db.query(Dataset.readiness_level).distinct().all() if r[0]
    ]

    tags = [r[0] for r in db.query(DatasetTag.tag).distinct().order_by(DatasetTag.tag).all()]

    return FilterOptions(
        source_systems=sorted(source_systems),
        owners=owner_list,
        sensitivity_levels=sorted(sensitivity_levels),
        readiness_levels=sorted(readiness_levels),
        tags=tags,
    )
