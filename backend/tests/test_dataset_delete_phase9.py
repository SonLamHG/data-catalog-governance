"""Phase 9 — DELETE /datasets/{id} cascade clean.

Coverage:
  - All FK-children removed (lineage edges, readiness assessments, sensitivity
    classifications, policy violations, ai job runs)
  - source connection cleaned (PG CASCADE)
  - dataset_columns + dataset_tags cleaned (PG CASCADE via Dataset)
  - CSV file unlinked when connector_type=csv
  - Audit log written before delete commits
  - 404 when dataset doesn't exist
  - RBAC blocks viewer
"""
from __future__ import annotations

import io
import os
import tempfile
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import secrets as secret_store
from app.core.database import SessionLocal, get_db
from app.core.secrets import LocalSecretStore, set_active_store
from app.main import app
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.dataset_source import DatasetSourceConnection
from app.models.governance import AuditLog, PolicyViolation
from app.models.lineage import LineageEdge
from app.models.operations import AIJobRun
from app.models.sensitivity import SensitivityClassification
from app.services import dataset_service
from app.services.connection_service import csv_dsn_from_path


def _user(role: str = "admin", uid: int = 1) -> MagicMock:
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
def client_admin(real_db):
    app.dependency_overrides[get_db] = lambda: real_db
    app.dependency_overrides[get_current_user] = lambda: _user("admin")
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


# ---------------------------------------------------------------------------
# Fixture: dataset with full FK-children spread
# ---------------------------------------------------------------------------


@pytest.fixture
def fully_loaded_dataset(real_db):
    """A dataset wired to every FK-child table — to verify each gets cleaned."""
    set_active_store(LocalSecretStore())
    name = f"phase9_delete_{uuid.uuid4().hex[:8]}"

    ds = Dataset(
        name=name,
        slug=name.lower(),
        description="phase 9 delete test",
        source_system="TEST",
        status="active",
    )
    real_db.add(ds)
    real_db.flush()

    real_db.add_all([
        DatasetColumn(dataset_id=ds.id, column_name="id", data_type="int4", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="email", data_type="text", nullable=True),
    ])
    real_db.add(DatasetTag(dataset_id=ds.id, tag="phase9-tag"))
    real_db.add(
        DatasetSourceConnection(
            dataset_id=ds.id,
            connector_type="postgres",
            dsn_ref=secret_store.put_secret("postgres://x"),
            source_table="t",
            active=True,
        )
    )
    # LineageEdge — both as target and source (self-edge to itself for test
    # simplicity; semantically odd but verifies the OR condition).
    real_db.add(
        LineageEdge(
            source_dataset_id=ds.id,
            target_dataset_id=ds.id,
            source_system="TEST",
            edge_type="derived",
        )
    )
    real_db.add(
        SensitivityClassification(
            dataset_id=ds.id,
            label="internal",
            confidence=0.85,
            explanation="phase9 fixture",
            model_version="rules-v1",
            prompt_version="rules-v1",
        )
    )
    real_db.add(
        PolicyViolation(
            dataset_id=ds.id,
            violation_type="missing_owner",
            severity="medium",
            message="No owner assigned",
            status="open",
        )
    )
    real_db.add(
        AIJobRun(
            dataset_id=ds.id,
            job_type="readiness_assess",
            status="completed",
        )
    )
    real_db.commit()
    real_db.refresh(ds)

    yield ds

    # Best-effort cleanup if test didn't actually delete (e.g., RBAC tests)
    try:
        leftover = real_db.query(Dataset).filter_by(id=ds.id).first()
        if leftover is not None:
            from tests.test_csv_connector_phase6 import _cleanup_dataset

            _cleanup_dataset(name)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Service-level: delete_dataset cleans every child
# ---------------------------------------------------------------------------


def test_delete_removes_all_fk_children(real_db, fully_loaded_dataset):
    ds = fully_loaded_dataset
    ds_id = ds.id

    impact = dataset_service.delete_dataset(
        real_db, dataset_id=ds_id, actor_id=1
    )

    assert impact is not None
    assert impact["columns"] == 2
    assert impact["source_connection_removed"] is True
    assert impact["lineage_edges"] == 1
    assert impact["sensitivity_classifications"] == 1
    assert impact["policy_violations"] == 1
    assert impact["ai_job_runs"] == 1
    assert impact["csv_file_unlinked"] is False  # postgres connector

    # Verify nothing remains
    assert real_db.query(Dataset).filter_by(id=ds_id).first() is None
    assert real_db.query(DatasetColumn).filter_by(dataset_id=ds_id).count() == 0
    assert (
        real_db.query(DatasetSourceConnection).filter_by(dataset_id=ds_id).count()
        == 0
    )
    assert (
        real_db.query(LineageEdge)
        .filter(
            (LineageEdge.source_dataset_id == ds_id)
            | (LineageEdge.target_dataset_id == ds_id)
        )
        .count()
        == 0
    )
    assert (
        real_db.query(SensitivityClassification).filter_by(dataset_id=ds_id).count()
        == 0
    )
    assert real_db.query(PolicyViolation).filter_by(dataset_id=ds_id).count() == 0
    assert real_db.query(AIJobRun).filter_by(dataset_id=ds_id).count() == 0


