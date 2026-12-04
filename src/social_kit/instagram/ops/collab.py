from ...core import assets, pages
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.pages import edge
from .. import PLATFORM, graph
from ..models import CollabInvite

PAGE_CAP = 50
"""Undocumented; Meta's default page is 10."""


@operation(platform=PLATFORM, noun="collab", verb="list", safety="read", scopes=("instagram_basic",), paginated=True)
def list_invites(*, limit: int = 25, cursor: str | None = None) -> pages.Listing[CollabInvite]:
    """Collaboration invites waiting for you: posts, reels and carousels (not stories).

    Meta allows 300 reads of invites per account a day. Posts you accepted are in `post list --collab`.

    Args:
        limit: How many invites, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
    """
    asset = assets.current()
    fetch = edge(graph, f"/{asset.id}/collaboration_invites", cursors=True)
    read = pages.read(fetch, listing="instagram collab list", limit=limit, cursor=cursor, cap=PAGE_CAP)
    acting = ActingAsset.of(asset)
    return pages.Listing(
        items=[CollabInvite.model_validate({**item, "asset": acting}) for item in read.items],
        next_cursor=read.next_cursor,
    )
