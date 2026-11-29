"""Error envelope matching Covenant Core: ``{code, message, details, timestamp}``."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


def envelope(code: str, message: str, details: dict | None = None) -> dict:
    return {
        "code": code,
        "message": message,
        "details": details or {},
        "timestamp": datetime.now(UTC).isoformat(),
    }


def not_found(what: str = "Resource") -> ApiError:
    return ApiError(404, "NOT_FOUND", f"{what} not found")


# MySQL: lock wait timeout, deadlock, server gone away, connection lost during a query. All pass on a retry.
TRANSIENT_DB_CODES = (1205, 1213, 2006, 2013)


def is_lock_conflict(exc: BaseException) -> bool:
    """A failure that passes on a retry: a lost lock (MySQL 1205/1213, SQLite "locked") or a dropped connection
    (2006/2013). The caller is told 503 + Retry-After; the one API's Idempotency-Key makes the retry safe."""
    orig = getattr(exc, "orig", exc)
    code = orig.args[0] if getattr(orig, "args", None) else None
    return code in TRANSIENT_DB_CODES or "database is locked" in str(orig)


def install(app: FastAPI) -> None:
    @app.exception_handler(OperationalError)
    async def _busy(_: Request, exc: OperationalError) -> JSONResponse:
        if is_lock_conflict(exc):
            return JSONResponse(status_code=503, headers={"Retry-After": "2"},
                                content=envelope("BUSY_RETRY", "The service is busy. Try again in a moment."))
        raise exc

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        wait = exc.details.get("retryAfterSeconds")  # the contract's RetryLater response carries the header too
        headers = {"Retry-After": str(int(wait))} if exc.status in (429, 503) and isinstance(wait, int | float) \
            else None
        return JSONResponse(status_code=exc.status, content=envelope(exc.code, exc.message, exc.details),
                            headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e.get("loc", [])), "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse(status_code=400, content=envelope("VALIDATION_FAILED", "Invalid request",
                                                              {"errors": errors}))
