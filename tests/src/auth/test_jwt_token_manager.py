"""Pruebas del JWTTokenManager usando un Redis falso en memoria."""
import importlib
import time

import jwt as jwt_lib
import pytest


class FakeRedis:
    """Reemplazo minimo de redis.Redis (solo get/set/delete con expiracion)."""

    def __init__(self, *args, **kwargs) -> None:
        self.store: dict[str, tuple[str, float | None]] = {}

    def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = (value, time.time() + ex if ex else None)

    def get(self, key: str) -> str | None:
        item = self.store.get(key)
        if item is None:
            return None
        value, expires = item
        if expires is not None and expires < time.time():
            del self.store[key]
            return None
        return value

    def delete(self, key: str) -> None:
        self.store.pop(key, None)


@pytest.fixture
def manager(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "secreto-de-prueba-de-32-bytes-minimo!")
    module = importlib.import_module("src.auth.jwt_token_manager")
    importlib.reload(module)
    monkeypatch.setattr(module.redis, "Redis", FakeRedis)
    return module.JWTTokenManager()


def test_access_token_roundtrip(manager) -> None:
    token = manager.create_access_token("a@b.cl", extra={"name": "Ana"})
    claims = manager.decode_access_token(token)
    assert claims["sub"] == "a@b.cl"
    assert claims["name"] == "Ana"


def test_access_token_without_extra(manager) -> None:
    claims = manager.decode_access_token(manager.create_access_token("x@y.cl"))
    assert claims["sub"] == "x@y.cl"
    assert "name" not in claims


def test_decode_rejects_tampered_token(manager) -> None:
    token = manager.create_access_token("a@b.cl")
    with pytest.raises(jwt_lib.PyJWTError):
        manager.decode_access_token(token + "x")


def test_refresh_token_is_single_use(manager) -> None:
    refresh = manager.create_refresh_token("a@b.cl")
    assert manager.verify_refresh_token(refresh) == "a@b.cl"
    with pytest.raises(ValueError):
        manager.verify_refresh_token(refresh)


def test_unknown_refresh_token_rejected(manager) -> None:
    with pytest.raises(ValueError):
        manager.verify_refresh_token("no-existe")


def test_delete_refresh_token(manager) -> None:
    refresh = manager.create_refresh_token("a@b.cl")
    manager.delete_refresh_token_from_redis(refresh)
    with pytest.raises(ValueError):
        manager.verify_refresh_token(refresh)


def test_invalid_integer_env_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    module = importlib.import_module("src.auth.jwt_token_manager")
    importlib.reload(module)
    monkeypatch.setattr(module.redis, "Redis", FakeRedis)
    monkeypatch.setenv("JWT_ACCESS_TOKEN_EXPIRE_SECONDS", "abc")
    with pytest.raises(ValueError):
        module.JWTTokenManager()


def test_invalid_redis_port_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    module = importlib.import_module("src.auth.jwt_token_manager")
    importlib.reload(module)
    monkeypatch.setenv("REDIS_PORT", "no-es-numero")
    with pytest.raises(ValueError):
        module.JWTTokenManager()
