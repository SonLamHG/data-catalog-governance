"""Tests for dataset routes.

Endpoints covered:
  GET    /datasets
  GET    /datasets/{id}
  DELETE /datasets/{id}
  PATCH  /datasets/{id}
  GET    /datasets/export.csv
  POST   /datasets/{id}/enrich
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.api.deps import get_current_user
from app.core.database import get_db


def _make_user(role: str = "admin") -> MagicMock:
    user = MagicMock()
    user.id = 1
    user.is_active = True
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


def _make_ds_mock(id: int = 1) -> MagicMock:
    """Minimal mock Dataset compatible with _build_detail."""
    ds = MagicMock()
    ds.id = id
    ds.name = "test_dataset"
    ds.slug = "test-dataset"
    ds.description = "A test dataset"
    ds.business_description = None
    ds.source_system = "WAREHOUSE"
    ds.owner = None
    ds.sensitivity_level = "public"
    ds.readiness_level = "findable"
    ds.readiness_score = 60.0
    ds.status = "active"
    ds.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    ds.updated_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    ds.last_scanned_at = None
    ds.last_reviewed_at = None
    # Empty relationships — ensures _build_detail skips optional sections
    ds.sensitivity_classifications = []
    ds.readiness_assessments = []
    ds.enrichment = None
    ds.columns = []
    ds.tags = []
    ds.lineage_as_target = []
    ds.lineage_as_source = []
    return ds


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.commit = MagicMock()
    db.rollback = MagicMock()
    db.refresh = MagicMock()
    return db


@pytest.fixture
def client(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user("admin")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_viewer(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user("viewer")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_steward(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: _make_user("data_steward")
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /api/v1/datasets
# ---------------------------------------------------------------------------


class TestListDatasets:
    def test_list_empty(self, client: TestClient):
        with patch(
            "app.api.routes.datasets.dataset_repo.get_datasets_paginated",
            return_value=([], 0),
        ):
            resp = client.get("/api/v1/datasets")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []
        assert body["page"] == 1

    def test_list_public_no_auth(self, mock_db: MagicMock):
        app.dependency_overrides[get_db] = lambda: mock_db
        with patch(
            "app.api.routes.datasets.dataset_repo.get_datasets_paginated",
            return_value=([], 0),
        ):
            with TestClient(app, raise_server_exceptions=False) as c:
                resp = c.get("/api/v1/datasets")
        app.dependency_overrides.pop(get_db, None)

        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# GET /api/v1/datasets/{dataset_id}
# ---------------------------------------------------------------------------


class TestGetDataset:
    def test_get_success(self, client: TestClient):
        ds = _make_ds_mock()

        with patch("app.api.routes.datasets.dataset_repo.get_dataset_detail", return_value=ds), \
             patch("app.api.routes.datasets.check_dataset_access", return_value=None):
            resp = client.get("/api/v1/datasets/1")

        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == 1
        assert body["name"] == "test_dataset"
        assert body["columns"] == []

    def test_get_not_found_returns_404(self, client: TestClient):
        with patch("app.api.routes.datasets.dataset_repo.get_dataset_detail", return_value=None):
            resp = client.get("/api/v1/datasets/999")

        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()

    def test_get_access_denied_returns_partial(self, client_viewer: TestClient):
        ds = _make_ds_mock()

        with patch("app.api.routes.datasets.dataset_repo.get_dataset_detail", return_value=ds), \
             patch(
                 "app.api.routes.datasets.check_dataset_access",
                 side_effect=HTTPException(status_code=403, detail="Access denied"),
             ):
            resp = client_viewer.get("/api/v1/datasets/1")

        # Route catches 403 and returns partial detail instead
        assert resp.status_code == 200
        body = resp.json()
        assert body["access_denied"] is True
        assert body["columns"] == []


# ---------------------------------------------------------------------------
# DELETE /api/v1/datasets/{dataset_id}
# ---------------------------------------------------------------------------


class TestDeleteDataset:
    _IMPACT = {
        "columns": 5,
        "source_connection_removed": True,
        "lineage_edges": 2,
        "column_lineage_edges": 0,
        "readiness_assessments": 1,
        "sensitivity_classifications": 1,
        "policy_violations": 0,
        "ai_job_runs": 3,
        "csv_file_unlinked": False,
    }

    def test_delete_success(self, client: TestClient, mock_db: MagicMock):
        ds = MagicMock()
        ds.name = "test_dataset"
        mock_db.get.return_value = ds

        with patch("app.api.routes.datasets.dataset_service.delete_dataset", return_value=self._IMPACT):
            resp = client.delete("/api/v1/datasets/1")

        assert resp.status_code == 200
        body = resp.json()
        assert body["dataset_id"] == 1
        assert body["dataset_name"] == "test_dataset"
        assert body["columns"] == 5

    def test_delete_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = None

        resp = client.delete("/api/v1/datasets/999")

        assert resp.status_code == 404

    def test_delete_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.delete("/api/v1/datasets/1")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /api/v1/datasets/{dataset_id}
# ---------------------------------------------------------------------------


class TestPatchDataset:
    def test_patch_success(self, client: TestClient, mock_db: MagicMock):
        ds_mock = MagicMock()
        ds_mock.id = 1
        ds_mock.tags = []
        mock_db.get.return_value = ds_mock

        ds_full = _make_ds_mock()
        with patch("app.api.routes.datasets.dataset_repo.get_dataset_detail", return_value=ds_full), \
             patch("app.api.routes.datasets.check_dataset_access", return_value=None):
            resp = client.patch("/api/v1/datasets/1", json={"description": "Updated description"})

        assert resp.status_code == 200
        mock_db.commit.assert_called_once()

    def test_patch_not_found_returns_404(self, client: TestClient, mock_db: MagicMock):
        mock_db.get.return_value = None

        resp = client.patch("/api/v1/datasets/999", json={"description": "x"})

        assert resp.status_code == 404

    def test_patch_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.patch("/api/v1/datasets/1", json={"description": "x"})
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/datasets/export.csv
# ---------------------------------------------------------------------------


class TestExportDatasets:
    def test_export_success(self, client_steward: TestClient):
        csv_payload = b"name,description\ntest_dataset,A test\n"

        with patch("app.api.routes.datasets.catalog_service.export_datasets_csv", return_value=csv_payload):
            resp = client_steward.get("/api/v1/datasets/export.csv")

        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]
        assert b"test_dataset" in resp.content

    def test_export_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.get("/api/v1/datasets/export.csv")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /api/v1/datasets/{dataset_id}/enrich
# ---------------------------------------------------------------------------


class TestEnrichDataset:
    def test_enrich_success(self, client: TestClient, mock_db: MagicMock):
        ds = _make_ds_mock()
        ds_refreshed = _make_ds_mock()

        enrichment_result = {
            "enrichment": {
                "business_description": "E-commerce order data",
                "tags": ["orders", "ecommerce"],
                "suggested_owner_team": "commerce-ops",
                "use_case_summary": "Track sales",
            }
        }
        # No existing enrichment
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch("app.api.routes.datasets.dataset_repo.get_dataset_detail", side_effect=[ds, ds_refreshed]), \
             patch("app.api.routes.datasets.metadata_service.generate_full_metadata", return_value=enrichment_result), \
             patch("app.api.routes.datasets.check_dataset_access", return_value=None):
            resp = client.post("/api/v1/datasets/1/enrich")

        assert resp.status_code == 200
        mock_db.commit.assert_called_once()

    def test_enrich_dataset_not_found(self, client: TestClient):
        with patch("app.api.routes.datasets.dataset_repo.get_dataset_detail", return_value=None):
            resp = client.post("/api/v1/datasets/999/enrich")

        assert resp.status_code == 404

    def test_enrich_forbidden_for_viewer(self, client_viewer: TestClient):
        resp = client_viewer.post("/api/v1/datasets/1/enrich")
        assert resp.status_code == 403
