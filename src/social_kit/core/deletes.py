"""Deletes confirm, and nothing else refuses them (ADR 0005).

Without a confirmation naming the target, a delete reads the target and answers ConfirmationRequired with
the plan and the exact command that deletes it. A confirmation naming something else is refused before any
call. A target already gone is success with `already_gone`.
"""

import shlex
from collections.abc import Callable

from pydantic import BaseModel, Field

from . import assets
from .errors import ConfirmationRequired, InvalidRequest, NotFound, SkitError
from .models import ActingAsset, Time
from .operation import running
from .output import jsonable

PREVIEW = 80
"""Characters of the target's text shown in the plan."""


class Plan(BaseModel):
    """What a delete would remove."""

    kind: str
    id: str
    text: str | None = None
    url: str | None = None
    created_time: Time | None = None


class Deleted(BaseModel):
    kind: str = Field(description="What was deleted: post, story, comment or reply.")
    id: str
    deleted: bool = True
    already_gone: bool | None = Field(None, description="It was gone before this delete.")
    asset: ActingAsset


def run(*, target: str, confirm: str | None, plan: Callable[[], Plan], remove: Callable[[], bool]) -> Deleted:
    """Delete `target` once `confirm` names it. `plan` reads the target (NotFound when gone); `remove`
    deletes it and says whether the provider did."""
    asset = assets.current()
    if confirm is not None and confirm.strip() != target:
        raise InvalidRequest(
            f"The confirmation {confirm.strip()!r} does not name {target}, the target. Confirm with its id, {target}."
        )
    kind = _noun()
    try:
        found = plan()
    except NotFound:
        return _gone(kind, target, asset)
    if found.text and len(found.text) > PREVIEW:
        found = found.model_copy(update={"text": f"{found.text[: PREVIEW - 1]}…"})
    if confirm is None:
        raise ConfirmationRequired(
            f"Deleting {found.kind} {target} can't be undone. Show the user the plan; once they agree, "
            f"rerun with --confirm {target} (MCP: confirm).",
            details={"plan": jsonable(found), "rerun": _command(target, asset, confirm=True)},
        )
    try:
        if not remove():
            raise SkitError(
                f"The {found.kind} was not deleted. Check whether it is still there before retrying.",
                details={"check": _command(target, asset, confirm=False)},
            )
    except NotFound:
        return _gone(kind, target, asset)
    return Deleted(kind=kind, id=target, asset=ActingAsset.of(asset))


def _gone(kind: str, target: str, asset: assets.Asset) -> Deleted:
    return Deleted(kind=kind, id=target, already_gone=True, asset=ActingAsset.of(asset))


def _noun() -> str:
    meta = running()
    return meta.noun if meta else "item"


def _command(target: str, asset: assets.Asset, *, confirm: bool) -> str:
    """The CLI command deleting `target` as `asset`; without `confirm`, the one that only shows the plan."""
    meta = running()
    words = ["skit", meta.platform.alias, meta.noun, meta.verb] if meta else ["skit"]
    words += [target, *(["--confirm", target] if confirm else []), "--as", asset.id]
    return shlex.join(words)
