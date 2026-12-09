"""Application errors with a stable code and HTTP meaning.

The API maps these to one response shape. The use-cases raise them so a caller
never has to guess whether a failure is "not found", "not allowed" or bad input.
"""

from __future__ import annotations


class AppError(Exception):
    code = "application_error"
    status_code = 400
    default_message = "The request could not be completed."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict | None = None,
        code: str | None = None,
        status_code: int | None = None,
    ) -> None:
        self.message = str(message or self.default_message)
        self.details = dict(details or {})
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class InvalidInput(AppError):
    code = "invalid_request"
    status_code = 422
    default_message = "Check the request and try again."


class NotFound(AppError):
    code = "not_found"
    status_code = 404
    default_message = "That record does not exist."


class Conflict(AppError):
    code = "conflict"
    status_code = 409
    default_message = "The record changed and the action cannot continue."


class Unauthorized(AppError):
    code = "unauthorized"
    status_code = 401
    default_message = "Sign in to continue."


class RateLimited(AppError):
    code = "too_many_attempts"
    status_code = 429
    default_message = "Too many attempts. Wait and try again."


class Forbidden(AppError):
    code = "forbidden"
    status_code = 403
    default_message = "Your role does not allow this action."
