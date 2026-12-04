"""Publishing on Threads in one go: a container per media item and one for the post, wait for each, publish.

Shared by posts and replies. Containers, their 24 h expiry and the separate publish step stay hidden.
"""

from dataclasses import dataclass
from typing import Literal

from ..core import assets, inputs
from ..core import media as media_slot
from ..core.errors import InvalidRequest, NetworkError
from ..core.media import Media
from ..core.media.tunnel import Tunnel
from ..meta import containers
from . import graph

CAROUSEL_MAX = 20
TOPIC_MAX = 50
WhoCanReply = Literal["everyone", "following", "followers", "mentioned", "author"]
REPLY_CONTROL = {
    "everyone": "everyone",
    "following": "accounts_you_follow",
    "followers": "followers_only",
    "mentioned": "mentioned_only",
    "author": "parent_post_author_only",
}


@dataclass(frozen=True)
class Published:
    id: str
    kind: Literal["text", "image", "video", "carousel"]


def publish(
    media: list[str] | None,
    *,
    text: str | None,
    text_file: str | None,
    alt_text: list[str] | None,
    topic: str | None,
    link: str | None,
    who_can_reply: WhoCanReply | None,
    check: str,
    **extra: str,
) -> Published:
    """Everything is checked before any call. `check` is the command that shows whether it went out;
    `extra` are further parameters of the post's own container (e.g. `reply_to_id`)."""
    values, given = list(media or ()), list(alt_text or ())
    body = inputs.text(text, text_file) if not values or text is not None or text_file is not None else None
    _check_options(values, given, topic, link)
    alts = [alt or None for alt in given] + [None] * (len(values) - len(given))
    asset = assets.current()
    items = media_slot.items(values)
    own = {
        "text": body,
        "topic_tag": topic,
        "link_attachment": link,
        "reply_control": REPLY_CONTROL[who_can_reply] if who_can_reply else None,
        **extra,
    }
    with Tunnel() as tunnel:
        urls = tunnel.urls(items)

        def container(**params: str | None) -> str:
            return containers.create(graph, f"/{asset.id}/threads", tunnel=tunnel, urls=urls, **params)

        def wait(made: str, kind: Literal["image", "video"]) -> None:
            containers.wait(graph, made, kind=kind, tunnel=tunnel, urls=urls, check=check)

        if len(items) > 1:
            children = [
                container(**_media(item, url), is_carousel_item="true", alt_text=alt)
                for item, url, alt in zip(items, urls, alts, strict=True)
            ]
            for child, item in zip(children, items, strict=True):
                wait(child, item.kind)
            made, kind = container(media_type="CAROUSEL", children=",".join(children), **own), "carousel"
            wait(made, "image")  # the carousel itself gets the image limit once its children are done
        elif items:
            made, kind = container(**_media(items[0], urls[0]), alt_text=alts[0], **own), items[0].kind
            wait(made, items[0].kind)
        else:
            made, kind = container(media_type="TEXT", **own), "text"
            wait(made, "image")
        try:
            published = graph.post(f"/{asset.id}/threads_publish", creation_id=made)["id"]
        except NetworkError as e:
            raise NetworkError(str(e), reason=e.reason, details={**e.details, "check": check}) from e
    return Published(published, kind)


def _check_options(values: list[str], alts: list[str], topic: str | None, link: str | None) -> None:
    if len(values) > CAROUSEL_MAX:
        raise InvalidRequest(f"A carousel takes at most {CAROUSEL_MAX} items; got {len(values)}.")
    if alts and not values:
        raise InvalidRequest("An alt text describes media, and this has none. Leave out --alt-text.")
    if len(alts) > len(values):
        raise InvalidRequest(
            f"There are {len(alts)} alt texts for {len(values)} media items: give at most one alt text per item, "
            "in the items' order."
        )
    if topic is not None and not (1 <= len(topic) <= TOPIC_MAX and not {".", "&"} & set(topic)):
        raise InvalidRequest(f"A topic is 1 to {TOPIC_MAX} characters, without . or &; got {topic!r}.")
    if link is not None and values:
        raise InvalidRequest("A link card goes on text posts only. Leave out the media or --link.")


def _media(item: Media, url: str) -> dict[str, str]:
    if item.kind == "video":
        return {"media_type": "VIDEO", "video_url": url}
    return {"media_type": "IMAGE", "image_url": url}
