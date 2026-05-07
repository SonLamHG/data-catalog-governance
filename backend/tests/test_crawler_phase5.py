"""Phase 5 scheduled crawler tests.

Covers:
  - crawl_connection_task records job + counts on success
  - drift detection: differences in source vs catalog show non-zero counts
  - missing connection returns graceful status
  - connector failure marks job failed
  - crawl_all_active_task dispatches per active connection only
  - health_check_all_task summarises by status
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from app.core import secrets as secret_store
from app.core.database import SessionLocal
from app.core.secrets import LocalSecretStore, _reset_registry_for_tests, set_active_store
from app.models.dataset import Dataset, DatasetColumn
from app.models.dataset_source import DatasetSourceConnection
from app.models.operations import AIJobRun
from app.services.readiness.connectors.base import (
    DiscoveredColumn,
    SampleResult,
    _CONNECTOR_REGISTRY,
    register_connector,
)
from app.workers.tasks import (
    crawl_all_active_task,
    crawl_connection_task,
    health_check_all_task,
)


# ---------------------------------------------------------------------------
# Stub connector that lets each test control the schema it returns
# ---------------------------------------------------------------------------


_STUB_RETURNS: dict = {}

# DB CHECK constraint locks connector_type to a known set (postgres|snowflake|
# bigquery|s3|none). Tests register the stub under `postgres`, replacing the
# real PostgresConnector for the duration of the test, then restore.


@pytest.fixture
def stub_crawler_connector():
    # Ensure the real PostgresConnector module is loaded BEFORE we swap it out;
    # otherwise its module-level @register_connector call later would trip the
    # duplicate-registration guard when connection_service is first imported.
    from app.services.readiness.connectors import postgres as _pg_mod  # noqa: F401

    original = _CONNECTOR_REGISTRY.get("postgres")
    if original is not None:
        del _CONNECTOR_REGISTRY["postgres"]

    @register_connector("postgres")
    class _Stub:
        connector_type = "postgres"

        def __init__(self, dsn): pass
        def discover_schema(self, t):
            return _STUB_RETURNS.get("schema", [])
        def count(self, t):
            return _STUB_RETURNS.get("count", 0)
        def sample(self, t, s, *, order_by=None):
            return SampleResult(rows=[], total_rows=0, sample_size=0, sampling_strategy="full")
        def column_stats(self, t, c): return {}
        def last_modified(self, t, c): return None
        def primary_key_uniqueness(self, t, p): return (0, 0)
        def close(self): pass

    yield
    _CONNECTOR_REGISTRY.pop("postgres", None)
    if original is not None:
        _CONNECTOR_REGISTRY["postgres"] = original
    _STUB_RETURNS.clear()


@pytest.fixture
def secret_store_local():
    _reset_registry_for_tests()
    set_active_store(LocalSecretStore())
    yield
    _reset_registry_for_tests()


@pytest.fixture
def fresh_dataset_and_connection(secret_store_local):
    """Create a throwaway dataset + connection. Cleans up after the test."""
    db = SessionLocal()
    created_ids = {"dataset_id": None, "conn_id": None, "column_ids": [], "job_ids": []}
    try:
        ds = Dataset(
            name="phase5_test_ds",
            slug="phase5-test-ds",
            description="phase 5 test",
            source_system="TEST",
            status="active",
        )
        db.add(ds)
        db.flush()
        created_ids["dataset_id"] = ds.id

        # Pre-existing column so we can detect drift
        col = DatasetColumn(
            dataset_id=ds.id,
            column_name="id",
            data_type="int4",
            nullable=False,
        )
        db.add(col)
        db.flush()
        created_ids["column_ids"].append(col.id)

        conn = DatasetSourceConnection(
            dataset_id=ds.id,
            connector_type="postgres",
            dsn=None,
            dsn_ref=secret_store.put_secret("stub://x"),
            source_table="public.t",
            active=True,
        )
        db.add(conn)
        db.commit()
        db.refresh(conn)
        created_ids["conn_id"] = conn.id

        yield {
            "db": db,
            "dataset_id": ds.id,
            "connection_id": conn.id,
            "ids": created_ids,
        }
    finally:
        # Best-effort cleanup. Tests sometimes commit through their own session
        # so re-query before delete.
        cleanup = SessionLocal()
        try:
            if created_ids["job_ids"]:
                cleanup.query(AIJobRun).filter(
                    AIJobRun.id.in_(created_ids["job_ids"])
                ).delete(synchronize_session=False)
            # delete any auto-spawned jobs for this dataset created during the test
            if created_ids["dataset_id"]:
                cleanup.query(AIJobRun).filter_by(
                    dataset_id=created_ids["dataset_id"]
                ).delete(synchronize_session=False)
            if created_ids["conn_id"]:
                cleanup.query(DatasetSourceConnection).filter_by(
                    id=created_ids["conn_id"]
                ).delete(synchronize_session=False)
            if created_ids["dataset_id"]:
                cleanup.query(DatasetColumn).filter_by(
                    dataset_id=created_ids["dataset_id"]
                ).delete(synchronize_session=False)
                cleanup.query(Dataset).filter_by(
                    id=created_ids["dataset_id"]
                ).delete(synchronize_session=False)
            cleanup.commit()
        finally:
            cleanup.close()
            db.close()


# ---------------------------------------------------------------------------
# crawl_connection_task
# ---------------------------------------------------------------------------


def test_crawl_records_job_and_no_drift(stub_crawler_connector, fresh_dataset_and_connection):
    """Source returns same schema as catalog → all counts zero, drift=False."""
    fixt = fresh_dataset_and_connection
    _STUB_RETURNS["schema"] = [
        DiscoveredColumn(name="id", data_type="int4", nullable=False, ordinal_position=1),
    ]
    _STUB_RETURNS["count"] = 0

    result = crawl_connection_task.apply(
        kwargs={"connection_id": fixt["connection_id"]}
    ).get()

    assert result["status"] == "completed"
    assert result["drift_detected"] is False
    assert result["columns_added"] == 0
    assert result["columns_removed"] == 0

    # Job row written
    db = SessionLocal()
    try:
        jobs = (
            db.query(AIJobRun)
            .filter_by(dataset_id=fixt["dataset_id"], job_type="connection_crawl")
            .all()
        )
        assert len(jobs) >= 1
        latest = max(jobs, key=lambda j: j.id)
        assert latest.status == "completed"
        assert latest.result_json is not None
        assert latest.result_json["drift_detected"] is False
    finally:
        db.close()


def test_crawl_detects_drift(stub_crawler_connector, fresh_dataset_and_connection):
    """Source has new column not in catalog → drift_detected=True, columns_added=1."""
    fixt = fresh_dataset_and_connection
    _STUB_RETURNS["schema"] = [
        DiscoveredColumn(name="id", data_type="int4", nullable=False, ordinal_position=1),
        DiscoveredColumn(name="email", data_type="text", nullable=True, ordinal_position=2),
        # Pre-existing "id" column will not match nullable change since same;
        # type_changed if we change it:
    ]

    result = crawl_connection_task.apply(
        kwargs={"connection_id": fixt["connection_id"]}
    ).get()

    assert result["status"] == "completed"
    assert result["drift_detected"] is True
    assert result["columns_added"] == 1


def test_crawl_missing_connection_returns_gracefully():
    result = crawl_connection_task.apply(
        kwargs={"connection_id": 9_999_999}
    ).get()
    assert result["status"] == "missing"


def test_crawl_connector_unreachable_marks_failed(
    stub_crawler_connector, fresh_dataset_and_connection
):
    """ConnectorError from resync → job marked failed, not raised to caller."""
    fixt = fresh_dataset_and_connection
    # Empty schema → resync_schema raises ConnectorError("No columns discovered...")
    _STUB_RETURNS["schema"] = []

    result = crawl_connection_task.apply(
        kwargs={"connection_id": fixt["connection_id"]}
    ).get()

    assert result["status"] == "failed"
    assert "error" in result

    db = SessionLocal()
    try:
        jobs = (
            db.query(AIJobRun)
            .filter_by(dataset_id=fixt["dataset_id"], job_type="connection_crawl")
            .all()
        )
        latest = max(jobs, key=lambda j: j.id)
        assert latest.status == "failed"
        assert "error" in latest.result_json
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Scheduler fan-outs
# ---------------------------------------------------------------------------


def test_crawl_all_active_dispatches_active_only(
    stub_crawler_connector, fresh_dataset_and_connection
):
    """Active connections get dispatched; inactive ones are skipped.

    Eager mode runs the inner crawl_connection_task body for each, so the
    return shape includes all dispatched IDs.
    """
    fixt = fresh_dataset_and_connection
    _STUB_RETURNS["schema"] = [
        DiscoveredColumn(name="id", data_type="int4", nullable=False, ordinal_position=1),
    ]

    # Add an inactive connection to confirm filtering
    db = SessionLocal()
    inactive_conn_id = None
    inactive_ds_id = None
    try:
        ds2 = Dataset(
            name="phase5_inactive_ds",
            slug="phase5-inactive-ds",
            source_system="TEST",
            status="active",
        )
        db.add(ds2)
        db.flush()
        inactive_ds_id = ds2.id
        conn2 = DatasetSourceConnection(
            dataset_id=ds2.id,
            connector_type="postgres",
            dsn_ref=secret_store.put_secret("stub://inactive"),
            source_table="t",
            active=False,
        )
        db.add(conn2)
        db.commit()
        inactive_conn_id = conn2.id

        result = crawl_all_active_task.apply().get()
        assert fixt["connection_id"] in result["connection_ids"]
        assert inactive_conn_id not in result["connection_ids"]
    finally:
        # Cleanup the extra rows we created
        db.query(AIJobRun).filter_by(dataset_id=inactive_ds_id).delete(
            synchronize_session=False
        )
        db.query(DatasetSourceConnection).filter_by(id=inactive_conn_id).delete()
        db.query(Dataset).filter_by(id=inactive_ds_id).delete()
        db.commit()
        db.close()


def test_health_check_all_summarises_by_status(
    stub_crawler_connector, fresh_dataset_and_connection
):
    """count() returns 0 → status=ok. Verify summary buckets exist."""
    fixt = fresh_dataset_and_connection
    _STUB_RETURNS["count"] = 5

    result = health_check_all_task.apply().get()

    assert "checked" in result
    assert "by_status" in result
    assert result["checked"] >= 1
    # Our stub connection should have been probed and bucketed under 'ok'
    assert result["by_status"]["ok"] >= 1
