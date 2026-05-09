from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import check_dataset_access, get_current_user, get_current_user_any_auth, get_db, require_role
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.user import User
from app.repositories import dataset_repo
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import (
    ColumnSchema,
    DatasetDeleteResponse,
    DatasetDetail,
    DatasetSummary,
    DatasetUpdateRequest,
)
from app.models.operations import ImportJob
from app.schemas.import_job import ImportJobResult
from app.schemas.lineage import LineageEdge as LineageEdgeSchema, LineageGraphResponse
from app.schemas.readiness import ReadinessDimensionScore, ReadinessResult
from app.schemas.sensitivity import SensitivityResult
from app.services import catalog_service, dataset_service, lineage_service
from app.api.routes.lineage import build_graph_response

MAX_LINEAGE_DEPTH = 10

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _build_summary(ds: Dataset) -> DatasetSummary:
    return DatasetSummary(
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


def _build_lineage_edge(edge, direction: str) -> LineageEdgeSchema:
    return LineageEdgeSchema(
        id=edge.id,
        source_dataset_id=edge.source_dataset_id,
        source_dataset_name=edge.source_dataset.name if edge.source_dataset else None,
        source_system=edge.source_system,
        source_reference=edge.source_reference,
        target_dataset_id=edge.target_dataset_id,
        target_dataset_name=edge.target_dataset.name if edge.target_dataset else None,
        edge_type=edge.edge_type,
        confidence=edge.confidence,
        run_id=edge.run_id,
        job_namespace=edge.job_namespace,
        job_name=edge.job_name,
        created_by_id=edge.created_by_id,
        created_by_name=edge.created_by.full_name if edge.created_by else None,
        transformation_sql=edge.transformation_sql,
        facets=edge.facets or {},
        created_at=edge.created_at,
    )


def _build_detail(ds: Dataset, db: Session) -> DatasetDetail:
    # Use eagerly-loaded relationships from get_dataset_detail (no extra queries)
    latest_sens = None
    if ds.sensitivity_classifications:
        latest_sens_model = max(ds.sensitivity_classifications, key=lambda s: s.classified_at)
        latest_sens = SensitivityResult.model_validate(latest_sens_model)

    latest_read = None
    if ds.readiness_assessments:
        latest_read_model = max(ds.readiness_assessments, key=lambda r: r.assessed_at)
        latest_read = ReadinessResult(
            id=latest_read_model.id,
            overall_score=latest_read_model.overall_score,
            current_level=latest_read_model.current_level,
            confidence=latest_read_model.confidence,
            dimension_scores=[
                ReadinessDimensionScore.model_validate(d) for d in latest_read_model.dimension_scores
            ],
            blocking_gaps_json=latest_read_model.blocking_gaps_json,
            recommended_actions_json=latest_read_model.recommended_actions_json,
            model_version=latest_read_model.model_version,
            prompt_version=latest_read_model.prompt_version,
            review_status=latest_read_model.review_status,
            reviewed_by=latest_read_model.reviewed_by,
            assessed_at=latest_read_model.assessed_at,
        )

    return DatasetDetail(
        id=ds.id,
        name=ds.name,
        slug=ds.slug,
        description=ds.description,
        business_description=ds.business_description,
        source_system=ds.source_system,
        owner=ds.owner,
        tags=[t.tag for t in ds.tags],
        status=ds.status,
        sensitivity_level=ds.sensitivity_level,
        readiness_level=ds.readiness_level,
        readiness_score=ds.readiness_score,
        columns=[ColumnSchema.model_validate(c) for c in ds.columns],
        sensitivity=latest_sens,
        readiness=latest_read,
        lineage_incoming=[_build_lineage_edge(e, "incoming") for e in ds.lineage_as_target],
        lineage_outgoing=[_build_lineage_edge(e, "outgoing") for e in ds.lineage_as_source],
        last_scanned_at=ds.last_scanned_at,
        last_reviewed_at=ds.last_reviewed_at,
        created_at=ds.created_at,
        updated_at=ds.updated_at,
    )


def _build_partial_detail(ds: Dataset) -> DatasetDetail:
    """Return metadata-only detail when viewer has no approved access."""
    return DatasetDetail(
        id=ds.id,
        name=ds.name,
        slug=ds.slug,
        description=ds.description,
        business_description=ds.business_description,
        source_system=ds.source_system,
        owner=ds.owner,
        tags=[t.tag for t in ds.tags],
        status=ds.status,
        sensitivity_level=ds.sensitivity_level,
        readiness_level=ds.readiness_level,
        readiness_score=ds.readiness_score,
        columns=[],
        sensitivity=None,
        readiness=None,
        lineage_incoming=[],
        lineage_outgoing=[],
        created_at=ds.created_at,
        updated_at=ds.updated_at,
        access_denied=True,
    )


@router.get("", response_model=PaginatedResponse[DatasetSummary])
def list_datasets(
    page: int = 1,
    page_size: int = 20,
    source_system: list[str] | None = Query(default=None),
    sensitivity: list[str] | None = Query(default=None),
    readiness: list[str] | None = Query(default=None),
    owner_id: int | None = None,
    tag: list[str] | None = Query(default=None),
    q: str | None = None,
    db: Session = Depends(get_db),
):
    datasets, total = dataset_repo.get_datasets_paginated(
        db,
        page=page,
        page_size=page_size,
        source_systems=source_system,
        sensitivities=sensitivity,
        readiness_levels=readiness,
        owner_id=owner_id,
        tags=tag,
        q=q,
    )
    return PaginatedResponse(
        items=[_build_summary(ds) for ds in datasets],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---- Phase 7 — bulk-edit + export round-trip ----------------------------
# Defined BEFORE /{dataset_id} so they win route matching: GET /datasets/export.csv
# would otherwise be parsed as `dataset_id="export.csv"` and fail int validation
# (FastAPI returns 422 instead of falling through, since both routes are GET).


@router.post("/bulk-edit", response_model=ImportJobResult)
def bulk_edit_datasets(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Update business metadata on existing datasets from one CSV.

    Update-only — datasets that don't exist are reported as errors, not
    created. Recognised columns: dataset_name (required), description,
    business_description, owner_team, tags, source_system. Schema columns are
    NEVER touched here — use the connector flow for schema changes.
    """
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted")
    try:
        content = file.file.read().decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded")

    job = catalog_service.bulk_edit_from_csv(
        db,
        content,
        actor_id=current_user.id,
        filename=file.filename,
    )
    return ImportJobResult.model_validate(job)


@router.get("/export.csv")
def export_datasets(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Stream the catalog as CSV for round-trip edit.

    Header matches `bulk-edit`: open in Excel, edit business fields, re-upload.
    Tags use `|` as separator inside the cell to avoid quoting headaches.
    """
    payload = catalog_service.export_datasets_csv(db)
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="datasets.csv"'},
    )


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_any_auth),
):
    ds = dataset_repo.get_dataset_detail(db, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    try:
        check_dataset_access(dataset_id, current_user, db)
        return _build_detail(ds, db)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_403_FORBIDDEN:
            return _build_partial_detail(ds)
        raise



@router.delete("/{dataset_id}", response_model=DatasetDeleteResponse)
def delete_dataset_endpoint(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Hard-delete a dataset and every dependent row.

    Removes the source connection (and its CSV file if applicable), all
    columns, lineage edges, readiness assessments, sensitivity
    classifications, policy violations, and audit job rows. Action is
    audit-logged with full impact counts before the delete commits.

    This is destructive and irreversible — FE must confirm with the user.
    """
    # Snapshot the name for the response before the row vanishes.
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    name = ds.name

    impact = dataset_service.delete_dataset(
        db, dataset_id=dataset_id, actor_id=current_user.id
    )
    if impact is None:
        # Race: row vanished between get + delete. Treat as 404.
        raise HTTPException(status_code=404, detail="Dataset not found")

    return DatasetDeleteResponse(
        dataset_id=dataset_id,
        dataset_name=name,
        **impact,
    )


@router.get("/{dataset_id}/lineage/upstream", response_model=LineageGraphResponse)
def get_dataset_upstream(
    dataset_id: int,
    depth: int = Query(3, ge=1, le=MAX_LINEAGE_DEPTH),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    pairs = lineage_service.get_upstream(db, dataset_id, max_depth=depth)
    return build_graph_response(
        direction="upstream",
        root_dataset_id=dataset_id,
        edge_depth_pairs=pairs,
        max_depth=depth,
        db=db,
    )


@router.get("/{dataset_id}/lineage/downstream", response_model=LineageGraphResponse)
def get_dataset_downstream(
    dataset_id: int,
    depth: int = Query(3, ge=1, le=MAX_LINEAGE_DEPTH),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if db.get(Dataset, dataset_id) is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    pairs = lineage_service.get_downstream(db, dataset_id, max_depth=depth)
    return build_graph_response(
        direction="downstream",
        root_dataset_id=dataset_id,
        edge_depth_pairs=pairs,
        max_depth=depth,
        db=db,
    )


@router.patch("/{dataset_id}", response_model=DatasetDetail)
def update_dataset(
    dataset_id: int,
    body: DatasetUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    if body.description is not None:
        ds.description = body.description
    if body.owner_id is not None:
        ds.owner_id = body.owner_id
    if body.status is not None:
        ds.status = body.status
    if body.tags is not None:
        db.query(DatasetTag).filter(DatasetTag.dataset_id == ds.id).delete()
        for tag in body.tags:
            db.add(DatasetTag(dataset_id=ds.id, tag=tag))

    db.commit()
    db.refresh(ds)

    ds_full = dataset_repo.get_dataset_detail(db, ds.id)
    return _build_detail(ds_full, db)


@router.post("/import", response_model=ImportJobResult)
def import_datasets(
    datasets_file: UploadFile = File(...),
    columns_file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    try:
        datasets_content = datasets_file.file.read().decode("utf-8")
        columns_content = columns_file.file.read().decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV files must be UTF-8 encoded")

    job = catalog_service.import_from_csv(
        db,
        datasets_content=datasets_content,
        columns_content=columns_content,
        filename=datasets_file.filename or "upload.csv",
    )
    return ImportJobResult.model_validate(job)


@router.get("/imports/{import_id}", response_model=ImportJobResult)
def get_import_job(import_id: int, db: Session = Depends(get_db)):
    job = db.get(ImportJob, import_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found")
    return ImportJobResult.model_validate(job)
