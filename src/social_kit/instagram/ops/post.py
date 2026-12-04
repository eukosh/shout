import re

from ...core import assets, insights, links, pages, times
from ...core.assets import Asset
from ...core.errors import InvalidRequest, NotFound
from ...core.insights import Insights
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.errors import MetaError
from ...meta.pages import edge
from .. import PLATFORM, graph
from .. import insights as ig_insights
from ..models import Post

FIELDS = (
    "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,shortcode,timestamp,"
    "like_count,comments_count,is_comment_enabled"
)
KIND_FIELDS = "media_product_type,media_type"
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
    given = post.strip()
    code = _code(given)
    if code is None:
        return _post(graph.get(f"/{given}", fields=FIELDS), asset)
    return _find(code, asset)


@operation(platform=PLATFORM, noun="post", verb="insights", safety="read", scopes=ig_insights.SCOPES)
@insights.documented(ig_insights.POST)
def post_insights(post: str, *, metric: list[str] | None = None, breakdown: list[str] | None = None) -> Insights:
    """A post's insights over its lifetime.

    By default photos and carousels get reach, views, likes, comments, shares, saved, reposts,
    total_interactions, follows and profile_visits; reels the same up to total_interactions, then
    ig_reels_avg_watch_time, ig_reels_video_view_total_time and reels_skip_rate. facebook_views and
    crossposted_views fail on a post never shared to Facebook. Carousel items have no insights.

    Args:
        post: The post's id, its link, or the shortcode from its link.
        metric: A metric to read instead of the default set; repeat for several. Sent as typed. Known: {metrics}.
        breakdown: Split each total by this; repeat for several. With the default set, only the metrics that take it are read. Known: {breakdowns}.
    """
    asset = assets.current()
    given = post.strip()
    code = _code(given)
    post_id = given if code is None else _find(code, asset).id
    breakdowns = list(breakdown or ())
    default = list(dict.fromkeys([*ig_insights.PHOTO_DEFAULT, *ig_insights.REEL_DEFAULT]))
    names = insights.choose(metric, default, breakdowns, ig_insights.POST)
    split = {"breakdown": ",".join(breakdowns)} if breakdowns else {}
    expansion = f"insights.metric({','.join(names)})" + "".join(f".{key}({value})" for key, value in split.items())
    with ig_insights.refusals(names, ig_insights.POST, "ig post insights"):
        try:
            data = graph.get(f"/{post_id}", fields=f"{KIND_FIELDS},{expansion}")
            entries = (data.get("insights") or {}).get("data") or []
        except MetaError as e:
            # Expansion drops metrics that don't fit the kind on a list; on one post Meta may refuse instead.
            if metric or "media product type" not in e.text:
                raise
            data = graph.get(f"/{post_id}", fields=KIND_FIELDS)
            names = insights.choose(None, _defaults(data), breakdowns, ig_insights.POST)
            entries = graph.get(f"/{post_id}/insights", metric=",".join(names), **split).get("data") or []
    expected = names if metric else insights.choose(None, _defaults(data), breakdowns, ig_insights.POST)
    found = ig_insights.totals(entries, breakdowns)
    missing = [name for name in expected if name not in found]
    return Insights(
        asset=ActingAsset.of(asset),
        metrics={name: found[name] for name in expected if name in found},
        missing=missing or None,
        note="Meta left out metrics it has no value for, or that don't apply to this kind of post."
        if missing
        else None,
    )


def _defaults(data: dict) -> tuple[str, ...]:
    return ig_insights.REEL_DEFAULT if _kind(data) == "reel" else ig_insights.PHOTO_DEFAULT


def _code(given: str) -> str | None:
    """The shortcode to look up, or None for a post id."""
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
    url = data.get("permalink") or f"https://www.instagram.com/p/{data['shortcode']}/"
    return Post.model_validate({**data, "kind": _kind(data), "url": url, "asset": ActingAsset.of(asset)})


def _kind(data: dict) -> str:
    """From the post's KIND_FIELDS."""
    if data.get("media_type") == "CAROUSEL_ALBUM":
        return "carousel"
    if data.get("media_product_type") == "REELS" or data.get("media_type") == "VIDEO":
        return "reel"
    return "photo"
