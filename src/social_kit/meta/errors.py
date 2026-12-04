"""Meta's error responses as skit errors: Meta being unavailable, and the generic fallback carrying Meta's codes."""

import httpx

from ..core.errors import NetworkError, SkitError


class MetaError(SkitError):
    """A refusal Meta explained; operations that know a case map it before it reaches the user."""

    def __init__(self, message: str, *, code: int | None, subcode: int | None, text: str, details: dict):
        super().__init__(message, details=details)
        self.code = code
        self.subcode = subcode
        self.text = text
        """Meta's own message."""


def from_response(response: httpx.Response) -> SkitError:
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        error = {}
    if response.status_code >= 500 or error.get("is_transient"):
        return NetworkError(
            f"Meta is unavailable (HTTP {response.status_code}). Retry later.", reason="meta_unavailable"
        )
    code, subcode = error.get("code"), error.get("error_subcode")
    raw = {"code": code, "error_subcode": subcode, "fbtrace_id": error.get("fbtrace_id")}
    codes = f"{code}/{subcode}" if subcode else f"{code}"
    message = error.get("message") or f"HTTP {response.status_code}"
    return MetaError(
        f"Meta API error ({codes}): {message}",
        code=code,
        subcode=subcode,
        text=message,
        details={"meta": {k: v for k, v in raw.items() if v is not None}},
    )
