"""Streaming data-download endpoint — GET /datasets/{id}/data.

Coverage:
  - happy path: viewer with access pulls a CSV-backed dataset, bytes round-trip
  - restricted dataset, viewer with no approved AccessRequest → 403
  - dataset without source connection → 409
  - audit log row is created on successful download
"""
from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.core.database import SessionLocal
from app.main import app
from app.models.access_request import AccessRequest
from app.models.dataset import Dataset, DatasetColumn
from app.models.dataset_source import DatasetSourceConnection
from app.models.governance import AuditLog
from app.models.user import User
from app.services.connection_service import csv_dsn_from_path


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def viewer_user(db):
    """A real persisted user so audit FK to users succeeds."""
    import uuid

    u = User(
        email=f"viewer-{uuid.uuid4().hex[:8]}@test.local",
        full_name="Test Viewer",
        is_active=True,
    )
    db.add(u)
    db.commit()
    yield u
    db.query(AuditLog).filter_by(actor_id=u.id).delete()
    db.delete(u)
    db.commit()


def _user(real_user: User, role: str = "viewer") -> MagicMock:
    user = MagicMock()
    user.id = real_user.id
    user.is_active = True
    user.full_name = real_user.full_name
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


@pytest.fixture
def csv_dataset(db, tmp_path):
    """Create a Dataset + columns + CSV connection. Cleans up after."""
    csv_path = tmp_path / "fixture.csv"
    csv_path.write_text("id,name\n1,alice\n2,bob\n", encoding="utf-8")

    import uuid

    slug = f"data-dl-{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=slug,
        slug=slug,
        source_system="TEST",
        sensitivity_level="internal",  # viewer-accessible
        status="active",
    )
    db.add(ds)
    db.flush()
    db.add_all([
        DatasetColumn(dataset_id=ds.id, column_name="id", data_type="int4", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="name", data_type="text", nullable=False),
    ])
    db.add(DatasetSourceConnection(
        dataset_id=ds.id,
        connector_type="csv",
        dsn=csv_dsn_from_path(str(csv_path)),
        source_table=csv_path.name,
    ))
    db.commit()

    yield ds

    # Cleanup
    db.query(AuditLog).filter_by(entity_type="dataset", entity_id=ds.id).delete()
    db.query(DatasetSourceConnection).filter_by(dataset_id=ds.id).delete()
    db.query(DatasetColumn).filter_by(dataset_id=ds.id).delete()
    db.delete(ds)
    db.commit()


@pytest.fixture
def client_viewer(db, viewer_user):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: _user(viewer_user, "viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def test_download_happy_path(client_viewer, csv_dataset, db):
    resp = client_viewer.get(f"/api/v1/datasets/{csv_dataset.id}/data")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    # Stream is BOM-prefixed for Excel-on-Windows UTF-8 compatibility.
    text = resp.text.lstrip("\ufeff")
    body = text.strip().splitlines()
    assert body[0] == "id,name"
    assert set(body[1:]) == {"1,alice", "2,bob"}

    # Audit row exists
    audit = (
        db.query(AuditLog)
        .filter_by(entity_type="dataset", entity_id=csv_dataset.id, action="download_data")
        .first()
    )
    assert audit is not None
    assert audit.payload_json["format"] == "csv"
    assert audit.payload_json["source"] == "csv"


def test_download_blocked_when_restricted_without_approval(client_viewer, csv_dataset, db):
    csv_dataset.sensitivity_level = "restricted"
    db.commit()

    resp = client_viewer.get(f"/api/v1/datasets/{csv_dataset.id}/data")
    assert resp.status_code == 403


def test_download_allowed_when_restricted_with_approval(client_viewer, csv_dataset, viewer_user, db):
    csv_dataset.sensitivity_level = "confidential"
    db.add(AccessRequest(
        dataset_id=csv_dataset.id,
        requester_id=viewer_user.id,
        reason="test",
        intended_use="test",
        urgency="medium",
        status="approved",
    ))
    db.commit()

    try:
        resp = client_viewer.get(f"/api/v1/datasets/{csv_dataset.id}/data")
        assert resp.status_code == 200, resp.text
        assert "alice" in resp.text
    finally:
        db.query(AccessRequest).filter_by(dataset_id=csv_dataset.id, requester_id=viewer_user.id).delete()
        db.commit()


def test_download_404_when_dataset_missing(client_viewer):
    resp = client_viewer.get("/api/v1/datasets/999999999/data")
    assert resp.status_code == 404


def test_download_409_when_no_source_connection(client_viewer, db):
    import uuid

    slug = f"data-dl-nosrc-{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=slug,
        slug=slug,
        source_system="TEST",
        sensitivity_level="internal",
        status="active",
    )
    db.add(ds)
    db.flush()
    db.add(DatasetColumn(
        dataset_id=ds.id, column_name="x", data_type="int4", nullable=False,
    ))
    db.commit()

    try:
        resp = client_viewer.get(f"/api/v1/datasets/{ds.id}/data")
        assert resp.status_code == 409
        assert "source connection" in resp.json()["detail"]
    finally:
        db.query(DatasetColumn).filter_by(dataset_id=ds.id).delete()
        db.delete(ds)
        db.commit()
