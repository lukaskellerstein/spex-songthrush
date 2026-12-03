"""Errors, the cross-site request check and log redaction."""

import logging
import re

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

log = logging.getLogger("songthrush")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, **details: object) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.details = details


def not_found() -> ApiError:
    """Also used for another family's data, so that its existence is not revealed."""
    return ApiError(404, "not_found")


def conflict(code: str, **details: object) -> ApiError:
    return ApiError(409, code, **details)


def error_response(error: ApiError) -> JSONResponse:
    body = {"code": error.code, "details": jsonable_encoder(error.details)}
    return JSONResponse(body, status_code=error.status)


_REDACTIONS = [
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "<email>"),
    (re.compile(r"(token=)[^&\s\"']+"), r"\1<token>"),
    (re.compile(r"\+\d[\d ]{7,}\d"), "<phone>"),
]


def redact(text: str) -> str:
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def install(app: FastAPI, *, csrf_exempt: tuple[str, ...] = ()) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, error: ApiError) -> JSONResponse:
        return error_response(error)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # Field names only: the rejected values may be personal data.
        fields = sorted({".".join(str(p) for p in e["loc"][1:]) for e in error.errors()})
        return error_response(ApiError(400, "invalid_input", fields=fields))

    @app.exception_handler(IntegrityError)
    async def integrity(_: Request, error: IntegrityError) -> JSONResponse:
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        log.warning("integrity error on %s", constraint)
        return error_response(ApiError(409, "conflict", constraint=constraint))

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if request.method not in SAFE_METHODS and not path.startswith("/internal/"):
            if not path.startswith(csrf_exempt or ("\0",)):
                if "x-requested-with" not in request.headers:
                    return error_response(ApiError(403, "missing_request_header"))
            if getattr(request.app.state, "paused", False):
                return error_response(ApiError(503, "backup_pause"))
        return await call_next(request)
