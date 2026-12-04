"""Warnings and progress for stderr, `{"warning" | "progress": {"reason", "message", "details"}}`, redacted.

The adapter decides how they show. Inside an operation call each warning reason is emitted at most once.
"""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from .redact import redact

Sink = Callable[[dict[str, Any]], None]

_sink: Sink | None = None
_emitted: ContextVar[set[str] | None] = ContextVar("social_kit_warned", default=None)


def set_sink(sink: Sink | None) -> None:
    """Where warnings go; without one they are dropped."""
    global _sink
    _sink = sink


@contextmanager
def scope() -> Generator[None]:
    """One operation call; a nested call shares its caller's scope."""
    if _emitted.get() is not None:
        yield
        return
    token = _emitted.set(set())
    try:
        yield
    finally:
        _emitted.reset(token)


def warn(reason: str, message: str, **details: Any) -> None:
    emitted = _emitted.get()
    if emitted is not None:
        if reason in emitted:
            return
        emitted.add(reason)
    if _sink is not None:
        _sink(redact({"warning": {"reason": reason, "message": message, "details": details}}))


def progress(reason: str, message: str, **details: Any) -> None:
    if _sink is not None:
        _sink(redact({"progress": {"reason": reason, "message": message, "details": details}}))
