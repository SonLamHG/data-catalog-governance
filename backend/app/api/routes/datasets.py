import csv
import io
import json
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import check_dataset_access, get_current_user, get_db, require_role
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.dataset_source import DatasetSourceConnection
from app.models.user import User
from app.repositories import dataset_repo
from app.services import audit_service, connection_service, masking_service
from app.services.readiness.connectors.base import ConnectorError, get_connector
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import (
    ColumnSchema,
    DatasetDeleteResponse,
    DatasetDetail,
    DatasetSummary,
    DatasetUpdateRequest,
)
from app.schemas.preview import DatasetPreviewResponse, PreviewColumnMeta
from app.models.operations import ImportJob
from app.schemas.import_job import ImportJobResult
from app.schemas.lineage import LineageEdge as LineageEdgeSchema, LineageGraphResponse
from app.schemas.readiness import ReadinessDimensionScore, ReadinessResult
from app.schemas.sensitivity import SensitivityResult
from app.schemas.enrichment import DatasetEnrichmentResult
from app.services import catalog_service, dataset_service, lineage_service, metadata_service
from app.api.routes.lineage import build_graph_response
from app.models.enrichment import DatasetEnrichment
from datetime import datetime, timezone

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

    enrichment = None
    if ds.enrichment:
        enrichment = DatasetEnrichmentResult(
            id=ds.enrichment.id,
            business_description=ds.enrichment.business_description,
            tags=ds.enrichment.tags_json,
            suggested_owner_team=ds.enrichment.suggested_owner_team,
            use_case_summary=ds.enrichment.use_case_summary,
            full_metadata=ds.enrichment.full_metadata_json,
            model_version=ds.enrichment.model_version,
            prompt_version=ds.enrichment.prompt_version,
            enriched_at=ds.enrichment.enriched_at,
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
        enrichment=enrichment,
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
        # utf-8-sig swallows the BOM that /export.csv writes, so a user
        # can download, edit in Excel, and re-upload without corruption.
        content = file.file.read().decode("utf-8-sig")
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
    current_user: User = Depends(get_current_user),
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

    if body.name is not None:
        ds.name = body.name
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
        # utf-8-sig: tolerate BOM-prefixed files (Excel save-as UTF-8 emits one).
        datasets_content = datasets_file.file.read().decode("utf-8-sig")
        columns_content = columns_file.file.read().decode("utf-8-sig")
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


def _stream_rows_as_csv(
    rows: Iterator[dict],
    header: list[str],
    chunk_rows: int = 1000,
) -> Iterator[bytes]:
    """Serialize an iterator of row-dicts to a CSV byte stream.

    Buffer flushes every `chunk_rows` so memory stays bounded regardless of
    table size. `extrasaction='ignore'` drops columns the source has but the
    catalog header doesn't list — survives source-side schema drift.

    First chunk is prefixed with a UTF-8 BOM so Excel on Windows opens the
    file as UTF-8 instead of CP1252 (Vietnamese diacritics break otherwise).
    """
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=header, extrasaction="ignore")
    writer.writeheader()
    yield buf.getvalue().encode("utf-8")
    buf.seek(0)
    buf.truncate(0)

    n = 0
    for row in rows:
        writer.writerow(row)
        n += 1
        if n % chunk_rows == 0:
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)

    tail = buf.getvalue()
    if tail:
        yield tail.encode("utf-8")


def _resolve_connector_for_dataset(ds: Dataset, db: Session):
    """Shared lookup used by /preview and /data — returns (src, connector).

    Raises HTTPException with the same status codes both endpoints already
    documented, so callers can let the exception propagate.
    """
    src = (
        db.query(DatasetSourceConnection)
        .filter(DatasetSourceConnection.dataset_id == ds.id)
        .first()
    )
    if src is None:
        raise HTTPException(
            status_code=409,
            detail="Dataset has no source connection registered — cannot read data",
        )
    try:
        dsn = connection_service.resolve_connection_dsn(src)
        connector = get_connector(src.connector_type, dsn)
    except ConnectorError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return src, connector


