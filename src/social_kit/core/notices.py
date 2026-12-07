"""Warnings and progress, `{"warning" | "progress": {"reason", "message", "details"}}`, redacted.

They go to stderr, and to the MCP call they belong to (progress as notifications, warnings with its answer); the adapter decides how they show. Inside an operation call each warning reason is emitted at most once.
"""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from .redact import redact

Sink = Callable[[dict[str, Any]], None]

_sink: Sink | None = None
_emitted: ContextVar[set[str] | None] = ContextVar("social_kit_warned", default=None)
_listener: ContextVar[Sink | None] = ContextVar("social_kit_progress_listener", default=None)
_collected: ContextVar[list[dict[str, Any]] | None] = ContextVar("social_kit_warnings", default=None)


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
    notice = redact({"warning": {"reason": reason, "message": message, "details": details}})
    if (collected := _collected.get()) is not None:
        collected.append(notice["warning"])
    if _sink is not None:
        _sink(notice)


@contextmanager
def collecting() -> Generator[list[dict[str, Any]]]:
    """Warnings inside the block are also gathered in the list yielded, e.g. to return with one MCP call."""
    collected: list[dict[str, Any]] = []
    token = _collected.set(collected)
    try:
        yield collected
    finally:
        _collected.reset(token)


@contextmanager
def listening(sink: Sink) -> Generator[None]:
    """Progress inside the block also goes to `sink`, e.g. one MCP call's progress notifications."""
    token = _listener.set(sink)
    try:
        yield
    finally:
        _listener.reset(token)


def progress(reason: str, message: str, *, percent: int | None = None, **details: Any) -> None:
    """`percent` when the step's share done is known; the adapter decides how often to show it."""
    if percent is not None:
        details["percent"] = percent
    notice = redact({"progress": {"reason": reason, "message": message, "details": details}})
    for sink in (_sink, _listener.get()):
        if sink is not None:
            sink(notice)
