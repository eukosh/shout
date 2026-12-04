"""Media containers: create one from media URLs, then wait for Meta to finish processing it before publishing.

A media fetch that fails because skit's own tunnel died or never served the file is `tunnel_failed`,
not Meta's `media_unreachable` or `media_rejected`.
"""

import time
from typing import Any, Literal

from ..core.errors import InvalidRequest, SkitError, TimedOut
from ..core.media.tunnel import Tunnel
from .graph import Graph

LIMIT_SECONDS = {"image": 120.0, "video": 900.0}
FIRST_WAIT_SECONDS = 2.0
LONGEST_WAIT_SECONDS = 15.0
BACKOFF = 1.5

_now = time.monotonic
_sleep = time.sleep


def create(graph: Graph, path: str, *, tunnel: Tunnel, urls: list[str], **params: Any) -> str:
    """The new container's id. `urls` are the media URLs among `params`."""
    tunnel.check()
    try:
        return graph.create(path, **{key: value for key, value in params.items() if value is not None})["id"]
    except InvalidRequest as e:
        raise _blamed(e, tunnel, urls) from e


def wait(
    graph: Graph,
    container: str,
    *,
    kind: Literal["image", "video"],
    tunnel: Tunnel,
    urls: list[str],
    check: str,
) -> None:
    """Return once the container is FINISHED. `check` is the command that shows whether a post went out."""
    deadline = _now() + LIMIT_SECONDS[kind]
    delay = FIRST_WAIT_SECONDS
    while True:
        data = graph.get(f"/{container}", fields="status_code,status")
        code, status = data.get("status_code"), data.get("status")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise _blamed(
                InvalidRequest(
                    f"Meta could not process the {kind}: {status or code}. Check the file meets Meta's requirements.",
                    reason="media_rejected",
                    details={"status": status or code, "container": container, "final": True},
                ),
                tunnel,
                urls,
            )
        if _now() + delay > deadline:
            minutes = f"{LIMIT_SECONDS[kind] / 60:g}"
            raise TimedOut(
                f"Meta was still processing the {kind} after {minutes} min, so skit stopped waiting and published "
                f"nothing. Look at `{check}` before rerunning.",
                reason="container_abandoned",
                details={"container": container, "check": check},
            )
        _sleep(delay)
        delay = min(delay * BACKOFF, LONGEST_WAIT_SECONDS)


def _blamed(error: SkitError, tunnel: Tunnel, urls: list[str]) -> SkitError:
    if error.reason in ("media_unreachable", "media_rejected") and any(tunnel.lost(url) for url in urls):
        return tunnel.failure(error)
    return error
