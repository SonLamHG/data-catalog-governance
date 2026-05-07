"""Phase 6 tests — CSV connector + upload endpoint.

Coverage:
  - Type inference: int4 / float8 / timestamptz / text
  - count, sample, column_stats, last_modified, primary_key_uniqueness
  - DSN parsing (csv:///path round-trip)
  - Upload endpoint: happy path, file-too-large, non-csv extension, RBAC
"""
from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import SessionLocal, get_db
from app.main import app
from app.models.dataset import Dataset, DatasetColumn
from app.models.dataset_source import DatasetSourceConnection
from app.services.connection_service import csv_dsn_from_path
from app.services.readiness.connectors import csv_file as csv_mod
from app.services.readiness.connectors.csv_file import (
    CSVFileConnector,
    _infer_type,
    _parse_csv_dsn,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_csv(rows: list[str]) -> Path:
    """Write a tmp CSV from string rows. Caller deletes."""
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(rows) + "\n")
    return Path(path)


def _user(role: str = "data_steward", uid: int = 1) -> MagicMock:
    user = MagicMock()
    user.id = uid
    user.is_active = True
    user.full_name = "Test User"
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


# ---------------------------------------------------------------------------
# Type inference
# ---------------------------------------------------------------------------


def test_infer_type_int():
    assert _infer_type(["1", "2", "3"]) == "int4"
    assert _infer_type(["1", "2", ""]) == "int4"  # empties ignored


def test_infer_type_float():
    assert _infer_type(["1.5", "2.0", "3"]) == "float8"


def test_infer_type_datetime():
    assert _infer_type(["2026-01-01", "2026-02-15"]) == "timestamptz"
    assert _infer_type(["2026-01-01T10:00:00", "2026-01-02T11:00:00"]) == "timestamptz"


def test_infer_type_text():
    assert _infer_type(["a", "b", "c"]) == "text"
    assert _infer_type(["1", "2", "x"]) == "text"  # mixed → text


def test_infer_type_empty():
    assert _infer_type([]) == "text"
    assert _infer_type(["", ""]) == "text"


# ---------------------------------------------------------------------------
# DSN parsing
# ---------------------------------------------------------------------------


def test_csv_dsn_round_trip():
    p = _write_csv(["a,b", "1,2"])
    try:
        dsn = csv_dsn_from_path(str(p))
        parsed = _parse_csv_dsn(dsn)
        assert parsed == p.resolve()
    finally:
        p.unlink(missing_ok=True)


def test_csv_dsn_rejects_non_csv_scheme():
    from app.services.readiness.connectors.base import ConnectorError

    with pytest.raises(ConnectorError):
        _parse_csv_dsn("postgres:///x")


# ---------------------------------------------------------------------------
# Connector ops
# ---------------------------------------------------------------------------


@pytest.fixture
def small_csv():
    p = _write_csv(
        [
            "id,email,score,signup_date",
            "1,alice@example.com,9.5,2026-01-01",
            "2,bob@example.com,7.0,2026-01-02",
            "3,carol@example.com,8.2,2026-01-03",
            "4,,5.0,2026-01-04",  # null email
            "5,eve@example.com,,2026-01-05",  # null score
        ]
    )
    yield p
    p.unlink(missing_ok=True)


