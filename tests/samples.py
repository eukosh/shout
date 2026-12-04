"""Sample calls per MCP tool method (at least one each), with the Graph responses they need.

The surface test runs each one and validates the output against the tool's published schema,
so every new method needs an entry here. A third key part names another sample of the same method.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from .fakes import IG_ID, FakeGraph, account_insight, graph_page, ig_media, ig_user, media_insight, series_insight

GRAPH = "graph.facebook.com/v26.0"
MEDIA = f"{GRAPH}/{IG_ID}/media"
POST = "17900000000000009"
STORY = "17900000000000077"


@dataclass(frozen=True)
class Sample:
    answer: Callable[[FakeGraph], None]
    arguments: dict = field(default_factory=dict)


SAMPLES: dict[tuple[str, ...], Sample] = {
    ("ig_profile_read", "get"): Sample(lambda graph: graph.on("GET", f"graph.facebook.com/v26.0/{IG_ID}", ig_user())),
    ("ig_post_read", "list"): Sample(
        lambda graph: graph.on("GET", MEDIA, graph_page([ig_media(), ig_media("2", "B", caption=None)], after="A")),
        {"limit": 2},
    ),
    ("ig_post_read", "get"): Sample(
        lambda graph: graph.on("GET", MEDIA, graph_page([ig_media(media_type="CAROUSEL_ALBUM")])),
        {"post": "https://www.instagram.com/p/DA1bC2dE3fG/"},
    ),
    ("ig_profile_read", "insights"): Sample(
        lambda graph: graph.on(
            "GET",
            f"{GRAPH}/{IG_ID}/insights",
            {
                "data": [
                    account_insight("reach", 12),
                    account_insight("views", 30, (["follow_type"], [(["FOLLOWER"], 9)])),
                ]
            },
        ),
        {"metric": ["reach", "views", "follows_and_unfollows"], "breakdown": ["follow_type"]},
    ),
    ("ig_profile_read", "insights", "daily"): Sample(
        lambda graph: graph.on(
            "GET", f"{GRAPH}/{IG_ID}/insights", {"data": [series_insight("reach", ("2026-11-03T08:00:00+0000", 4))]}
        ),
        {"metric": ["reach"], "daily": True, "since": "3d"},
    ),
    ("ig_post_read", "insights"): Sample(
        lambda graph: graph.on(
            "GET",
            f"{GRAPH}/{POST}",
            {
                "media_product_type": "REELS",
                "media_type": "VIDEO",
                "insights": {"data": [media_insight(POST, "reach", 7)]},
            },
        ),
        {"post": POST},
    ),
    ("ig_story_read", "insights"): Sample(
        lambda graph: graph.on("GET", f"{GRAPH}/{STORY}/insights", {"data": [media_insight(STORY, "views", 3)]}),
        {"story": STORY},
    ),
}
