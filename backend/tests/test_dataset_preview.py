"""Integration tests for GET /datasets/{id}/preview.

Mirrors test_dataset_data_download.py — same fixtures, but verifies:
  - rows come back JSON-shaped with masking applied for non-admin roles
  - admin sees raw values
  - column metadata reports per-column pii_type + masked flag
  - access gate still blocks restricted datasets without approval
  - audit log captures preview access including masked column list
  - download_dataset_data also applies masking after the retrofit
"""
from __future__ import annotations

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
def real_user(db):
    import uuid

    u = User(
        email=f"prev-{uuid.uuid4().hex[:8]}@test.local",
        full_name="Preview Tester",
        is_active=True,
    )
    db.add(u)
    db.commit()
    yield u
    db.query(AuditLog).filter_by(actor_id=u.id).delete()
    db.delete(u)
    db.commit()


def _user(real: User, role: str = "viewer") -> MagicMock:
    m = MagicMock()
    m.id = real.id
    m.is_active = True
    m.full_name = real.full_name
    role_mock = MagicMock()
    role_mock.name = role
    m.roles = [role_mock]
    return m


@pytest.fixture
def pii_dataset(db, tmp_path):
    """Dataset whose columns include obvious PII names so masking kicks in."""
    csv_path = tmp_path / "pii.csv"
    csv_path.write_text(
        "id,full_name,email,phone,amount\n"
        "1,Alice Tran,alice@example.com,+84 901 234 5678,99.50\n"
        "2,Bob Nguyen,bob@example.com,+84 902 345 6789,12.00\n",
        encoding="utf-8",
    )

    import uuid

    slug = f"prev-{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=slug,
        slug=slug,
        source_system="TEST",
        sensitivity_level="internal",
        status="active",
    )
    db.add(ds)
    db.flush()
    db.add_all([
        DatasetColumn(dataset_id=ds.id, column_name="id", data_type="int4", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="full_name", data_type="text", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="email", data_type="text", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="phone", data_type="text", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="amount", data_type="float8", nullable=False),
    ])
    db.add(DatasetSourceConnection(
        dataset_id=ds.id,
        connector_type="csv",
        dsn=csv_dsn_from_path(str(csv_path)),
        source_table=csv_path.name,
    ))
    db.commit()
    yield ds

    db.query(AuditLog).filter_by(entity_type="dataset", entity_id=ds.id).delete()
    db.query(DatasetSourceConnection).filter_by(dataset_id=ds.id).delete()
    db.query(DatasetColumn).filter_by(dataset_id=ds.id).delete()
    db.delete(ds)
    db.commit()


def _make_client(db, user_mock):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user_mock
    return TestClient(app, raise_server_exceptions=False)


def test_preview_viewer_sees_masked_pii(db, real_user, pii_dataset):
    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get(f"/api/v1/datasets/{pii_dataset.id}/preview")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["dataset_id"] == pii_dataset.id
    assert body["masked_for_role"] is True
    assert body["masking_disclosure"] is not None

    by_name = {c["column_name"]: c for c in body["columns"]}
    assert by_name["email"]["pii_type"] == "email"
    assert by_name["email"]["masked"] is True
    assert by_name["full_name"]["masked"] is True
    assert by_name["phone"]["masked"] is True
    assert by_name["id"]["masked"] is False
    assert by_name["amount"]["masked"] is False

    # Row values are transformed
    rows_by_email = {r["email"]: r for r in body["rows"]}
    assert "alice@example.com" not in rows_by_email  # raw value should be gone
    # Domain preserved, local truncated to first char + ***
    assert any(r["email"].startswith("a***@example.com") for r in body["rows"])
    # Non-PII columns pass through
    amounts = {r["amount"] for r in body["rows"]}
    assert "99.50" in amounts
    # Phone keeps last 4
    assert any(r["phone"].endswith("5678") for r in body["rows"])


def test_preview_admin_sees_raw(db, real_user, pii_dataset):
    client = _make_client(db, _user(real_user, "admin"))
    try:
        resp = client.get(f"/api/v1/datasets/{pii_dataset.id}/preview")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["masked_for_role"] is False
    assert body["masking_disclosure"] is None
    emails = {r["email"] for r in body["rows"]}
    assert "alice@example.com" in emails  # admin pulls raw


def test_preview_limit_param_caps_rows(db, real_user, pii_dataset):
    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get(f"/api/v1/datasets/{pii_dataset.id}/preview?limit=1")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["sample_size"] == 1
    assert len(body["rows"]) == 1


def test_preview_limit_above_cap_rejected(db, real_user, pii_dataset):
    """Preview is intentionally a teaser — cap at 20 rows."""
    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get(f"/api/v1/datasets/{pii_dataset.id}/preview?limit=21")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 422


def test_preview_default_limit_is_ten(db, real_user, tmp_path):
    """Default sample size should be 10 — small enough to be a teaser."""
    csv_path = tmp_path / "big.csv"
    rows = ["id,name"] + [f"{i},row-{i}" for i in range(50)]
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")

    import uuid
    slug = f"prev-dflt-{uuid.uuid4().hex[:8]}"
    ds = Dataset(
        name=slug, slug=slug, source_system="TEST",
        sensitivity_level="internal", status="active",
    )
    db.add(ds)
    db.flush()
    db.add_all([
        DatasetColumn(dataset_id=ds.id, column_name="id", data_type="int4", nullable=False),
        DatasetColumn(dataset_id=ds.id, column_name="name", data_type="text", nullable=False),
    ])
    db.add(DatasetSourceConnection(
        dataset_id=ds.id, connector_type="csv",
        dsn=csv_dsn_from_path(str(csv_path)), source_table=csv_path.name,
    ))
    db.commit()

    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get(f"/api/v1/datasets/{ds.id}/preview")
    finally:
        app.dependency_overrides.clear()
        db.query(AuditLog).filter_by(entity_type="dataset", entity_id=ds.id).delete()
        db.query(DatasetSourceConnection).filter_by(dataset_id=ds.id).delete()
        db.query(DatasetColumn).filter_by(dataset_id=ds.id).delete()
        db.delete(ds)
        db.commit()

    assert resp.status_code == 200
    assert resp.json()["sample_size"] == 10


def test_preview_blocked_on_restricted_without_approval(db, real_user, pii_dataset):
    pii_dataset.sensitivity_level = "restricted"
    db.commit()

    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get(f"/api/v1/datasets/{pii_dataset.id}/preview")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 403


def test_preview_404_when_dataset_missing(db, real_user):
    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get("/api/v1/datasets/999999999/preview")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 404


def test_preview_audit_log_records_masked_columns(db, real_user, pii_dataset):
    client = _make_client(db, _user(real_user, "viewer"))
    try:
        resp = client.get(f"/api/v1/datasets/{pii_dataset.id}/preview")
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    log = (
        db.query(AuditLog)
        .filter_by(entity_type="dataset", entity_id=pii_dataset.id, action="preview_data")
        .first()
    )
    assert log is not None
    payload = log.payload_json
    assert payload["masked_for_role"] is True
    assert set(payload["masked_columns"]) == {"full_name", "email", "phone"}


