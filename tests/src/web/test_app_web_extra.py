"""Pruebas adicionales del frontend Flask: cookies, refresh, logout y errores."""
import importlib
import importlib.util
import logging
import pathlib

import pytest
import requests
import requests_mock

AUTH = "http://auth:8000"


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_SERVICE_URL", AUTH)
    monkeypatch.setenv("SECRET_KEY", "flask-secret")


@pytest.fixture
def client():
    from src.web import app as module

    importlib.reload(module)
    module.app.config["TESTING"] = True
    with module.app.test_client() as c:
        yield c


def test_google_login_sets_cookies(client) -> None:
    resp = client.get("/google-login?access_token=a&refresh_token=r")
    assert resp.status_code == 302
    cookies = resp.headers.getlist("Set-Cookie")
    assert any(c.startswith("access_token=a") for c in cookies)
    assert any(c.startswith("refresh_token=r") for c in cookies)


def test_google_login_without_tokens_is_400(client) -> None:
    assert client.get("/google-login").status_code == 400


def test_dashboard_with_valid_token(client) -> None:
    client.set_cookie("access_token", "tok")
    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/verify", json={"user": {"email": "a@b.cl", "name": "Ana"}})
        resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert b"Ana" in resp.data


def test_settings_with_valid_token(client) -> None:
    client.set_cookie("access_token", "tok")
    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/verify", json={"user": {"email": "a@b.cl", "name": "Ana"}})
        resp = client.get("/settings")
    assert b"Settings" in resp.data


def test_dashboard_without_cookies_redirects_to_login(client) -> None:
    resp = client.get("/dashboard")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_dashboard_refreshes_expired_access_token(client) -> None:
    client.set_cookie("access_token", "vencido")
    client.set_cookie("refresh_token", "ref")
    with requests_mock.Mocker() as m:
        m.post(
            f"{AUTH}/verify",
            [
                {"status_code": 401, "json": {"detail": "expired"}},
                {"json": {"user": {"email": "a@b.cl", "name": "Ana"}}},
            ],
        )
        m.post(f"{AUTH}/token/refresh", json={"access_token": "nuevo", "refresh_token": "nref"})
        resp = client.get("/dashboard")
    assert resp.status_code == 302
    assert any(c.startswith("access_token=nuevo") for c in resp.headers.getlist("Set-Cookie"))


def test_refresh_failure_redirects_to_login(client) -> None:
    client.set_cookie("refresh_token", "ref")
    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/token/refresh", status_code=401)
        resp = client.get("/dashboard")
    assert resp.headers["Location"].endswith("/login")


def test_refresh_ok_but_new_token_invalid(client) -> None:
    client.set_cookie("refresh_token", "ref")
    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/token/refresh", json={"access_token": "n", "refresh_token": "r"})
        m.post(f"{AUTH}/verify", status_code=401)
        resp = client.get("/dashboard")
    assert resp.headers["Location"].endswith("/login")


def test_index_anonymous_renders(client) -> None:
    assert client.get("/").status_code == 200


def test_index_authenticated_redirects_to_dashboard(client) -> None:
    client.set_cookie("access_token", "tok")
    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/verify", json={"user": {"email": "a@b.cl", "name": "Ana"}})
        resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/dashboard")


@pytest.mark.parametrize(
    "mock_kwargs, expected",
    [
        ({"exc": requests.exceptions.ConnectTimeout}, 504),
        ({"exc": requests.exceptions.ConnectionError}, 503),
        ({"json": {}}, 502),
        ({"text": "no-json"}, 503),
    ],
)
def test_login_error_paths(client, mock_kwargs, expected) -> None:
    with requests_mock.Mocker() as m:
        m.get(f"{AUTH}/login/google", **mock_kwargs)
        assert client.get("/login").status_code == expected


def test_login_http_error_propagates_status(client) -> None:
    with requests_mock.Mocker() as m:
        m.get(f"{AUTH}/login/google", status_code=500)
        assert client.get("/login").status_code in (500, 502)


def test_logout_clears_cookies_and_notifies_auth(client) -> None:
    client.set_cookie("access_token", "tok")
    with requests_mock.Mocker() as m:
        route = m.post(f"{AUTH}/logout", json={"message": "Logged out"})
        resp = client.post("/logout")
    assert route.called
    assert resp.status_code == 302
    assert any("access_token=;" in c for c in resp.headers.getlist("Set-Cookie"))


def test_logout_survives_auth_failure(client) -> None:
    client.set_cookie("access_token", "tok")
    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/logout", status_code=500)
        assert client.post("/logout").status_code == 302


def test_verify_token_error_branches() -> None:
    from src.web import app as module

    with requests_mock.Mocker() as m:
        m.post(f"{AUTH}/verify", status_code=401)
        assert module.verify_token("t") is None
        m.post(f"{AUTH}/verify", text="no-json")
        assert module.verify_token("t") is None
        m.post(f"{AUTH}/verify", exc=RuntimeError("raro"))
        assert module.verify_token("t") is None


def test_web_logging_config_module() -> None:
    """Ambos servicios tienen un logging_config homonimo: se carga el del web por ruta."""
    path = pathlib.Path(__file__).resolve().parents[3] / "src" / "web" / "logging_config.py"
    spec = importlib.util.spec_from_file_location("web_logging_config", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.setup_logging("debug")
    assert logging.getLogger().level == logging.DEBUG
    mod.setup_logging("nivel-invalido")
    assert logging.getLogger().level == logging.WARNING
