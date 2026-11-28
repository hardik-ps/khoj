from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app import db
from app.config import get_settings
from app.errors import install_error_handlers
from app.providers import provider_status

app = FastAPI(title="Khoj API", version="0.1.0")
install_error_handlers(app)


@app.get("/health")
async def health() -> dict:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/health/ready")
async def ready() -> JSONResponse:
    """Readiness: database reachable with required extensions. Reports provider config status."""
    settings = get_settings()
    db_ok, detail = await db.check_database(settings.database_url)
    body = {
        "status": "ready" if db_ok else "not_ready",
        "database": {"ok": db_ok, "detail": detail},
        "providers_configured": provider_status(settings),
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=body)
