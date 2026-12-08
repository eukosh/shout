"""`@operation`: registers a core function as part of the public surface.

The decorator adds the keyword `asset` (CLI `--as`, MCP `asset`), resolves it once and binds the
asset for the call, so operation bodies never see tokens.
"""

import functools
import inspect
import re
import shlex
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Literal

from . import assets, ledger, notices
from .errors import NetworkError, SkitError, TimedOut
from .models import WriteDetails, Written
from .platforms import Platform

Safety = Literal["read", "write", "delete"]
Pacing = ledger.Kind


@dataclass(frozen=True)
class OperationInfo:
    platform: Platform
    noun: str
    verb: str
    safety: Safety
    pacing: Pacing | None
    """Which kind of write it is for the write ledger."""
    scopes: tuple[str, ...]
    """Permissions it uses; they pick the login when several reach the asset and enrich Meta's refusal, but never
    refuse a call."""
    paginated: bool
    cli_only: tuple[str, ...] = ()
    """Parameters that touch local files, kept off MCP; `*_file` ones are always CLI-only."""
    check: str | Literal[False] | None = None
    """For a paced write, the read that shows whether it went out, with `{argument}` fields; see `check_command`.
    False for a write that only sets a state no listing shows (like, seen, hide…): none at all."""

    def local(self, parameter: str) -> bool:
        return parameter.endswith("_file") or parameter in self.cli_only


OPERATIONS: list[Callable] = []
"""Every operation, in import order. Both adapters expose each one (enforced by tests)."""

ASSET = "asset"

_running: ContextVar[OperationInfo | None] = ContextVar("social_kit_operation", default=None)


def running() -> OperationInfo | None:
    """The innermost operation being run, if any."""
    return _running.get()


_check: ContextVar[str | None] = ContextVar("social_kit_check", default=None)


def set_check(check: str) -> str:
    """Make `check` what this call's paced write points at when its outcome is unknown; returns it.

    For a check that depends on the arguments in a way a `check=` template can't say (`--scheduled`, `--ghost`).
    """
    _check.set(check)
    return check


_writes: ContextVar[int] = ContextVar("social_kit_writes", default=0)


def write_attempted() -> None:
    """Note that a request that may change something (any but a GET) is about to go out in this call."""
    _writes.set(_writes.get() + 1)


