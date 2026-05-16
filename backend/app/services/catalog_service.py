"""Dataset import and catalog orchestration service."""

import csv
import io
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.enrichment import DatasetEnrichment
from app.models.operations import ImportJob
from app.models.owner import Owner
from app.services import classification_service, lineage_service, metadata_service, policy_service
from app.workers.tasks import enqueue_assess

log = logging.getLogger(__name__)


def slugify(name: str) -> str:
    return name.lower().replace(" ", "-").replace("_", "-")
    

# ---- Phase 7 — bulk edit + export round-trip ---------------------------


_BULK_EDIT_FIELDS = {
    "business_description",
    "description",
    "owner_team",
    "tags",
    "source_system",
}


def bulk_edit_from_csv(
    db: Session,
    csv_content: str,
    *,
    actor_id: int,
    filename: str = "bulk-edit.csv",
) -> ImportJob:
    """Update business metadata on existing datasets from a 1-file CSV.

    Distinct from `import_from_csv`:
      - Updates only — datasets that don't exist are reported as errors, not
        created (avoids accidental upserts on typos).
      - Touches business fields only (description, business_description,
        owner_team, tags, source_system). Never schema columns.
      - Returns the same ImportJob shape so the FE can reuse the result UI.

    CSV header MUST contain `dataset_name`. Other recognised columns are
    written if present; unrecognised columns are silently ignored.
    """
    job = ImportJob(filename=filename, status="processing", total_rows=0, processed_rows=0)
    db.add(job)
    db.flush()

    errors: list[dict] = []
    # Strip BOM if caller handed us a raw export string. Endpoint upload uses
    # utf-8-sig decode already; this guards programmatic callers and tests.
    csv_content = csv_content.lstrip("\ufeff")
    try:
        reader = list(csv.DictReader(io.StringIO(csv_content)))
    except csv.Error as e:
        job.status = "failed"
        job.errors_json = [{"row": 0, "message": f"CSV parse error: {e}"}]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    if not reader:
        job.status = "failed"
        job.errors_json = [{"row": 0, "message": "CSV is empty or has no data rows"}]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    headers = set(reader[0].keys())
    if "dataset_name" not in headers:
        job.status = "failed"
        job.errors_json = [
            {"row": 0, "message": "Required header missing: dataset_name"}
        ]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    relevant = headers & _BULK_EDIT_FIELDS
    if not relevant:
        job.status = "failed"
        job.errors_json = [
            {
                "row": 0,
                "message": (
                    "CSV has no editable business fields. Recognised: "
                    + ", ".join(sorted(_BULK_EDIT_FIELDS))
                ),
            }
        ]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    job.total_rows = len(reader)

    for i, row in enumerate(reader, start=1):
        try:
            name = (row.get("dataset_name") or "").strip()
            if not name:
                errors.append({"row": i, "message": "Missing dataset_name"})
                continue

            ds = db.query(Dataset).filter(Dataset.name == name).first()
            if ds is None:
                errors.append(
                    {"row": i, "message": f"Dataset {name!r} not found (bulk-edit is update-only)"}
                )
                continue

            # Owner upsert if owner_team given
            if "owner_team" in row and row["owner_team"] is not None:
                team = row["owner_team"].strip()
                if team:
                    owner = db.query(Owner).filter(Owner.name == team).first()
                    if not owner:
                        owner = Owner(name=team, type="team")
                        db.add(owner)
                        db.flush()
                    ds.owner_id = owner.id

            # Business text fields
            for field in ("description", "business_description", "source_system"):
                if field in row and row[field] is not None and row[field] != "":
                    setattr(ds, field, row[field])

            # Tags — replace
            if "tags" in row and row["tags"] is not None:
                db.query(DatasetTag).filter(DatasetTag.dataset_id == ds.id).delete()
                for tag in row["tags"].split("|"):
                    tag = tag.strip()
                    if tag:
                        db.add(DatasetTag(dataset_id=ds.id, tag=tag))

            job.processed_rows += 1
        except Exception as e:  # noqa: BLE001 — surface per-row error
            errors.append({"row": i, "message": str(e)})

    job.status = "completed" if not errors else "failed"
    job.errors_json = errors if errors else None
    job.completed_at = datetime.now(timezone.utc)
    db.commit()
    return job


