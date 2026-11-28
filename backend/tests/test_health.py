from fastapi.testclient import TestClient

from app import db
from app.config import Settings
from app.errors import ProviderNotConfigured
from app.main import app
from app.providers import provider_status, require_llm_key

client = TestClient(app)


def test_liveness():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_reports_db_down(monkeypatch):
    async def fake_check(_url, timeout_s=3):
        return False, "OperationalError"

    monkeypatch.setattr(db, "check_database", fake_check)
    r = client.get("/health/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "not_ready"
    assert body["database"] == {"ok": False, "detail": "OperationalError"}
    assert set(body["providers_configured"]) == {"llm", "embedding", "tiles"}


def test_ready_ok(monkeypatch):
    async def fake_check(_url, timeout_s=3):
        return True, None

    monkeypatch.setattr(db, "check_database", fake_check)
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_provider_status_reflects_missing_keys():
    s = Settings(_env_file=None, anthropic_api_key="", embedding_provider="", tile_provider="")
    assert provider_status(s) == {"llm": False, "embedding": False, "tiles": False}
    s2 = Settings(_env_file=None, anthropic_api_key="k")
    assert provider_status(s2)["llm"] is True


def test_missing_llm_key_raises_clear_error():
    s = Settings(_env_file=None, anthropic_api_key="")
    try:
        require_llm_key(s)
    except ProviderNotConfigured as exc:
        assert exc.status == 503
        assert exc.code == "provider_not_configured"
        assert exc.retryable is False
    else:
        raise AssertionError("expected ProviderNotConfigured")


def test_error_handler_shape():
    from fastapi import FastAPI

    from app.errors import install_error_handlers

    mini = FastAPI()
    install_error_handlers(mini)

    @mini.get("/boom")
    async def boom():
        raise ProviderNotConfigured("llm")

    r = TestClient(mini).get("/boom")
    assert r.status_code == 503
    assert r.json() == {
        "error": {
            "code": "provider_not_configured",
            "message": "The 'llm' provider is not configured on this server.",
            "retryable": False,
        }
    }