def test_discover_schema(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    cols = conn.discover_schema("ignored")

    by_name = {c.name: c for c in cols}
    assert by_name["id"].data_type == "int4"
    assert by_name["id"].nullable is False
    assert by_name["email"].data_type == "text"
    assert by_name["email"].nullable is True  # row 4 has empty email
    assert by_name["score"].data_type == "float8"
    assert by_name["score"].nullable is True
    assert by_name["signup_date"].data_type == "timestamptz"
    assert by_name["id"].ordinal_position == 1


def test_count(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    assert conn.count("ignored") == 5  # 5 data rows


def test_sample_full_when_size_exceeds_total(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    result = conn.sample("ignored", 100)
    assert result.total_rows == 5
    assert result.sample_size == 5
    assert result.sampling_strategy == "full"


def test_sample_random_when_capped(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    result = conn.sample("ignored", 2)
    assert result.total_rows == 5
    assert result.sample_size == 2
    assert result.sampling_strategy == "random"


def test_column_stats(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    stats = conn.column_stats("ignored", ["id", "email", "score"])
    assert stats["id"].null_count == 0
    assert stats["id"].non_null_count == 5
    assert stats["id"].distinct_count == 5
    assert stats["email"].null_count == 1
    assert stats["email"].non_null_count == 4
    assert stats["score"].null_count == 1
    assert stats["score"].non_null_count == 4


def test_last_modified(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    last = conn.last_modified("ignored", "signup_date")
    assert last is not None
    assert last.year == 2026 and last.month == 1 and last.day == 5


def test_primary_key_uniqueness_unique(small_csv):
    conn = CSVFileConnector(csv_dsn_from_path(str(small_csv)))
    total, unique = conn.primary_key_uniqueness("ignored", ["id"])
    assert total == 5 and unique == 5


def test_primary_key_uniqueness_with_dupes():
    p = _write_csv(["k,v", "a,1", "a,2", "b,3"])
    try:
        conn = CSVFileConnector(csv_dsn_from_path(str(p)))
        total, unique = conn.primary_key_uniqueness("ignored", ["k"])
        assert total == 3 and unique == 2
    finally:
        p.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_missing_file():
    from app.services.readiness.connectors.base import ConnectorError

    conn = CSVFileConnector("csv:///nonexistent/file.csv")
    with pytest.raises(ConnectorError):
        conn.discover_schema("ignored")


def test_empty_file_no_header():
    p = _write_csv([])  # writes "\n"
    try:
        conn = CSVFileConnector(csv_dsn_from_path(str(p)))
        # _read_header returns [] for an empty file
        assert conn.discover_schema("ignored") == []
    finally:
        p.unlink(missing_ok=True)


def test_bom_handled():
    """Excel exports CSVs with a UTF-8 BOM. We strip it."""
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "wb") as f:
        f.write(b"\xef\xbb\xbfid,name\n1,alice\n")
    try:
        conn = CSVFileConnector(csv_dsn_from_path(path))
        cols = conn.discover_schema("ignored")
        # First column name shouldn't have the BOM prefixed
        assert cols[0].name == "id"
    finally:
        Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Upload endpoint
# ---------------------------------------------------------------------------


@pytest.fixture
def real_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client_steward(real_db, tmp_path, monkeypatch):
    # Point uploads at a tmp dir so each test starts clean
    monkeypatch.setattr(
        "app.core.config.settings.CSV_UPLOAD_DIR", str(tmp_path / "uploads")
    )
    app.dependency_overrides[get_db] = lambda: real_db
    app.dependency_overrides[get_current_user] = lambda: _user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_viewer(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.core.config.settings.CSV_UPLOAD_DIR", str(tmp_path / "uploads")
    )
    db = MagicMock()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: _user("viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def _cleanup_dataset(name: str):
    """Remove rows the upload endpoint created so tests don't pollute DB.

    Phase 8 added auto-fire of readiness + sensitivity on register, so cleanup
    must also wipe assessments + classifications (FK to Dataset is NOT NULL,
    cascade is not set on those relationships).
    """
    db = SessionLocal()
    try:
        ds = db.query(Dataset).filter_by(name=name).first()
        if ds is None:
            return
        from app.models.lineage import LineageEdge
        from app.models.operations import AIJobRun
        from app.models.readiness import ReadinessAssessment
        from app.models.readiness_v2 import (
            ReadinessAssessmentV2,
            ReadinessMeasureResult,
        )
        from app.models.sensitivity import SensitivityClassification
        from app.models.snapshot import ProfilingSnapshot

        db.query(LineageEdge).filter(
            (LineageEdge.target_dataset_id == ds.id)
            | (LineageEdge.source_dataset_id == ds.id)
        ).delete(synchronize_session=False)
        # Children of v2 assessments first
        v2_ids = [
            r.id for r in db.query(ReadinessAssessmentV2.id).filter_by(dataset_id=ds.id).all()
        ]
        if v2_ids:
            db.query(ReadinessMeasureResult).filter(
                ReadinessMeasureResult.assessment_id.in_(v2_ids)
            ).delete(synchronize_session=False)
        db.query(ProfilingSnapshot).filter_by(dataset_id=ds.id).delete()
        db.query(ReadinessAssessmentV2).filter_by(dataset_id=ds.id).delete()
        db.query(ReadinessAssessment).filter_by(dataset_id=ds.id).delete()
        db.query(SensitivityClassification).filter_by(dataset_id=ds.id).delete()
        db.query(DatasetSourceConnection).filter_by(dataset_id=ds.id).delete()
        db.query(DatasetColumn).filter_by(dataset_id=ds.id).delete()
        db.query(AIJobRun).filter_by(dataset_id=ds.id).delete()
        db.delete(ds)
        db.commit()
    finally:
        db.close()


def test_upload_csv_happy_path(client_steward, real_db):
    import uuid as _uuid
    name = f"phase6_upload_test_ds_{_uuid.uuid4().hex[:8]}"
    csv_bytes = b"id,email,score\n1,alice@x.com,9.5\n2,bob@x.com,8.0\n"
    try:
        resp = client_steward.post(
            "/api/v1/datasets/upload-csv",
            files={"file": ("customers.csv", io.BytesIO(csv_bytes), "text/csv")},
            data={"dataset_name": name, "source_system": "DEMO"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["dataset_name"] == name
        assert body["columns_created"] == 3
        assert body["file_size_bytes"] == len(csv_bytes)
        assert os.path.exists(body["stored_path"])

        # Verify catalog wiring
        ds = real_db.query(Dataset).filter_by(name=name).one()
        cols = real_db.query(DatasetColumn).filter_by(dataset_id=ds.id).all()
        col_names = {c.column_name for c in cols}
        assert col_names == {"id", "email", "score"}
        src = real_db.query(DatasetSourceConnection).filter_by(
            dataset_id=ds.id
        ).one()
        assert src.connector_type == "csv"
        assert src.source_table == "customers.csv"
    finally:
        _cleanup_dataset(name)


def test_upload_csv_rejects_non_csv(client_steward):
    resp = client_steward.post(
        "/api/v1/datasets/upload-csv",
        files={"file": ("data.txt", io.BytesIO(b"not csv"), "text/plain")},
        data={"dataset_name": "x", "source_system": "DEMO"},
    )
    assert resp.status_code == 400
    assert ".csv" in resp.json()["detail"]


def test_upload_csv_too_large(client_steward, monkeypatch):
    # Cap to 100 bytes for this test; payload 200 → reject
    monkeypatch.setattr(
        "app.core.config.settings.CSV_UPLOAD_MAX_BYTES", 100
    )
    big = b"a,b\n" + b"1,2\n" * 50  # ~200 bytes
    resp = client_steward.post(
        "/api/v1/datasets/upload-csv",
        files={"file": ("big.csv", io.BytesIO(big), "text/csv")},
        data={"dataset_name": "big_ds", "source_system": "DEMO"},
    )
    assert resp.status_code == 413


def test_upload_csv_requires_role(client_viewer):
    resp = client_viewer.post(
        "/api/v1/datasets/upload-csv",
        files={"file": ("x.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")},
        data={"dataset_name": "x", "source_system": "DEMO"},
    )
    assert resp.status_code == 403