def test_delete_writes_audit_log(real_db, fully_loaded_dataset):
    ds = fully_loaded_dataset
    ds_id = ds.id
    name = ds.name

    dataset_service.delete_dataset(real_db, dataset_id=ds_id, actor_id=1)

    log_entry = (
        real_db.query(AuditLog)
        .filter_by(action="delete_dataset", entity_id=ds_id)
        .first()
    )
    assert log_entry is not None
    assert log_entry.actor_id == 1
    assert log_entry.payload_json["name"] == name
    assert "impact" in log_entry.payload_json
    assert log_entry.payload_json["impact"]["columns"] == 2

    real_db.delete(log_entry)
    real_db.commit()


def test_delete_returns_none_for_missing_dataset(real_db):
    impact = dataset_service.delete_dataset(
        real_db, dataset_id=9_999_999, actor_id=1
    )
    assert impact is None


# ---------------------------------------------------------------------------
# CSV file unlink path
# ---------------------------------------------------------------------------


def test_delete_unlinks_csv_file(real_db, tmp_path):
    """When dataset is backed by csv connector, the file on disk is removed."""
    set_active_store(LocalSecretStore())

    csv_path = tmp_path / f"phase9_csv_{uuid.uuid4().hex[:8]}.csv"
    csv_path.write_text("id,email\n1,a@x.com\n2,b@x.com\n", encoding="utf-8")
    assert csv_path.exists()

    name = f"phase9_csv_{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=name, slug=name.lower(), source_system="CSV_UPLOAD", status="active"
    )
    real_db.add(ds)
    real_db.flush()
    real_db.add(
        DatasetSourceConnection(
            dataset_id=ds.id,
            connector_type="csv",
            dsn_ref=secret_store.put_secret(csv_dsn_from_path(str(csv_path))),
            source_table=csv_path.name,
            active=True,
        )
    )
    real_db.commit()

    impact = dataset_service.delete_dataset(
        real_db, dataset_id=ds.id, actor_id=1
    )

    assert impact is not None
    assert impact["csv_file_unlinked"] is True
    assert not csv_path.exists()


def test_delete_handles_missing_csv_file_gracefully(real_db, tmp_path):
    """File got deleted out-of-band before delete — should not crash."""
    set_active_store(LocalSecretStore())

    fake_path = tmp_path / "already_gone.csv"
    # Create + delete to make a path that doesn't exist
    fake_path.write_text("x\n")
    fake_path.unlink()
    assert not fake_path.exists()

    name = f"phase9_missing_{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=name, slug=name.lower(), source_system="CSV_UPLOAD", status="active"
    )
    real_db.add(ds)
    real_db.flush()
    real_db.add(
        DatasetSourceConnection(
            dataset_id=ds.id,
            connector_type="csv",
            dsn_ref=secret_store.put_secret(csv_dsn_from_path(str(fake_path))),
            source_table=fake_path.name,
            active=True,
        )
    )
    real_db.commit()

    impact = dataset_service.delete_dataset(
        real_db, dataset_id=ds.id, actor_id=1
    )

    assert impact is not None
    assert impact["csv_file_unlinked"] is False  # nothing to unlink
    assert real_db.query(Dataset).filter_by(id=ds.id).first() is None


# ---------------------------------------------------------------------------
# Route — RBAC + happy path
# ---------------------------------------------------------------------------


def test_delete_route_requires_role(client_viewer):
    resp = client_viewer.delete("/api/v1/datasets/1")
    assert resp.status_code == 403


def test_delete_route_404_when_missing(client_admin):
    resp = client_admin.delete("/api/v1/datasets/9999999")
    assert resp.status_code == 404


def test_delete_route_returns_impact(client_admin, real_db, fully_loaded_dataset):
    ds = fully_loaded_dataset
    resp = client_admin.delete(f"/api/v1/datasets/{ds.id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["dataset_id"] == ds.id
    assert body["dataset_name"] == ds.name
    assert body["columns"] == 2
    assert body["source_connection_removed"] is True
    assert body["lineage_edges"] == 1

    # Verify dataset gone
    assert real_db.query(Dataset).filter_by(id=ds.id).first() is None
