"""Pruebas adicionales del servicio de autenticacion (FastAPI)."""
import importlib

import pytest
from fastapi.testclient import TestClient
from requests.exceptions import RequestException, Timeout

from test_jwt_token_manager import FakeRedis  # noqa: E402


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, val in {
        "GOOGLE_OAUTH_TOKEN_URL": "http://test/token",
        "GOOGLE_OAUTH_USERINFO_URL": "http://test/userinfo",
        "GOOGLE_OAUTH_CLIENT_ID": "cid",
        "GOOGLE_OAUTH_CLIENT_SECRET": "secret",
        "WEB_FRONTEND_URL": "http://frontend",
        "JWT_SECRET_KEY": "secreto-de-prueba-de-32-bytes-minimo!",
    }.items():
        monkeypatch.setenv(key, val)


@pytest.fixture
def mod(monkeypatch: pytest.MonkeyPatch):
    import redis

    monkeypatch.setattr(redis, "Redis", FakeRedis)
    module = importlib.import_module("src.auth.app")
    importlib.reload(module)
    return module


@pytest.fixture
def client(mod) -> TestClient:
    return TestClient(mod.app)


class Resp:
    def __init__(self, data=None, bad_json=False) -> None:
        self.data, self.bad_json = data or {}, bad_json

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        if self.bad_json:
            raise ValueError("json invalido")
        return self.data


def test_login_google_returns_url(client: TestClient) -> None:
    body = client.get("/login/google").json()
    assert "client_id=cid" in body["auth_url"]


def test_full_login_flow_redirects_with_tokens(monkeypatch, client: TestClient) -> None:
    monkeypatch.setattr("requests.post", lambda *a, **k: Resp({"access_token": "g"}))
    monkeypatch.setattr("requests.get", lambda *a, **k: Resp({"email": "a@b.cl", "name": "Ana"}))
    resp = client.get("/auth/google?code=ok", follow_redirects=False)
    assert resp.status_code in (302, 307)
    assert resp.headers["location"].startswith("http://frontend/google-login?access_token=")


def test_userinfo_without_email_is_502(monkeypatch, client: TestClient) -> None:
    monkeypatch.setattr("requests.post", lambda *a, **k: Resp({"access_token": "g"}))
    monkeypatch.setattr("requests.get", lambda *a, **k: Resp({"name": "Ana"}))
    assert client.get("/auth/google?code=ok").status_code == 502


@pytest.mark.parametrize(
    "exc, expected",
    [(Timeout(), 504), (RequestException("boom"), 502)],
)
def test_token_endpoint_errors(monkeypatch, client: TestClient, exc, expected) -> None:
    def fail(*a, **k):
        raise exc

    monkeypatch.setattr("requests.post", fail)
    assert client.get("/auth/google?code=x").status_code == expected


def test_token_endpoint_invalid_json(monkeypatch, client: TestClient) -> None:
    monkeypatch.setattr("requests.post", lambda *a, **k: Resp(bad_json=True))
    assert client.get("/auth/google?code=x").status_code == 502


@pytest.mark.parametrize(
    "exc, expected",
    [(Timeout(), 504), (RequestException("boom"), 502)],
)
def test_userinfo_errors(monkeypatch, client: TestClient, exc, expected) -> None:
    monkeypatch.setattr("requests.post", lambda *a, **k: Resp({"access_token": "g"}))

    def fail(*a, **k):
        raise exc

    monkeypatch.setattr("requests.get", fail)
    assert client.get("/auth/google?code=x").status_code == expected


def test_userinfo_invalid_json(monkeypatch, client: TestClient) -> None:
    monkeypatch.setattr("requests.post", lambda *a, **k: Resp({"access_token": "g"}))
    monkeypatch.setattr("requests.get", lambda *a, **k: Resp(bad_json=True))
    assert client.get("/auth/google?code=x").status_code == 502


def test_refresh_rotation_and_reuse(mod, client: TestClient) -> None:
    refresh = mod.jwt_token_manager.create_refresh_token("a@b.cl")
    ok = client.post("/token/refresh", json={"refresh_token": refresh})
    assert ok.status_code == 200
    assert {"access_token", "refresh_token"} <= ok.json().keys()
    # el token anterior ya fue consumido
    assert client.post("/token/refresh", json={"refresh_token": refresh}).status_code == 401


def test_verify_with_real_token(mod, client: TestClient) -> None:
    token = mod.jwt_token_manager.create_access_token("a@b.cl", extra={"name": "Ana"})
    resp = client.post("/verify", headers={"Authorization": f"Bearer {token}"})
    assert resp.json() == {"user": {"email": "a@b.cl", "name": "Ana"}}


def test_logout_revokes_refresh_token(mod, client: TestClient) -> None:
    access = mod.jwt_token_manager.create_access_token("a@b.cl")
    refresh = mod.jwt_token_manager.create_refresh_token("a@b.cl")
    resp = client.post(
        "/logout", json={"refresh_token": refresh}, headers={"Authorization": f"Bearer {access}"}
    )
    assert resp.json() == {"message": "Logged out"}
    assert client.post("/token/refresh", json={"refresh_token": refresh}).status_code == 401


def test_logout_with_unknown_refresh_token_is_ok(mod, client: TestClient) -> None:
    access = mod.jwt_token_manager.create_access_token("a@b.cl")
    resp = client.post(
        "/logout", json={"refresh_token": "nada"}, headers={"Authorization": f"Bearer {access}"}
    )
    assert resp.status_code == 200


def test_missing_required_env_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID")
    module = importlib.import_module("src.auth.app")
    with pytest.raises(KeyError):
        importlib.reload(module)