def export_datasets_csv(db: Session) -> str:
    """Render the catalog as a single CSV string for round-trip edit.

    Header matches what `bulk_edit_from_csv` accepts so a user can:
      1. GET /datasets/export.csv
      2. Open in Excel, edit business_description / owner_team / tags
      3. POST /datasets/bulk-edit with the modified file

    Prepends a UTF-8 BOM (U+FEFF) so Excel on Windows opens it as UTF-8
    instead of falling back to CP1252 and mojibake-ing Vietnamese text.
    The bulk-edit upload path decodes with `utf-8-sig` to swallow the BOM
    on round-trip.
    """
    out = io.StringIO()
    out.write("\ufeff")
    fieldnames = [
        "dataset_name",
        "source_system",
        "description",
        "business_description",
        "owner_team",
        "tags",
        "sensitivity_level",
        "readiness_level",
    ]
    writer = csv.DictWriter(out, fieldnames=fieldnames)
    writer.writeheader()

    rows = (
        db.query(Dataset)
        .order_by(Dataset.name)
        .all()
    )
    for ds in rows:
        writer.writerow(
            {
                "dataset_name": ds.name,
                "source_system": ds.source_system or "",
                "description": ds.description or "",
                "business_description": ds.business_description or "",
                "owner_team": ds.owner.name if ds.owner else "",
                "tags": "|".join(t.tag for t in ds.tags),
                "sensitivity_level": ds.sensitivity_level or "",
                "readiness_level": ds.readiness_level or "",
            }
        )
    return out.getvalue()


