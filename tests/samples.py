"""One sample call per MCP tool method, with the Graph responses it needs.

The surface test runs each one and validates the output against the tool's published schema,
so every new method needs an entry here.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from .fakes import IG_ID, FakeGraph, graph_page, ig_media, ig_user

MEDIA = f"graph.facebook.com/v26.0/{IG_ID}/media"


@dataclass(frozen=True)
class Sample:
    answer: Callable[[FakeGraph], None]
    arguments: dict = field(default_factory=dict)


SAMPLES: dict[tuple[str, str], Sample] = {
    ("ig_profile_read", "get"): Sample(lambda graph: graph.on("GET", f"graph.facebook.com/v26.0/{IG_ID}", ig_user())),
    ("ig_post_read", "list"): Sample(
        lambda graph: graph.on("GET", MEDIA, graph_page([ig_media(), ig_media("2", "B", caption=None)], after="A")),
        {"limit": 2},
    ),
    ("ig_post_read", "get"): Sample(
        lambda graph: graph.on("GET", MEDIA, graph_page([ig_media(media_type="CAROUSEL_ALBUM")])),
        {"post": "https://www.instagram.com/p/DA1bC2dE3fG/"},
    ),
}
