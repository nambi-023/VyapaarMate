"""M9 hardening: response security headers and the secure-cookie switch."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.deps import get_conn
from api.main import app


@pytest.fixture
def anon(db):
    conn, _business = db
    app.dependency_overrides[get_conn] = lambda: conn
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_api_and_shell_carry_security_headers(anon):
    for path in ("/api/v1/health", "/app/"):
        response = anon.get(path)
        assert response.status_code == 200, path
        headers = response.headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Referrer-Policy"] == "no-referrer"
        assert "default-src 'self'" in headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        assert "camera=()" in headers["Permissions-Policy"]


def test_the_session_cookie_is_httponly_and_not_secure_on_local_http(anon):
    response = anon.post(
        "/api/v1/auth/setup",
        json={"name": "Owner", "email": "owner@local", "password": "correct-horse"},
    )
    assert response.status_code == 201
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" not in cookie


def test_vm_secure_cookies_adds_the_secure_flag(anon, monkeypatch):
    monkeypatch.setenv("VM_SECURE_COOKIES", "1")
    response = anon.post(
        "/api/v1/auth/setup",
        json={"name": "Owner", "email": "owner@local", "password": "correct-horse"},
    )
    assert response.status_code == 201
    assert "Secure" in response.headers["set-cookie"]
