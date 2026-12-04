import re

from ...core import assets, insights, links, pages, times
from ...core import deletes as core_deletes
from ...core import media as media_slot
from ...core.assets import Asset
from ...core.errors import InvalidRequest, NetworkError, NotFound, SkitError
from ...core.insights import Insights
from ...core.media.tunnel import Tunnel
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta import containers
from ...meta.pages import edge
from .. import PLATFORM, deletes, discovery, graph
from .. import insights as ig_insights
from ..models import Broadcast, Deleted, Post, WrittenPost

FIELDS = (
    "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,shortcode,timestamp,"
    "like_count,comments_count,is_comment_enabled"
)
OTHERS_FIELDS = (
    "id,caption,media_type,media_product_type,media_url,permalink,timestamp,like_count,comments_count,username"
)
"""Posts of other accounts: no shortcode (business discovery refuses it) or comment switch."""
KIND_FIELDS = "media_product_type,media_type"
SITES = ("instagram.com",)
POST_PATHS = ("p", "reel", "reels", "tv")
SHORTCODE = re.compile(r"[A-Za-z0-9_-]+")
PAGE_CAP = 100
"""The most posts one /media request asks for."""
SCOPES = ("instagram_basic", "pages_read_engagement")
PUBLISH_SCOPES = (*SCOPES, "instagram_content_publish")
CHECK = "skit ig post list --limit 3"
"""Shows whether a publish whose outcome is unknown went out."""


