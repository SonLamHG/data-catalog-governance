"""Phase 7 tests — bulk-edit + export round-trip + column-skip-on-connection.

Coverage:
  - bulk_edit_from_csv: success path updates business fields without touching schema
  - bulk_edit_from_csv: missing dataset → error in result, not auto-create
  - bulk_edit_from_csv: bad header rejected
  - bulk_edit_from_csv: tags replaced (split on `|`)
  - export_datasets_csv: header matches bulk-edit input, round-trip works
  - import_from_csv: skips column writes when dataset has active connection
  - Routes: RBAC, content-type
"""
from __future__ import annotations

import csv
import io
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import SessionLocal, get_db
from app.main import app
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.dataset_source import DatasetSourceConnection
from app.models.lineage import LineageEdge
from app.models.operations import AIJobRun, ImportJob
from app.services import catalog_service
from app.services.connection_service import csv_dsn_from_path
from app.core import secrets as secret_store
from app.core.secrets import LocalSecretStore, set_active_store


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _user(role: str = "data_steward", uid: int = 1) -> MagicMock:
    user = MagicMock()
    user.id = uid
    user.is_active = True
    user.full_name = "Test User"
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


@pytest.fixture
def real_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client_steward(real_db):
    app.dependency_overrides[get_db] = lambda: real_db
    app.dependency_overrides[get_current_user] = lambda: _user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_viewer():
    app.dependency_overrides[get_db] = lambda: MagicMock()
    app.dependency_overrides[get_current_user] = lambda: _user("viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def _seed_dataset(real_db: Session, name: str | None = None, with_connection: bool = False) -> Dataset:
    name = name or f"phase7_{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=name,
        slug=name.lower(),
        description="seed",
        business_description="seed bd",
        source_system="ORIG",
        status="active",
    )
    real_db.add(ds)
    real_db.flush()
    real_db.add(DatasetColumn(dataset_id=ds.id, column_name="id", data_type="int4", nullable=False))
    real_db.add(DatasetColumn(dataset_id=ds.id, column_name="email", data_type="text", nullable=True))
    real_db.add(DatasetTag(dataset_id=ds.id, tag="seed-tag"))
    if with_connection:
        set_active_store(LocalSecretStore())
        real_db.add(
            DatasetSourceConnection(
                dataset_id=ds.id,
                connector_type="postgres",
                dsn_ref=secret_store.put_secret("postgres://x"),
                source_table="t",
                active=True,
            )
        )
    real_db.commit()
    real_db.refresh(ds)
    return ds


def _cleanup(real_db: Session, dataset_id: int) -> None:
    real_db.query(LineageEdge).filter(
        (LineageEdge.target_dataset_id == dataset_id)
        | (LineageEdge.source_dataset_id == dataset_id)
    ).delete(synchronize_session=False)
    real_db.query(DatasetSourceConnection).filter_by(dataset_id=dataset_id).delete()
    real_db.query(DatasetTag).filter_by(dataset_id=dataset_id).delete()
    real_db.query(DatasetColumn).filter_by(dataset_id=dataset_id).delete()
    real_db.query(AIJobRun).filter_by(dataset_id=dataset_id).delete()
    real_db.query(Dataset).filter_by(id=dataset_id).delete()
    real_db.commit()


# ---------------------------------------------------------------------------
# bulk_edit_from_csv — service-level tests
# ---------------------------------------------------------------------------


def test_bulk_edit_updates_business_fields_only(real_db):
    ds = _seed_dataset(real_db)
    try:
        csv_content = (
            "dataset_name,business_description,owner_team,tags\n"
            f"{ds.name},Updated business desc,commerce-ops,orders|sales\n"
        )
        job = catalog_service.bulk_edit_from_csv(
            real_db, csv_content, actor_id=1
        )
        assert job.status == "completed"
        assert job.processed_rows == 1
        assert job.errors_json is None

        real_db.refresh(ds)
        assert ds.business_description == "Updated business desc"
        # Owner upserted
        assert ds.owner is not None and ds.owner.name == "commerce-ops"
        # Tags replaced
        tags = {t.tag for t in ds.tags}
        assert tags == {"orders", "sales"}
        # Columns untouched
        cols = real_db.query(DatasetColumn).filter_by(dataset_id=ds.id).all()
        assert len(cols) == 2  # the two seeded columns still present
    finally:
        _cleanup(real_db, ds.id)