# Preview is a *teaser* — 10-20 sample rows so a catalog browser can
# tell if the dataset is what they're looking for, not a data viewer.
# Anyone who needs the full thing goes through /data with an approved
# access request.
PREVIEW_DEFAULT_SIZE = 10
PREVIEW_MAX_SIZE = 20


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewResponse)
def preview_dataset(
    dataset_id: int,
    limit: int = Query(PREVIEW_DEFAULT_SIZE, ge=1, le=PREVIEW_MAX_SIZE),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Sample rows with PII masking applied per-column.

    Same access gate as `/data` (dataset_access). Masking is based on the
    caller's role + heuristic PII detection on column names. Admin users
    see raw values; everyone else sees masked PII columns regardless of
    dataset sensitivity_level.

    The response is intentionally NOT a stream — preview is bounded to
    `PREVIEW_MAX_SIZE` rows, so we can render column-level mask metadata
    in the same payload (FE wants both rows and the "this column was
    masked" badge in one round-trip).
    """
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    check_dataset_access(dataset_id, current_user, db)

    if not ds.columns:
        raise HTTPException(
            status_code=409,
            detail="Dataset has no columns registered — cannot preview",
        )

    src, connector = _resolve_connector_for_dataset(ds, db)

    user_role_names = [r.name for r in current_user.roles]
    column_names = [c.column_name for c in ds.columns]
    policy = masking_service.build_policy(column_names, user_role_names)
    masked_for_role = any(p.masked for p in policy.values())

    try:
        sample = connector.sample(src.source_table, size=limit)
    except ConnectorError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    masked_rows = [masking_service.mask_row(r, policy) for r in sample.rows]

    column_meta = [
        PreviewColumnMeta(
            column_name=c.column_name,
            data_type=c.data_type,
            pii_type=policy[c.column_name].pii_type.value,
            masked=policy[c.column_name].masked,
        )
        for c in ds.columns
    ]

    disclosure: str | None = None
    if masked_for_role:
        disclosure = (
            "Some columns are masked because they appear to contain personal data. "
            "Request elevated access if you need raw values for an authorised purpose."
        )

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="preview_data",
        entity_type="dataset",
        entity_id=dataset_id,
        payload={
            "sample_size": sample.sample_size,
            "strategy": sample.sampling_strategy,
            "masked_for_role": masked_for_role,
            "masked_columns": [c for c, p in policy.items() if p.masked],
        },
    )
    db.commit()

    return DatasetPreviewResponse(
        dataset_id=ds.id,
        columns=column_meta,
        rows=masked_rows,
        total_rows=sample.total_rows,
        sample_size=sample.sample_size,
        sampling_strategy=sample.sampling_strategy,
        masked_for_role=masked_for_role,
        masking_disclosure=disclosure,
    )


@router.get("/{dataset_id}/data")
def download_dataset_data(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream the dataset's rows as CSV.

    Authorization comes entirely from `check_dataset_access` — the same gate
    used by the metadata endpoint. If the dataset is confidential/restricted,
    the viewer must have an approved AccessRequest (or be in a governance
    role); otherwise any authenticated user can pull.

    The stream uses the registered Connector for the dataset's source
    (CSV file, postgres, ...) so big tables don't hit catalog memory.
    """
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    check_dataset_access(dataset_id, current_user, db)

    header = [c.column_name for c in ds.columns]
    if not header:
        raise HTTPException(
            status_code=409,
            detail="Dataset has no columns registered — cannot stream data",
        )

    src, connector = _resolve_connector_for_dataset(ds, db)

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="download_data",
        entity_type="dataset",
        entity_id=dataset_id,
        payload={"format": "csv", "source": src.connector_type},
    )
    db.commit()

    filename = f"{ds.slug}.csv"
    return StreamingResponse(
        _stream_rows_as_csv(connector.iter_rows(src.source_table), header),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{dataset_id}/metadata.json")
def download_dataset_metadata(dataset_id: int, db: Session = Depends(get_db)):
    """Download complete metadata (including enrichment) as JSON file."""
    ds = dataset_repo.get_dataset_detail(db, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    detail = _build_detail(ds, db)
    
    # Build metadata JSON with all available data
    metadata = {
        "dataset": {
            "id": detail.id,
            "name": detail.name,
            "slug": detail.slug,
            "description": detail.description,
            "business_description": detail.business_description,
            "source_system": detail.source_system,
            "owner": detail.owner.name if detail.owner else None,
            "tags": detail.tags,
            "status": detail.status,
            "created_at": detail.created_at.isoformat(),
            "updated_at": detail.updated_at.isoformat(),
            "last_scanned_at": detail.last_scanned_at.isoformat() if detail.last_scanned_at else None,
            "last_reviewed_at": detail.last_reviewed_at.isoformat() if detail.last_reviewed_at else None,
        },
        "schema": {
            "columns": [
                {
                    "name": c.column_name,
                    "data_type": c.data_type,
                    "nullable": c.nullable,
                    "description": c.description,
                }
                for c in detail.columns
            ]
        },
        "readiness": detail.readiness.model_dump() if detail.readiness else None,
        "sensitivity": detail.sensitivity.model_dump() if detail.sensitivity else None,
        "enrichment": detail.enrichment.model_dump() if detail.enrichment else None,
    }
    
    # Return as JSON file download
    filename = f"{detail.slug}-metadata.json"
    return Response(
        content=json.dumps(metadata, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.post("/{dataset_id}/enrich", response_model=DatasetDetail)
def enrich_dataset_metadata(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Enrich dataset metadata using LLM metadata service."""
    ds = dataset_repo.get_dataset_detail(db, dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    
    try:
        # Generate full metadata bundle with LLM enrichment
        enrichment_result = metadata_service.generate_full_metadata(ds, ds.columns)
        
        # Upsert enrichment record
        existing_enrichment = db.query(DatasetEnrichment).filter(
            DatasetEnrichment.dataset_id == ds.id
        ).first()
        
        if existing_enrichment:
            existing_enrichment.business_description = enrichment_result.get("enrichment", {}).get("business_description")
            existing_enrichment.tags_json = enrichment_result.get("enrichment", {}).get("tags")
            existing_enrichment.suggested_owner_team = enrichment_result.get("enrichment", {}).get("suggested_owner_team")
            existing_enrichment.use_case_summary = enrichment_result.get("enrichment", {}).get("use_case_summary")
            existing_enrichment.full_metadata_json = enrichment_result
            existing_enrichment.enriched_at = datetime.now(timezone.utc)
        else:
            enrichment = DatasetEnrichment(
                dataset_id=ds.id,
                business_description=enrichment_result.get("enrichment", {}).get("business_description"),
                tags_json=enrichment_result.get("enrichment", {}).get("tags"),
                suggested_owner_team=enrichment_result.get("enrichment", {}).get("suggested_owner_team"),
                use_case_summary=enrichment_result.get("enrichment", {}).get("use_case_summary"),
                full_metadata_json=enrichment_result,
            )
            db.add(enrichment)
        
        db.commit()
        
        # Refetch to get updated data
        ds_fresh = dataset_repo.get_dataset_detail(db, ds.id)
        return _build_detail(ds_fresh, db)
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Enrichment failed: {str(e)}")
