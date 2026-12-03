"""The AD-7 error shape: `{code, message, params}`."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

_HTTP_CODES = {
    400: "invalid_request",
    401: "not_signed_in",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    413: "request_too_large",
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, **params) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.params = params


def error_response(status: int, code: str, message: str, params: dict | None = None, headers=None):
    return JSONResponse(
        {"code": code, "message": message, "params": params or {}},
        status_code=status,
        headers=headers,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, error: ApiError):
        return error_response(error.status, error.code, error.message, error.params)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        # Field names only: the rejected input may hold a password or a token.
        fields = sorted({".".join(str(part) for part in item["loc"]) for item in error.errors()})
        return error_response(422, "invalid_request", "Invalid request", {"fields": fields})

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        code = _HTTP_CODES.get(error.status_code, "request_failed")
        return error_response(error.status_code, code, str(error.detail), headers=error.headers)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        return error_response(500, "internal_error", "Internal server error")
