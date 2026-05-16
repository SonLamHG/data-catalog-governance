"""Tests for search routes.

Endpoints covered:
  GET /search
  GET /filters
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    # Make all query chains return empty by default
    mock_q = MagicMock()
    mock_q.distinct.return_value.all.return_value = []
    mock_q.order_by.return_value.all.return_value = []
    db.query.return_value = mock_q
    return db


@pytest.fixture
def client(mock_db: MagicMock):
    app.dependency_overrides[get_db] = lambda: mock_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /api/v1/search
# ---------------------------------------------------------------------------


class TestSearchDatasets:
    def test_search_empty_results(self, client: TestClient):
        with patch(
            "app.api.routes.search.dataset_repo.get_datasets_paginated",
            return_value=([], 0),
        ):
            resp = client.get("/api/v1/search?q=nonexistent")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []

    def test_search_no_query_returns_all(self, client: TestClient):
        with patch(
            "app.api.routes.search.dataset_repo.get_datasets_paginated",
            return_value=([], 0),
        ):
            resp = client.get("/api/v1/search")

        assert resp.status_code == 200
        body = resp.json()
        assert body["page"] == 1
        assert body["page_size"] == 20

    def test_search_public_no_auth_required(self):
        db_mock = MagicMock()
        app.dependency_overrides[get_db] = lambda: db_mock

        with patch(
            "app.api.routes.search.dataset_repo.get_datasets_paginated",
            return_value=([], 0),
        ):
            with TestClient(app, raise_server_exceptions=False) as c:
                resp = c.get("/api/v1/search?q=test")

        app.dependency_overrides.pop(get_db, None)
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# GET /api/v1/filters
# ---------------------------------------------------------------------------


class TestGetFilters:
    def test_filters_empty(self, client: TestClient, mock_db: MagicMock):
        resp = client.get("/api/v1/filters")

        assert resp.status_code == 200
        body = resp.json()
        assert body["source_systems"] == []
        assert body["owners"] == []
        assert body["sensitivity_levels"] == []
        assert body["readiness_levels"] == []
        assert body["tags"] == []
