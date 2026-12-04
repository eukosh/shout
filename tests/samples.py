"""One sample call per MCP tool method, with the Graph responses it needs.

The surface test runs each one and validates the output against the tool's published schema,
so every new method needs an entry here.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from .fakes import IG_ID, FakeGraph, graph_page, ig_comment, ig_media, ig_user

GRAPH = "graph.facebook.com/v26.0"
MEDIA = f"{GRAPH}/{IG_ID}/media"
POST = "17900000000000001"
COMMENT = "17950000000000001"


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
    ("ig_comment_read", "list"): Sample(
        lambda graph: graph.on("GET", f"{GRAPH}/{POST}/comments", graph_page([ig_comment()], after="A")),
        {"post": POST, "limit": 1},
    ),
    ("ig_comment_read", "replies"): Sample(
        lambda graph: graph.on("GET", f"{GRAPH}/{COMMENT}/replies", graph_page([ig_comment("2", parent_id=COMMENT)])),
        {"comment": COMMENT},
    ),
    ("ig_comment_write", "create"): Sample(
        lambda graph: (
            graph.on("POST", f"{GRAPH}/{POST}/comments", {"id": "3"}),
            graph.on("GET", f"{GRAPH}/3", ig_comment("3")),
        ),
        {"post": POST, "text": "Thanks!"},
    ),
    ("ig_comment_write", "reply"): Sample(
        lambda graph: (
            graph.on("POST", f"{GRAPH}/{COMMENT}/replies", {"id": "4"}),
            graph.on("GET", f"{GRAPH}/4", {}, status=400),
        ),
        {"comment": COMMENT, "text": "Thank you"},
    ),
    ("ig_comment_write", "hide"): Sample(
        lambda graph: (
            graph.on("POST", f"{GRAPH}/{COMMENT}", {"success": True}),
            graph.on("GET", f"{GRAPH}/{COMMENT}", ig_comment(hidden=True)),
        ),
        {"comment": COMMENT},
    ),
    ("ig_comment_write", "unhide"): Sample(
        lambda graph: (
            graph.on("POST", f"{GRAPH}/{COMMENT}", {"success": True}),
            graph.on("GET", f"{GRAPH}/{COMMENT}", ig_comment()),
        ),
        {"comment": COMMENT},
    ),
}
