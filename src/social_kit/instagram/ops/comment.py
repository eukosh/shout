from typing import Literal

from ...core import assets, pages
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.pages import edge
from .. import PLATFORM, graph
from ..models import Comment
from .post import post_id

FIELDS = "id,text,username,timestamp,like_count,hidden"
PAGE_CAP = 50
EDGES = {"newest": "comments", "top": "ordered_comments"}


@operation(
    platform=PLATFORM,
    noun="comment",
    verb="list",
    safety="read",
    scopes=("instagram_basic", "instagram_manage_comments", "pages_read_engagement"),
    paginated=True,
)
def list_comments(
    post: str, *, order: Literal["newest", "top"] = "newest", limit: int = 25, cursor: str | None = None
) -> pages.Listing[Comment]:
    """Top-level comments on a post.

    Args:
        post: The post's id, or your own post's link or shortcode.
        order: newest first, or top: as Instagram shows them, most relevant first.
        limit: How many comments, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
    """
    asset = assets.current()
    target = post_id(post)
    fetch = edge(graph, f"/{target}/{EDGES[order]}", fields=FIELDS)
    read = pages.read(
        fetch, listing=f"instagram comment list {order} {target}", limit=limit, cursor=cursor, cap=PAGE_CAP
    )
    acting = ActingAsset.of(asset)
    return pages.Listing(
        items=[Comment.model_validate({**item, "post_id": target, "asset": acting}) for item in read.items],
        next_cursor=read.next_cursor,
    )