def test_bulk_edit_missing_dataset_errors(real_db):
    csv_content = (
        "dataset_name,business_description\n"
        "ghost_dataset_xyz_404,Updated\n"
    )
    job = catalog_service.bulk_edit_from_csv(
        real_db, csv_content, actor_id=1
    )
    try:
        assert job.status == "failed"
        assert job.processed_rows == 0
        assert job.errors_json
        assert "not found" in job.errors_json[0]["message"]
    finally:
        real_db.query(ImportJob).filter_by(id=job.id).delete()
        real_db.commit()


def test_bulk_edit_rejects_missing_header(real_db):
    csv_content = "wrong_header\nfoo\n"
    job = catalog_service.bulk_edit_from_csv(real_db, csv_content, actor_id=1)
    try:
        assert job.status == "failed"
        assert "dataset_name" in job.errors_json[0]["message"]
    finally:
        real_db.query(ImportJob).filter_by(id=job.id).delete()
        real_db.commit()


def test_bulk_edit_rejects_no_editable_fields(real_db):
    csv_content = "dataset_name\nfoo\n"
    job = catalog_service.bulk_edit_from_csv(real_db, csv_content, actor_id=1)
    try:
        assert job.status == "failed"
        assert "editable" in job.errors_json[0]["message"]
    finally:
        real_db.query(ImportJob).filter_by(id=job.id).delete()
        real_db.commit()


def test_bulk_edit_partial_per_row_error(real_db):
    """One valid row + one missing row → status=failed, processed=1."""
    ds = _seed_dataset(real_db)
    try:
        csv_content = (
            "dataset_name,business_description\n"
            f"{ds.name},Good update\n"
            "ghost_404,Should fail\n"
        )
        job = catalog_service.bulk_edit_from_csv(real_db, csv_content, actor_id=1)
        assert job.status == "failed"  # any error → failed
        assert job.processed_rows == 1
        assert len(job.errors_json) == 1
        real_db.refresh(ds)
        assert ds.business_description == "Good update"
    finally:
        _cleanup(real_db, ds.id)


# ---------------------------------------------------------------------------
# export_datasets_csv — round-trip
# ---------------------------------------------------------------------------


def test_export_round_trip(real_db):
    ds = _seed_dataset(real_db)
    try:
        out = catalog_service.export_datasets_csv(real_db)
        # Export now emits a UTF-8 BOM so Excel on Windows opens it as UTF-8.
        # Real callers strip via utf-8-sig (API) or .lstrip in the service.
        assert out.startswith("\ufeff"), "export should be BOM-prefixed for Excel"
        # Parseable CSV after BOM is stripped
        rows = list(csv.DictReader(io.StringIO(out.lstrip("\ufeff"))))
        assert any(r["dataset_name"] == ds.name for r in rows)
        # Header includes round-trip fields
        assert "business_description" in rows[0].keys()
        assert "owner_team" in rows[0].keys()

        # Round-trip: feed it back into bulk_edit unchanged — service strips BOM
        job = catalog_service.bulk_edit_from_csv(real_db, out, actor_id=1)
        assert job.status == "completed", job.errors_json
    finally:
        _cleanup(real_db, ds.id)


# ---------------------------------------------------------------------------
# import_from_csv — column-skip-on-connection guard
# ---------------------------------------------------------------------------


