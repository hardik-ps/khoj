"""API error type and handlers. Error body shape follows docs/api-spec.md."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable


class ProviderNotConfigured(ApiError):
    """Raised when a feature needs an external provider whose credentials are missing."""

    def __init__(self, provider: str):
        super().__init__(
            503,
            "provider_not_configured",
            f"The '{provider}' provider is not configured on this server.",
            retryable=False,
        )


def error_body(code: str, message: str, retryable: bool) -> dict:
    return {"error": {"code": code, "message": message, "retryable": retryable}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status, content=error_body(exc.code, exc.message, exc.retryable)
        )
