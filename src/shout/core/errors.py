"""Errors carrying the CLI exit code, a `type` fixed per exit code and an optional stable `reason`."""

from typing import Any, ClassVar

from pydantic import ValidationError

from .redact import redact


class ShoutError(Exception):
    """Anything shout recognises. The message is written as the next step to take; message and details are redacted."""

    type: ClassVar[str] = "error"
    exit_code: ClassVar[int] = 1

    def __init__(self, message: str, *, reason: str | None = None, details: dict[str, Any] | None = None):
        super().__init__(redact(message))
        self.details = redact({"reason": reason, **(details or {})} if reason else details or {})

    @property
    def reason(self) -> str | None:
        return self.details.get("reason")

    def envelope(self) -> dict[str, Any]:
        return {"type": self.type, "message": str(self), "details": self.details}


class InvalidRequest(ShoutError):
    type = "invalid_request"
    exit_code = 2


class NotFound(ShoutError):
    type = "not_found"
    exit_code = 3


class NotAuthorized(ShoutError):
    type = "not_authorized"
    exit_code = 4


class RateLimited(ShoutError):
    type = "rate_limited"
    exit_code = 5


class Forbidden(ShoutError):
    type = "forbidden"
    exit_code = 6


class NetworkError(ShoutError):
    type = "network"
    exit_code = 7


class ConfirmationRequired(ShoutError):
    type = "confirmation_required"
    exit_code = 8


class TimedOut(ShoutError):
    type = "timeout"
    exit_code = 10


READ_BACK_FAILED = (ShoutError, ValidationError, KeyError, TypeError)
"""What reading a write back may fail with: Meta's refusal or an answer in a shape shout doesn't know.
The write is done either way, so the read-back falls back to what the write told us."""