@operation(
    platform=PLATFORM,
    noun="post",
    verb="list",
    safety="read",
    scopes=SCOPES,
    paginated=True,
)
def list_posts(
    user: str | None = None,
    *,
    collab: bool = False,
    limit: int = 25,
    cursor: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> pages.Listing[Post]:
    """Posts, newest first: photos, reels and carousels. Yours, another account's, or others' you collaborate on.

    Another account's posts come through business discovery: Business and Creator accounts only.

    Args:
        user: Another account's @username or profile link. Omit for your own posts.
        collab: Posts by other accounts that you accepted as a collaborator on.
        limit: How many posts, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
        since: Only posts published from then: ISO date or datetime (naive is local time), or a span back like 12h, 3d, 2w. Your own posts only.
        until: Only posts published before then, in the same forms as since. Your own posts only.
    """
    asset = assets.current()
    if user is not None and collab:
        raise InvalidRequest("Pass a user or collab, not both.")
    if (user is not None or collab) and (since or until):
        raise InvalidRequest("since and until apply to your own posts only.")
    if user is not None:
        name = links.username(user, sites=SITES)
        fetch, listing = discovery.media(name, OTHERS_FIELDS), f"instagram post list @{name}"
    elif collab:
        fetch = edge(graph, f"/{asset.id}/collaborative_media", fields=f"{OTHERS_FIELDS},thumbnail_url")
        listing = "instagram post list --collab"
    else:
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
        listing = "instagram post list"
    read = pages.read(fetch, listing=listing, limit=limit, cursor=cursor, cap=PAGE_CAP)
    return pages.Listing(items=[to_post(item, asset) for item in read.items], next_cursor=read.next_cursor)


@operation(
    platform=PLATFORM,
    noun="post",
    verb="tagged",
    safety="read",
    scopes=(*SCOPES, "instagram_manage_comments"),
    paginated=True,
)
def tagged_posts(*, limit: int = 25, cursor: str | None = None) -> pages.Listing[Post]:
    """Posts other accounts tagged you in. Private accounts' posts are left out.

    Args:
        limit: How many posts, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
    """
    asset = assets.current()
    fetch = edge(graph, f"/{asset.id}/tags", fields=OTHERS_FIELDS, cursors=True)
    read = pages.read(fetch, listing="instagram post tagged", limit=limit, cursor=cursor, cap=PAGE_CAP)
    return pages.Listing(items=[to_post(item, asset) for item in read.items], next_cursor=read.next_cursor)


@operation(platform=PLATFORM, noun="post", verb="live", safety="read", scopes=SCOPES)
def live_broadcasts() -> pages.Listing[Broadcast]:
    """Your live video broadcasting right now, if any. The API can't start one."""
    asset = assets.current()
    data = graph.get(f"/{asset.id}/live_media", fields="id,username")
    # Meta documents a `data` list but its sample answers with the one broadcast itself.
    found = data["data"] if "data" in data else [data] if data.get("id") else []
    return pages.Listing(items=[_broadcast(item, asset) for item in found])


def _broadcast(data: dict, asset: Asset) -> Broadcast:
    username = data.get("username")
    url = f"https://www.instagram.com/{username}/live/" if username else None
    return Broadcast.model_validate({**data, "url": url, "asset": ActingAsset.of(asset)})


@operation(platform=PLATFORM, noun="post", verb="get", safety="read", scopes=SCOPES)
def get_post(post: str) -> Post:
    """One of your posts by id, link or shortcode.

    A link (/p/, /reel/, /tv/) or shortcode is found by reading your posts newest first.

    Args:
        post: The post's id, its link, or the shortcode from its link.
    """
    asset = assets.current()
    code = _code(post)
    if code is None:
        return to_post(graph.get(f"/{post.strip()}", fields=FIELDS), asset)
    return _find(code, asset)


@operation(platform=PLATFORM, noun="post", verb="create", safety="write", pacing="publish", scopes=PUBLISH_SCOPES)
def create_post(
    media: list[str],
    *,
    caption: str | None = None,
    alt_text: str | None = None,
    ai_generated: bool = False,
) -> WrittenPost:
    """Publish a photo to your grid.

    A local file reaches Meta through a temporary Cloudflare Quick Tunnel that lasts only this command
    (needs cloudflared installed); a URL must be public. HEIC is refused: convert it to JPEG first.

    Args:
        media: The photo: a local file, or a URL starting with http:// or https://.
        caption: The caption: up to 2,200 characters, 30 hashtags and 20 @mentions.
        alt_text: Text describing the photo for people using screen readers.
        ai_generated: Label the post as made or edited with AI.
    """
    asset = assets.current()
    items = media_slot.items(media)
    if len(items) != 1 or items[0].kind != "image":
        raise InvalidRequest("skit publishes a single photo for now; reels and carousels aren't supported yet.")
    with Tunnel() as tunnel:
        urls = tunnel.urls(items)
        container = containers.create(
            graph,
            f"/{asset.id}/media",
            tunnel=tunnel,
            urls=urls,
            image_url=urls[0],
            caption=caption,
            alt_text=alt_text,
            is_ai_generated="true" if ai_generated else None,
        )
        containers.wait(graph, container, kind="image", tunnel=tunnel, urls=urls, check=CHECK)
        try:
            published = graph.post(f"/{asset.id}/media_publish", creation_id=container)["id"]
        except NetworkError as e:
            raise NetworkError(str(e), reason=e.reason, details={**e.details, "check": CHECK}) from e
    try:
        return to_post(graph.get(f"/{published}", fields=FIELDS), asset, WrittenPost)
    except SkitError:
        return WrittenPost(
            id=published,
            kind="photo",
            caption=caption,
            url=f"https://www.instagram.com/{asset.username or ''}",
            asset=ActingAsset.of(asset),
            note="Published, but reading it back failed, so url is your profile. `skit ig post list` shows it.",
        )


@operation(
    platform=PLATFORM,
    noun="post",
    verb="delete",
    safety="delete",
    scopes=("instagram_basic", "instagram_manage_contents"),
)
def delete_post(post: str, *, confirm: str | None = None) -> Deleted:
    """Delete one of your posts: a photo, a reel or a whole carousel.

    Without confirm it deletes nothing and stops (confirmation_required) with what it would delete and the
    exact call that deletes it. A post already gone is success, with already_gone.

    Args:
        post: The post's id, its link, or the shortcode from its link.
        confirm: The post's id, once the user agreed to delete it.
    """
    asset = assets.current()
    target = post_id(post)
    return deletes.delete(
        target,
        confirm,
        names={post.strip(), *filter(None, [_code(post)])},
        fields=FIELDS,
        plan=lambda data: _deleted(to_post(data, asset)),
    )


def _deleted(post: Post) -> Deleted:
    return Deleted(
        id=post.id,
        kind=post.kind,
        text=core_deletes.preview(post.caption),
        url=post.url,
        timestamp=post.timestamp,
        asset=post.asset,
    )


def post_id(post: str) -> str:
    """The id of a post given by id, or of your own post given by link or shortcode."""
    code = _code(post)
    return post.strip() if code is None else _find(code, assets.current()).id


def _code(post: str) -> str | None:
    """The shortcode of a post link or bare shortcode; None for a post id."""
    given = post.strip()
    code = links.post_code(given, sites=SITES, kinds=POST_PATHS)
    if code is None and given.isdigit():
        return None
    if code is None and not SHORTCODE.fullmatch(given):
        raise InvalidRequest(f"{given!r} is not a post id, link or shortcode.")
    return code or given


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
    media_id = post_id(post)
    breakdowns = list(breakdown or ())
    default = list(dict.fromkeys([*ig_insights.PHOTO_DEFAULT, *ig_insights.REEL_DEFAULT]))
    names = insights.choose(metric, default, breakdowns, ig_insights.POST)
    split = {"breakdown": ",".join(breakdowns)} if breakdowns else {}
    expansion = f"insights.metric({','.join(names)})" + "".join(f".{key}({value})" for key, value in split.items())
    with ig_insights.refusals(names, ig_insights.POST, "ig post insights"):
        try:
            data = graph.get(f"/{media_id}", fields=f"{KIND_FIELDS},{expansion}")
            entries = (data.get("insights") or {}).get("data") or []
        except SkitError as e:
            # Expansion drops metrics that don't fit the kind on a list; on one post Meta may refuse instead.
            if metric or ig_insights.meta_code(e) != 100 or "media product type" not in str(e):
                raise
            data = graph.get(f"/{media_id}", fields=KIND_FIELDS)
            names = insights.choose(None, _defaults(data), breakdowns, ig_insights.POST)
            entries = graph.get(f"/{media_id}/insights", metric=",".join(names), **split).get("data") or []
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


def _find(code: str, asset: Asset) -> Post:
    read = 0
    for item in pages.every(edge(graph, f"/{asset.id}/media", fields=FIELDS), cap=PAGE_CAP):
        read += 1
        if code in (item.get("shortcode"), links.post_code(item.get("permalink") or "", sites=SITES, kinds=POST_PATHS)):
            return to_post(item, asset)
    raise NotFound(
        f"None of your {read} posts has the shortcode {code}. Only your own posts are found by link or shortcode; "
        "pass anyone else's post by id."
    )


def to_post[T: Post](data: dict, asset: Asset, model: type[T] = Post) -> T:
    """A post as Graph returns it, anyone's: needs `permalink` or `shortcode` for its url."""
    url = data.get("permalink") or f"https://www.instagram.com/p/{data['shortcode']}/"
    return model.model_validate({**data, "kind": _kind(data), "url": url, "asset": ActingAsset.of(asset)})


def _kind(data: dict) -> str:
    """From the post's KIND_FIELDS."""
    if data.get("media_type") == "CAROUSEL_ALBUM":
        return "carousel"
    if data.get("media_product_type") == "REELS" or data.get("media_type") == "VIDEO":
        return "reel"
    return "photo"