def import_from_csv(
    db: Session,
    datasets_content: str,
    columns_content: str,
    filename: str,
) -> ImportJob:
    job = ImportJob(filename=filename, status="processing", total_rows=0, processed_rows=0)
    db.add(job)
    db.flush()

    errors: list[dict] = []

    # Strip BOM defensively (utf-8-sig at API layer handles uploads, but
    # programmatic callers may pass raw export strings).
    datasets_content = datasets_content.lstrip("\ufeff")
    columns_content = columns_content.lstrip("\ufeff")

    # Parse CSVs with validation
    try:
        datasets_reader = list(csv.DictReader(io.StringIO(datasets_content)))
        columns_reader = list(csv.DictReader(io.StringIO(columns_content)))
    except csv.Error as e:
        job.status = "failed"
        job.errors_json = [{"row": 0, "message": f"CSV parse error: {e}"}]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    if not datasets_reader:
        job.status = "failed"
        job.errors_json = [{"row": 0, "message": "Datasets CSV is empty or has no data rows"}]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    required_headers = {"dataset_name", "source_system"}
    actual_headers = set(datasets_reader[0].keys())
    missing = required_headers - actual_headers
    if missing:
        job.status = "failed"
        job.errors_json = [{"row": 0, "message": f"Missing required CSV headers: {missing}"}]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job

    job.total_rows = len(datasets_reader)

    # Index columns by dataset_name
    columns_by_dataset: dict[str, list[dict]] = {}
    for row in columns_reader:
        columns_by_dataset.setdefault(row["dataset_name"], []).append(row)

    for i, row in enumerate(datasets_reader, start=1):
        try:
            name = row.get("dataset_name", "").strip()
            if not name:
                errors.append({"row": i, "message": "Missing dataset_name"})
                continue

            # Upsert owner
            owner = None
            owner_team = row.get("owner_team", "").strip()
            if owner_team:
                owner = db.query(Owner).filter(Owner.name == owner_team).first()
                if not owner:
                    owner = Owner(name=owner_team, type="team")
                    db.add(owner)
                    db.flush()

            # Upsert dataset
            dataset = db.query(Dataset).filter(Dataset.name == name).first()
            if dataset:
                dataset.description = row.get("description", dataset.description)
                dataset.source_system = row.get("source_system", dataset.source_system)
                dataset.owner_id = owner.id if owner else dataset.owner_id
            else:
                dataset = Dataset(
                    name=name,
                    slug=slugify(name),
                    description=row.get("description", ""),
                    source_system=row.get("source_system", ""),
                    owner_id=owner.id if owner else None,
                    status="active",
                )
                db.add(dataset)
            db.flush()

            # Tags
            db.query(DatasetTag).filter(DatasetTag.dataset_id == dataset.id).delete()
            tags_str = row.get("tags", "")
            for tag in tags_str.split("|"):
                tag = tag.strip()
                if tag:
                    db.add(DatasetTag(dataset_id=dataset.id, tag=tag))

            # Columns — upsert by (dataset_id, column_name) so existing rows keep
            # their id; column_lineage_edges has FK to dataset_columns(id) without
            # cascade, so DELETE+INSERT would violate the constraint.
            #
            # Phase 7 guard: if the dataset already has an active connection,
            # the connector's discover_schema is the canonical source of truth
            # for columns. Skip the CSV-side column writes so legacy CSV
            # imports don't clobber connector-derived schemas.
            from app.models.dataset_source import DatasetSourceConnection

            has_connection = (
                db.query(DatasetSourceConnection.id)
                .filter(
                    DatasetSourceConnection.dataset_id == dataset.id,
                    DatasetSourceConnection.active.is_(True),
                )
                .first()
                is not None
            )
            if not has_connection:
                existing_cols = {c.column_name: c for c in dataset.columns}
                for col in columns_by_dataset.get(name, []):
                    col_name = col.get("column_name", "")
                    if not col_name:
                        continue
                    data_type = col.get("data_type", "")
                    nullable = col.get("nullable", "true").lower() == "true"
                    description = col.get("description", "")
                    if col_name in existing_cols:
                        existing = existing_cols[col_name]
                        existing.data_type = data_type
                        existing.nullable = nullable
                        existing.description = description
                    else:
                        db.add(
                            DatasetColumn(
                                dataset_id=dataset.id,
                                column_name=col_name,
                                data_type=data_type,
                                nullable=nullable,
                                description=description,
                            )
                        )

            # Auto-register lineage: source_system → dataset (OpenLineage import job context)
            lineage_service.register_import_lineage(
                db,
                source_system=dataset.source_system,
                target_dataset_id=dataset.id,
                import_job_id=job.id,
            )

            job.processed_rows += 1

        except Exception as e:
            errors.append({"row": i, "message": str(e)})

    # Auto-classify → assess readiness → detect policy violations for each imported dataset.
    # Order follows sequence diagram: Classification must precede Readiness so the
    # "safe" dimension has a sensitivity_level to score against.
    # Phase 3: classification runs sync (fast — rules + LLM on metadata only),
    # readiness assess goes through the Celery task queue. In dev/test eager-mode
    # the task runs sync so the import job still completes with readiness scored;
    # in prod-async mode the import returns fast and workers process scan jobs in parallel.
    # Policy violations stay sync (no profiling needed, runs in <100ms).
    db.flush()
    for row in datasets_reader:
        name = row.get("dataset_name", "").strip()
        if not name:
            continue
        dataset = db.query(Dataset).filter(Dataset.name == name).first()
        if not dataset:
            continue
        try:
            classification_service.classify_sensitivity(db, dataset.id)
        except Exception as e:
            log.warning(f"Auto-classification failed for {name}: {e}")
        try:
            # Generate full metadata bundle with LLM enrichment
            enrichment_result = metadata_service.generate_full_metadata(dataset, dataset.columns)
            existing_enrichment = db.query(DatasetEnrichment).filter(DatasetEnrichment.dataset_id == dataset.id).first()
            if existing_enrichment:
                existing_enrichment.business_description = enrichment_result.get("enrichment", {}).get("business_description")
                existing_enrichment.tags_json = enrichment_result.get("enrichment", {}).get("tags")
                existing_enrichment.suggested_owner_team = enrichment_result.get("enrichment", {}).get("suggested_owner_team")
                existing_enrichment.use_case_summary = enrichment_result.get("enrichment", {}).get("use_case_summary")
                existing_enrichment.full_metadata_json = enrichment_result
                existing_enrichment.enriched_at = datetime.now(timezone.utc)
            else:
                enrichment = DatasetEnrichment(
                    dataset_id=dataset.id,
                    business_description=enrichment_result.get("enrichment", {}).get("business_description"),
                    tags_json=enrichment_result.get("enrichment", {}).get("tags"),
                    suggested_owner_team=enrichment_result.get("enrichment", {}).get("suggested_owner_team"),
                    use_case_summary=enrichment_result.get("enrichment", {}).get("use_case_summary"),
                    full_metadata_json=enrichment_result,
                )
                db.add(enrichment)
        except Exception as e:
            log.warning(f"Enrichment generation failed for {name}: {e}")
        try:
            enqueue_assess(
                db,
                dataset_id=dataset.id,
                profile_code=None,
                computed_by=f"import_job:{job.id}",
            )
        except Exception as e:
            log.warning(f"Auto-readiness enqueue failed for {name}: {e}")
        try:
            policy_service.detect_violations(db, dataset.id)
        except Exception as e:
            log.warning(f"Auto-violation-detection failed for {name}: {e}")

    job.status = "completed" if not errors else "failed"
    job.errors_json = errors if errors else None
    job.completed_at = datetime.now(timezone.utc)
    db.commit()

    return job
