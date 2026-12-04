"""Deleting a post or reply under the delete protocol: read it for the plan, confirm, delete; gone is success."""

from collections.abc import Callable, Collection

from ..core import assets, deletes
from ..core.errors import NotFound, SkitError
from ..core.models import ActingAsset
from ..core.operation import running
from . import graph
from .models import Deleted


def delete(
    target: str, confirm: str | None, *, names: Collection[str] = (), fields: str, plan: Callable[[dict], Deleted]
) -> Deleted:
    """`plan` turns the target as Graph returns it (`fields`) into what the result shows; `names` also confirm it."""
    deletes.check(confirm, target=target, names=names)
    try:
        found = plan(graph.get(f"/{target}", fields=fields))
    except NotFound:
        return _gone(target)
    deletes.ask(confirm, target=target, plan=found.model_dump(mode="json", exclude_none=True))
    try:
        answer = graph.delete(f"/{target}")
    except NotFound:  # deleted meanwhile
        return _gone(target)
    if answer.get("success") is False:
        meta, asset = running(), assets.current()
        raise SkitError(
            f"Meta answered that it did not delete {target}. Check whether it is still there before retrying.",
            # Without --confirm it only shows whether the target is still there.
            details={"check": f"skit th {meta.noun if meta else 'post'} delete {target} --as {asset.id}"},
        )
    return found


def _gone(target: str) -> Deleted:
    asset = assets.current()
    return Deleted(
        id=target,
        already_gone=True,
        note=f"Meta has no {target}: it was deleted already, or {asset.label()} can't see it. "
        "If another of your Threads accounts owns it, act as that one.",
        asset=ActingAsset.of(asset),
    )
