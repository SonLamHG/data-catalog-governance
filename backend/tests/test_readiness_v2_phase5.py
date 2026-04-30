"""Phase 5 acceptance tests — audit endpoint, deprecation headers."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def admin_token() -> str:
    client = TestClient(app)
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "password123"},
    )
    if r.status_code != 200:
        pytest.skip("No admin user")
    return r.json()["access_token"]


@pytest.fixture
def steward_token() -> str:
    client = TestClient(app)
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "steward@example.com", "password": "password123"},
    )
    if r.status_code != 200:
        pytest.skip("No steward user")
    return r.json()["access_token"]


# --- v1 deprecation headers ----------------------------------------------


def test_v1_get_endpoint_emits_deprecation_headers(admin_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/datasets/1/readiness",  # default version=v1
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    if r.status_code == 404:
        pytest.skip("Dataset 1 missing")
    assert r.headers.get("Deprecation") == "true"
    assert "Sunset" in r.headers
    assert "GMT" in r.headers["Sunset"]
    assert "v1-to-v2-cutover" in r.headers.get("Link", "")


def test_v2_get_endpoint_does_not_emit_deprecation(admin_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/datasets/1/readiness?version=v2",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    # Even if 404 (no v2 assessment yet), headers should NOT be deprecated
    assert "Deprecation" not in r.headers


# --- Audit endpoint ------------------------------------------------------


def test_audit_logs_requires_role(steward_token: str) -> None:
    """Steward (no admin/auditor) → 403."""
    client = TestClient(app)
    r = client.get(
        "/api/v1/audit/logs",
        headers={"Authorization": f"Bearer {steward_token}"},
    )
    assert r.status_code == 403


def test_audit_logs_admin_can_read(admin_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/audit/logs",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "items" in body
    assert "total" in body
    assert body["page"] == 1
    assert body["page_size"] == 50


def test_audit_logs_pagination(admin_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/audit/logs?page=1&page_size=5",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["page_size"] == 5
    assert len(body["items"]) <= 5


def test_audit_logs_filter_by_action(admin_token: str) -> None:
    """Filter ilike — partial match."""
    client = TestClient(app)
    r = client.get(
        "/api/v1/audit/logs?action=readiness",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 200
    body = r.json()
    for item in body["items"]:
        assert "readiness" in item["action"].lower()


def test_audit_actions_endpoint(admin_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/audit/actions",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 200
    actions = r.json()
    assert isinstance(actions, list)


def test_audit_entity_types_endpoint(admin_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/audit/entity-types",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 200
    types = r.json()
    assert isinstance(types, list)
