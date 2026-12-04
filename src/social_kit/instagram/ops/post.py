import re

from ...core import assets, links, pages, times
from ...core.assets import Asset
from ...core.errors import InvalidRequest, NotFound
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.pages import edge
from .. import PLATFORM, graph
from ..models import Post

FIELDS = (
    "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,shortcode,timestamp,"
    "like_count,comments_count,is_comment_enabled"
)
SITES = ("instagram.com",)
POST_PATHS = ("p", "reel", "reels", "tv")
SHORTCODE = re.compile(r"[A-Za-z0-9_-]+")
PAGE_CAP = 100
"""The most posts one /media request asks for."""
SCOPES = ("instagram_basic", "pages_read_engagement")


@operation(platform=PLATFORM, noun="post", verb="list", safety="read", scopes=SCOPES, paginated=True)
def list_posts(
    *, limit: int = 25, cursor: str | None = None, since: str | None = None, until: str | None = None
) -> pages.Listing[Post]:
    """Your posts, newest first: photos, reels and carousels.

    Args:
        limit: How many posts, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
        since: Only posts published from then: ISO date or datetime (naive is local time), or a span back like 12h, 3d, 2w.
        until: Only posts published before then, in the same forms as since.
    """
    asset = assets.current()
    start, end = (None if value is None else times.parse(value) for value in (since, until))
    if start and end and start >= end:
        raise InvalidRequest("since must be before until.")
    fetch = edge(
        graph,
        f"/{asset.id}/media",
        fields=FIELDS,
        since=start and int(start.timestamp()),
        until=end and int(end.timestamp()),
    )
    listing = pages.read(fetch, listing="instagram post list", limit=limit, cursor=cursor, cap=PAGE_CAP)
    return pages.Listing(items=[_post(item, asset) for item in listing.items], next_cursor=listing.next_cursor)


@operation(platform=PLATFORM, noun="post", verb="get", safety="read", scopes=SCOPES)
def get_post(post: str) -> Post:
    """One of your posts by id, link or shortcode.

    A link (/p/, /reel/, /tv/) or shortcode is found by reading your posts newest first.

    Args:
        post: The post's id, its link, or the shortcode from its link.
    """
    asset = assets.current()
    code = _shortcode(post)
    if code is None:
        return _post(graph.get(f"/{post.strip()}", fields=FIELDS), asset)
    return _find(code, asset)


def post_id(post: str) -> str:
    """The id of a post given by id, or of your own post given by link or shortcode."""
    code = _shortcode(post)
    return post.strip() if code is None else _find(code, assets.current()).id


def _shortcode(post: str) -> str | None:
    """The shortcode a post is given by; None when it is given by id."""
    given = post.strip()
    code = links.post_code(given, sites=SITES, kinds=POST_PATHS)
    if code is None and given.isdigit():
        return None
    if code is None and not SHORTCODE.fullmatch(given):
        raise InvalidRequest(f"{given!r} is not a post id, link or shortcode.")
    return code or given


def _find(code: str, asset: Asset) -> Post:
    read = 0
    for item in pages.every(edge(graph, f"/{asset.id}/media", fields=FIELDS), cap=PAGE_CAP):
        read += 1
        if code in (item.get("shortcode"), links.post_code(item.get("permalink") or "", sites=SITES, kinds=POST_PATHS)):
            return _post(item, asset)
    raise NotFound(
        f"None of your {read} posts has the shortcode {code}. Only your own posts are found by link or shortcode; "
        "pass anyone else's post by id."
    )


def _post(data: dict, asset: Asset) -> Post:
    if data.get("media_type") == "CAROUSEL_ALBUM":
        kind = "carousel"
    elif data.get("media_product_type") == "REELS" or data.get("media_type") == "VIDEO":
        kind = "reel"
    else:
        kind = "photo"
    url = data.get("permalink") or f"https://www.instagram.com/p/{data['shortcode']}/"
    return Post.model_validate({**data, "kind": kind, "url": url, "asset": ActingAsset.of(asset)})