def test_import_skips_columns_when_connection_exists(real_db, monkeypatch):
    """Re-importing a dataset that has an active connection should NOT
    overwrite its columns — connector is canonical."""
    ds = _seed_dataset(real_db, with_connection=True)
    try:
        # Patch enqueue_assess + policy_service to no-op so we don't pull in
        # the full readiness pipeline for this narrow test
        monkeypatch.setattr(
            "app.services.catalog_service.enqueue_assess", lambda *a, **k: None
        )
        monkeypatch.setattr(
            "app.services.catalog_service.policy_service.detect_violations",
            lambda *a, **k: None,
        )

        datasets_csv = (
            "dataset_name,source_system\n"
            f"{ds.name},NEW_SOURCE\n"
        )
        # CSV claims the dataset has different columns
        columns_csv = (
            "dataset_name,column_name,data_type,nullable,description\n"
            f"{ds.name},should_not_appear,text,true,clobbered\n"
        )

        job = catalog_service.import_from_csv(
            real_db,
            datasets_content=datasets_csv,
            columns_content=columns_csv,
            filename="test.csv",
        )
        assert job.status == "completed"

        # Verify: columns are still the original {id, email}, not {should_not_appear}
        col_names = {
            c.column_name
            for c in real_db.query(DatasetColumn).filter_by(dataset_id=ds.id).all()
        }
        assert col_names == {"id", "email"}, (
            f"Connection-backed dataset got its columns clobbered: {col_names}"
        )

        # Business fields ARE updated though
        real_db.refresh(ds)
        assert ds.source_system == "NEW_SOURCE"
    finally:
        _cleanup(real_db, ds.id)


def test_import_writes_columns_when_no_connection(real_db, monkeypatch):
    """Sanity check the inverse: no connection → columns ARE upserted."""
    ds = _seed_dataset(real_db, with_connection=False)
    try:
        monkeypatch.setattr(
            "app.services.catalog_service.enqueue_assess", lambda *a, **k: None
        )
        monkeypatch.setattr(
            "app.services.catalog_service.policy_service.detect_violations",
            lambda *a, **k: None,
        )

        datasets_csv = (
            "dataset_name,source_system\n"
            f"{ds.name},KEEP\n"
        )
        columns_csv = (
            "dataset_name,column_name,data_type,nullable,description\n"
            f"{ds.name},extra_col,text,true,added by csv\n"
        )

        job = catalog_service.import_from_csv(
            real_db,
            datasets_content=datasets_csv,
            columns_content=columns_csv,
            filename="test.csv",
        )
        assert job.status == "completed"

        col_names = {
            c.column_name
            for c in real_db.query(DatasetColumn).filter_by(dataset_id=ds.id).all()
        }
        assert "extra_col" in col_names
    finally:
        _cleanup(real_db, ds.id)


# ---------------------------------------------------------------------------
# Routes — RBAC + content-type
# ---------------------------------------------------------------------------


def test_bulk_edit_route_requires_role(client_viewer):
    resp = client_viewer.post(
        "/api/v1/datasets/bulk-edit",
        files={"file": ("x.csv", io.BytesIO(b"dataset_name\nfoo\n"), "text/csv")},
    )
    assert resp.status_code == 403


def test_bulk_edit_route_rejects_non_csv(client_steward):
    resp = client_steward.post(
        "/api/v1/datasets/bulk-edit",
        files={"file": ("x.txt", io.BytesIO(b"hi"), "text/plain")},
    )
    assert resp.status_code == 400


def test_export_route_requires_role(client_viewer):
    resp = client_viewer.get("/api/v1/datasets/export.csv")
    assert resp.status_code == 403


def test_export_route_returns_csv(client_steward, real_db):
    ds = _seed_dataset(real_db)
    try:
        resp = client_steward.get("/api/v1/datasets/export.csv")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/csv")
        assert ds.name in resp.text
        # Disposition has filename for download
        assert "attachment" in resp.headers.get("content-disposition", "")
    finally:
        _cleanup(real_db, ds.id)
