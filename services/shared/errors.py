from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

NOT_FOUND = "NOT_FOUND"
FORBIDDEN = "FORBIDDEN"
CONFLICT = "CONFLICT"
VALIDATION = "VALIDATION"
EXPIRED = "EXPIRED"
INTERNAL = "INTERNAL"
HTTP_ERROR = "HTTP_ERROR"


class AppError(Exception):
    """The application's error: a code, a message, an HTTP status (400 by default), optional
    details and headers. It is converted to a JSON error response by the registered handler.
    """

    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Create the error with its code, message, status, details and headers."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details
        self.headers = headers


def _body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    """The standard JSON error body: {"error": {"code", "message", "details"}}."""
    return {"error": {"code": code, "message": message, "details": details}}


def register_error_handlers(app: FastAPI) -> None:
    """Register the handlers that turn errors into the standard error body: AppError, request
    validation (422), HTTP errors (404 and others), and any unexpected error (500, without
    internal details).
    """

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        """Return the AppError as a JSON response with its status and headers."""
        return JSONResponse(
            status_code=exc.status,
            content=_body(exc.code, exc.message, exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Return request validation errors as a 422 response with the list of errors."""
        errors = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
        return JSONResponse(
            status_code=422,
            content=_body(VALIDATION, "Request validation failed", {"errors": errors}),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Return an HTTP error (for example 404) in the standard error body."""
        code = NOT_FOUND if exc.status_code == 404 else HTTP_ERROR
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(code, str(exc.detail)),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        """Return a generic 500 response for an unexpected error, so internal details never leak."""
        return JSONResponse(status_code=500, content=_body(INTERNAL, "Internal server error"))
