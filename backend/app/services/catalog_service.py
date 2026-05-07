"""Dataset import and catalog orchestration service."""

import csv
import io
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.operations import ImportJob
from app.models.owner import Owner
from app.services import lineage_service, policy_service
from app.workers.tasks import enqueue_assess

log = logging.getLogger(__name__)


def slugify(name: str) -> str:
    return name.lower().replace(" ", "-").replace("_", "-")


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

    # Auto-assess readiness + detect policy violations for each imported dataset.
    # Phase 3: readiness assess goes through the Celery task queue. In dev/test
    # eager-mode, the task runs sync so the import job still completes with
    # readiness scored — but in prod-async mode the import returns fast and
    # workers process scan jobs in parallel.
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
