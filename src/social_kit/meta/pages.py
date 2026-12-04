"""Graph edges as page readers for `core.pages`: Meta's `paging.next` link is where the next page resumes."""

from typing import Any

import httpx

from ..core import pages
from ..core.errors import SkitError
from .graph import Graph

# Sent on every request anyway, so not part of where a page resumes.
_OWN_PARAMS = {"access_token", "appsecret_proof", "limit", "fields"}


def edge(graph: Graph, path: str, **params: Any) -> pages.Fetch:
    """Reads `path` page by page; `params` that aren't None go on every request."""
    params = {key: value for key, value in params.items() if value is not None}

    def fetch(resume: pages.Resume | None, count: int) -> pages.Page[dict]:
        try:
            data = graph.get(path, **{**params, **(resume or {}), "limit": count})
        except SkitError as e:
            if resume is not None and e.details.get("meta", {}).get("code") == 100:
                raise pages.invalid_cursor("is no longer valid") from e
            raise
        return pages.Page(data.get("data") or [], _resume(data))

    return fetch


def _resume(data: dict) -> pages.Resume | None:
    """The query of `paging.next` (cursor or time bounds); None when Meta says nothing follows."""
    link = (data.get("paging") or {}).get("next")
    if not link:
        return None
    return {key: value for key, value in httpx.URL(link).params.items() if key not in _OWN_PARAMS}