def operation[**P, R](
    *,
    platform: Platform,
    noun: str,
    verb: str,
    safety: Safety,
    pacing: Pacing | None = None,
    scopes: tuple[str, ...] = (),
    paginated: bool = False,
    cli_only: tuple[str, ...] = (),
    check: str | Literal[False] | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    op_info = OperationInfo(platform, noun, verb, safety, pacing, scopes, paginated, cli_only, check)

    def decorate(fn: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            with assets.acting_as(platform, kwargs.pop(ASSET, None), scopes) as asset, notices.scope():  # type: ignore
                outermost = _running.get() is None
                token = _running.set(op_info)
                try:
                    if not outermost:  # the outer call keeps the ledger
                        return fn(*args, **kwargs)
                    return _ledgered(op_info, asset, lambda: fn(*args, **kwargs), lambda: _bound(fn, args, kwargs))
                finally:
                    _running.reset(token)

        _add_asset_parameter(wrapper, platform)
        wrapper.__operation__ = op_info  # type: ignore
        OPERATIONS.append(wrapper)
        return wrapper

    return decorate


def _ledgered[R](
    op_info: OperationInfo, asset: assets.Asset, call: Callable[[], R], arguments: Callable[[], dict[str, Any]]
) -> R:
    """Run the call under the write ledger: pace check before a paced write, the write or Meta's limit after.

    A paced write whose outcome is unknown says where to look before sending it again.
    """
    pacing = ledger.before(asset, op_info.pacing) if op_info.pacing else None
    checked, writes = _check.set(None), _writes.set(0)

    def default_check() -> str | None:
        return _check.get() or check_command(op_info, arguments(), asset.id)

    try:
        result = call()
    except SkitError as e:
        ledger.limited(asset, op_info.pacing, e)
        if op_info.pacing and _may_have_landed(e):
            ledger.wrote(asset, op_info.pacing)
            if reworded := _unclear(e, default_check):
                raise reworded from e
        raise
    except Exception as e:
        # Before any write request, nothing can have gone out: a local failure stays as it is.
        if not op_info.pacing or not _writes.get():
            raise
        # A bug or an answer in a shape skit doesn't know, most likely after Meta took the write.
        ledger.wrote(asset, op_info.pacing)
        check = default_check()
        look = f"Look at `{check}` before sending again." if check else "Look before sending it again."
        raise SkitError(
            f"Meta's answer couldn't be read ({type(e).__name__}: {e}), so the write may have gone out. {look}",
            reason="answer_unreadable",
            details={"check": check} if check else None,
        ) from e
    finally:
        _check.reset(checked)
        _writes.reset(writes)
    if op_info.pacing:
        ledger.wrote(asset, op_info.pacing)
        if isinstance(result, Written):
            result.details = (result.details or WriteDetails()).model_copy(update={"pacing": pacing})
    return result


TRANSPORT = ("meta_unavailable", "meta_unreachable")
"""Reasons of a request that got no answer from Meta."""


def _unclear(error: SkitError, default_check: Callable[[], str | None]) -> SkitError | None:
    """`error` reworded for a write that may have gone out, so its message doesn't say to retry; None keeps it."""
    transport = isinstance(error, NetworkError | TimedOut) and error.reason in TRANSPORT
    if sent := error.details.get("sent"):
        if not transport:
            return None
        ids = ", ".join(map(str, sent))
        if error.reason == "meta_unreachable":
            message = (
                f"Meta couldn't be reached for the rest, so it wasn't sent. Already sent: {ids}; send only the rest."
            )
        else:
            message = (
                f"No clear answer came back for the next part, so it may have gone out too. Already sent: {ids}; "
                "look at the conversation before sending the rest."
            )
        return type(error)(message, details=error.details)
    if not transport and "check" in error.details:
        return None
    if check := error.details.get("check") or default_check():
        return type(error)(
            f"No clear answer came back, so it may have gone out. Look at `{check}` before sending again.",
            details={**error.details, "check": check},
        )
    return None


def _may_have_landed(error: SkitError) -> bool:
    """A write that went out in part, or whose outcome is unknown: no answer came, or the error says what to check.

    What the write as a whole did (`sent`, `published`, a `check` attached once a public step went out) outranks
    what the failing request did: `meta_unreachable` only says that one request never left.
    """
    if error.details.get("sent"):
        return True
    # tunnel_failed: Meta never got the file.
    if error.details.get("published") is False or error.reason == "tunnel_failed":
        return False
    if "check" in error.details:
        return True
    if error.reason == "meta_unreachable":
        return False
    return isinstance(error, NetworkError | TimedOut)


def check_command(op_info: OperationInfo, arguments: dict[str, Any], asset_id: str) -> str | None:
    """The command showing whether a write went out: its own check, else its noun's `list` when that needs no target.

    None for a write with neither, or whose `check` is False; running such a write again sets the same state.
    """
    if op_info.check is False:
        return None
    template = op_info.check or _listing(op_info)
    if template is None:
        return None
    given = {name: shlex.quote(str(value)) for name, value in arguments.items() if value is not None}
    return f"{template.format_map(given)} --as {asset_id}"


def _listing(op_info: OperationInfo) -> str | None:
    for fn in OPERATIONS:
        listing = info(fn)
        if (listing.platform.name, listing.noun, listing.verb) == (op_info.platform.name, op_info.noun, "list"):
            positional = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            parameters = inspect.signature(fn).parameters.values()
            if any(p.kind in positional and p.default is p.empty for p in parameters):
                return None
            return f"skit {op_info.platform.alias} {op_info.noun} list --limit 3"
    return None


def _bound(fn: Callable, args: tuple, kwargs: dict) -> dict[str, Any]:
    bound = inspect.signature(fn).bind_partial(*args, **kwargs)
    bound.apply_defaults()
    return bound.arguments


def info(fn: Callable) -> OperationInfo:
    return fn.__operation__  # type: ignore


def _add_asset_parameter(wrapper: Callable, platform: Platform) -> None:
    """Publish the keyword-only `asset` in the signature, annotations and Args section."""
    parameter = inspect.Parameter(ASSET, inspect.Parameter.KEYWORD_ONLY, default=None, annotation=str | None)
    publish_parameters(wrapper, [*inspect.signature(wrapper).parameters.values(), parameter])
    text = (
        f"{ASSET}: Which of your {platform.asset_kind}s to act as: id, @username or exact name. Omit for the default."
    )
    doc = inspect.cleandoc(wrapper.__doc__ or "")
    if args := re.search(r"^Args:\n([ \t]+)", doc, re.MULTILINE):
        # Right under the header, indented like the other arguments, so no section or argument swallows it.
        start = args.start(1)
        wrapper.__doc__ = f"{doc[:start]}{args[1]}{text}\n{doc[start:]}"
    else:
        wrapper.__doc__ = f"{doc}\n\nArgs:\n    {text}"


def publish_parameters(fn: Callable, parameters: list[inspect.Parameter]) -> None:
    """Make `parameters` what signature and type-hint readers (cyclopts, FastMCP, pydantic) see on `fn`."""
    fn.__signature__ = inspect.signature(fn).replace(parameters=parameters)  # type: ignore
    annotations = {
        **inspect.get_annotations(fn),
        **{p.name: p.annotation for p in parameters if p.annotation is not inspect.Parameter.empty},
    }
    fn.__annotations__ = annotations
    # From Python 3.14, functools.wraps copies __annotate__ rather than __annotations__.
    fn.__annotate__ = lambda format: annotations  # type: ignore
