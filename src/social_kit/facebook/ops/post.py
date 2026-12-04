import re
from datetime import datetime
from typing import Literal

from ...core import assets, links, pages, times
from ...core.assets import Asset
from ...core.errors import InvalidRequest, NotFound
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.pages import edge
from .. import PLATFORM, graph
from ..models import Post, Reactions

POST_FIELDS = "id,message,created_time,permalink_url,status_type,full_picture,is_published,scheduled_publish_time"
VIDEO_FIELDS = "id,description,title,created_time,permalink_url,picture,length"
PAGE_CAP = 100
"""The most posts one request asks for (Meta's documented maximum on the feed edges)."""
SCOPES = ("pages_read_engagement", "pages_read_user_content")
SITE = "https://www.facebook.com"
KINDS = {"added_photos": "photo", "added_video": "video", "shared_story": "link"}
"""Meta's status_type to skit's kind; anything else is a text post."""
REACTIONS = {"like": "LIKE", "love": "LOVE", "wow": "WOW", "haha": "HAHA", "sad": "SORRY", "angry": "ANGRY"}
"""skit's name for each reaction type, and Meta's (Meta documents Sad as SORRY)."""
REACTION_FIELDS = ",".join(
    f"reactions.type({kind}).limit(0).summary(total_count).as(reactions_{name})" for name, kind in REACTIONS.items()
)
SITES = ("facebook.com",)
NUMBER = re.compile(r"\d+")
POST_ID = re.compile(r"\d+(_\d+)?")
NO_ID = (
    "Share links and pfbid links carry no id Meta's API takes. Run `skit fb post list` and use the id it shows, "
    "or a link with the number in it (/posts/, story_fbid=, /reel/, /videos/, /photo?fbid=)."
)


