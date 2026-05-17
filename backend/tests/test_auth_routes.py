"""Tests for auth routes: POST /auth/login, POST /auth/google, GET /auth/me."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.deps import get_current_user
from app.core.database import get_db


def _make_user(role: str = "admin") -> MagicMock:
    user = MagicMock()
    user.id = 1
    user.email = "test@example.com"
    user.full_name = "Test User"
    user.is_active = True
    user.password_hash = "hashed_pw"
    user.avatar_url = None
    role_mock = MagicMock()
    role_mock.name = role
    user.roles = [role_mock]
    return user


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
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# POST /api/v1/auth/login
# ---------------------------------------------------------------------------


class TestLoginEndpoint:
    def test_login_success(self, client: TestClient, mock_db: MagicMock):
        user = _make_user()
        mock_db.query.return_value.filter.return_value.first.return_value = user

        with patch("app.api.routes.auth.verify_password", return_value=True), \
             patch("app.api.routes.auth.create_access_token", return_value="test-token"):
            resp = client.post(
                "/api/v1/auth/login",
                json={"email": "test@example.com", "password": "correct_pw"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["access_token"] == "test-token"
        assert body["user"]["email"] == "test@example.com"
        assert body["user"]["is_active"] is True

    def test_login_wrong_password(self, client: TestClient, mock_db: MagicMock):
        user = _make_user()
        mock_db.query.return_value.filter.return_value.first.return_value = user

        with patch("app.api.routes.auth.verify_password", return_value=False):
            resp = client.post(
                "/api/v1/auth/login",
                json={"email": "test@example.com", "password": "wrong"},
            )

        assert resp.status_code == 401
        assert "invalid" in resp.json()["detail"].lower()

    def test_login_user_not_found(self, client: TestClient, mock_db: MagicMock):
        mock_db.query.return_value.filter.return_value.first.return_value = None

        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "pass"},
        )

        assert resp.status_code == 401

    def test_login_inactive_user_returns_403(self, client: TestClient, mock_db: MagicMock):
        user = _make_user()
        user.is_active = False
        mock_db.query.return_value.filter.return_value.first.return_value = user

        with patch("app.api.routes.auth.verify_password", return_value=True):
            resp = client.post(
                "/api/v1/auth/login",
                json={"email": "test@example.com", "password": "pass"},
            )

        assert resp.status_code == 403
        assert "disabled" in resp.json()["detail"].lower()

    def test_login_missing_fields_returns_422(self, client: TestClient):
        resp = client.post("/api/v1/auth/login", json={"email": "test@example.com"})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/v1/auth/me
# ---------------------------------------------------------------------------


class TestMeEndpoint:
    def test_get_me_returns_user_info(self, mock_db: MagicMock):
        user = _make_user("data_steward")
        app.dependency_overrides[get_db] = lambda: mock_db
        app.dependency_overrides[get_current_user] = lambda: user

        with TestClient(app, raise_server_exceptions=False) as c:
            resp = c.get("/api/v1/auth/me")

        app.dependency_overrides.clear()

        assert resp.status_code == 200
        body = resp.json()
        assert body["email"] == "test@example.com"
        assert body["full_name"] == "Test User"
        assert "data_steward" in body["roles"]
        assert body["is_active"] is True
