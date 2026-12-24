"""Every error has the same shape: a stable code and a clear message."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


class ApiError(Exception):
    """Base class. Each subclass sets the HTTP status."""

    status = 500

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class UnauthorizedError(ApiError):
    status = 401


class NotFoundError(ApiError):
    status = 404


class NotAllowedError(ApiError):
    """The request is valid, but a business rule refuses it."""

    status = 409


def error_response(status: int, code: str, message: str, headers=None) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status, headers)


def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
    return error_response(error.status, error.code, error.message, headers)


def handle_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    problems = [
        f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}"
        for problem in error.errors()
    ]
    return error_response(422, "invalid_request", "; ".join(problems))


def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Unknown paths and wrong methods, which never reach an endpoint."""
    code = {404: "path_not_found", 405: "method_not_allowed"}.get(error.status_code, "http_error")
    return error_response(error.status_code, code, str(error.detail), error.headers)