@operation(platform=PLATFORM, noun="post", verb="list", safety="read", scopes=SCOPES, paginated=True)
def list_posts(
    *,
    scheduled: bool = False,
    limit: int = 25,
    cursor: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> pages.Listing[Post]:
    """Your Page's posts and reels, newest first.

    Args:
        scheduled: Your scheduled posts instead, which are not out yet.
        limit: How many posts, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
        since: Only posts published from then: ISO date or datetime (naive is local time), or a span back like 12h, 3d, 2w.
        until: Only posts published before then, in the same forms as since.
    """
    asset = assets.current()
    if scheduled:
        if since or until:
            raise InvalidRequest("since and until apply to published posts only. Leave them out with scheduled.")
        fetch = edge(graph, f"/{asset.id}/scheduled_posts", fields=POST_FIELDS)
        listing = "facebook post list --scheduled"
    else:
        start, end = (None if value is None else times.parse(value) for value in (since, until))
        if start and end and start >= end:
            raise InvalidRequest("since must be before until.")
        fetch = _published(asset.id, start, end)
        listing = "facebook post list"
    read = pages.read(fetch, listing=listing, limit=limit, cursor=cursor, cap=PAGE_CAP)
    return pages.Listing(items=[to_post(item, asset) for item in read.items], next_cursor=read.next_cursor)


SOURCES = {"posts": ("published_posts", POST_FIELDS), "reels": ("video_reels", VIDEO_FIELDS)}


def _published(page_id: str, since: datetime | None, until: datetime | None) -> pages.Fetch:
    """Posts and reels merged newest first.

    Meta pages each edge on its own, so the merge pages by time instead: a page resumes `until` the time of
    the oldest item it returned, skipping the ids already returned at that time. An edge is done once it has
    nothing further and every item it gave was returned.
    """

    def fetch(resume: pages.Resume | None, count: int) -> pages.Page[dict]:
        resume = resume or {}
        before = resume.get("until", until and int(until.timestamp()))
        skip, done = set(resume.get("skip", [])), set(resume.get("done", []))
        found: list[tuple[str, dict]] = []
        more: dict[str, bool] = {}
        for source, (path, fields) in SOURCES.items():
            if source in done:
                continue
            data = graph.get(
                f"/{page_id}/{path}",
                fields=fields,
                limit=min(count + len(skip), PAGE_CAP),
                **({"since": int(since.timestamp())} if since else {}),
                **({"until": before} if before is not None else {}),
            )
            more[source] = bool((data.get("paging") or {}).get("next"))
            found += [(source, item) for item in data.get("data") or [] if item["id"] not in skip]
        found.sort(key=lambda pair: (_created(pair[1]), pair[1]["id"]), reverse=True)
        taken, left = found[:count], found[count:]
        done |= {source for source, has_more in more.items() if not has_more and all(s != source for s, _ in left)}
        if done >= set(SOURCES) or not taken:
            return pages.Page([item for _, item in taken], None)
        oldest = int(_created(taken[-1][1]).timestamp())
        at_oldest = [item["id"] for _, item in taken if int(_created(item).timestamp()) == oldest]
        carried = list(skip) if before == oldest else []
        return pages.Page(
            [item for _, item in taken],
            {"until": oldest, "skip": sorted({*carried, *at_oldest}), "done": sorted(done)},
        )

    return fetch


def _created(item: dict) -> datetime:
    return datetime.strptime(item["created_time"], "%Y-%m-%dT%H:%M:%S%z")


@operation(platform=PLATFORM, noun="post", verb="get", safety="read", scopes=SCOPES)
def get_post(post: str) -> Post:
    """One of your Page's posts or reels, with its reaction counts by type.

    Args:
        post: The post's id (PAGEID_POSTID or the bare post id), a reel's or video's id, or a Facebook link with the number in it: /posts/, story_fbid=, /reel/, /videos/, /photo?fbid=. Share and pfbid links carry none: take the id from `post list`.
    """
    asset = assets.current()
    found, kind = node(post)
    fields = POST_FIELDS if kind == "post" else VIDEO_FIELDS
    data = graph.get(f"/{found}", fields=f"{fields},{REACTION_FIELDS}")
    counts = {
        name: ((data.get(f"reactions_{name}") or {}).get("summary") or {}).get("total_count") for name in REACTIONS
    }
    return to_post(data, asset).model_copy(update={"reactions": Reactions.model_validate(counts)})


Node = tuple[str, Literal["post", "video"]]


def node(post: str) -> Node:
    """Where a post given by id or link lives: a Page post's PAGEID_POSTID, or a reel's or video's id.

    A bare number may be either, so Meta is asked for its type.
    """
    found, hint = _parse(post)
    if "_" in found:
        return found, "post"
    if hint == "video":
        return found, "video"
    if hint == "photo":
        return _photo_post(found), "post"
    page = assets.current().id
    try:
        data = graph.get(f"/{found}", metadata=1, fields="id")
    except NotFound:
        return f"{page}_{found}", "post"
    kind = (data.get("metadata") or {}).get("type")
    if kind == "video":
        return found, "video"
    if kind == "photo":
        return _photo_post(found), "post"
    found = str(data.get("id") or found)
    return (found if "_" in found else f"{page}_{found}"), "post"


def _photo_post(photo: str) -> str:
    data = graph.get(f"/{photo}", fields="page_story_id")
    return data.get("page_story_id") or f"{assets.current().id}_{photo}"


def _parse(post: str) -> tuple[str, Literal["photo", "video"] | None]:
    """The id in a post id or link, and what the link says it is."""
    given = post.strip()
    if POST_ID.fullmatch(given):
        return given, None
    if given.lower().startswith("pfbid"):
        raise InvalidRequest(NO_ID)
    found = links.parts(given, sites=SITES)
    if found is None:
        raise InvalidRequest(f"{given!r} is not a Facebook post id or link.")
    segments, query = found
    words = [segment.lower() for segment in segments]
    if words[:1] == ["share"] or any(value.lower().startswith("pfbid") for value in [*segments, *query.values()]):
        raise InvalidRequest(NO_ID)
    if NUMBER.fullmatch(story := query.get("story_fbid", "")):
        page = query.get("id", "")
        return (f"{page}_{story}" if NUMBER.fullmatch(page) else story), None
    if words[-1:] in (["photo"], ["photo.php"]) and NUMBER.fullmatch(fbid := query.get("fbid", "")):
        return fbid, "photo"
    for word, hint in (("posts", None), ("reel", "video"), ("videos", "video")):
        if word in words:
            after = segments[words.index(word) + 1 :]
            if number := next((segment for segment in after if NUMBER.fullmatch(segment)), None):
                return number, hint
    raise InvalidRequest(f"{given!r} is not a link to a Facebook post. Run `skit fb post list` for the post's id.")


def to_post(data: dict, asset: Asset) -> Post:
    """A post or a video node (reel or video) as Graph returns it; only post ids hold an underscore."""
    if "_" in data["id"]:
        kind = KINDS.get(data.get("status_type") or "", "text")
        fields = {"picture": data.get("full_picture")}
        url = data.get("permalink_url") or f"{SITE}/{data['id']}"
    else:
        permalink = data.get("permalink_url")
        if permalink and permalink.startswith("/"):
            permalink = f"{SITE}{permalink}"
        kind = "video" if permalink and "/videos/" in permalink else "reel"
        fields = {"message": data.get("description"), "permalink_url": permalink}
        url = permalink or f"{SITE}/reel/{data['id']}/"
    return Post.model_validate({**data, **fields, "kind": kind, "url": url, "asset": ActingAsset.of(asset)})
