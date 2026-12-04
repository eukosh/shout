"""One sample call per MCP tool method, with the Graph responses it needs.

The surface test runs each one and validates the output against the tool's published schema,
so every new method needs an entry here.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from .fakes import IG_ID, FakeGraph, ig_user


@dataclass(frozen=True)
class Sample:
    answer: Callable[[FakeGraph], None]
    arguments: dict = field(default_factory=dict)


SAMPLES: dict[tuple[str, str], Sample] = {
    ("ig_profile_read", "get"): Sample(lambda graph: graph.on("GET", f"graph.facebook.com/v26.0/{IG_ID}", ig_user())),
}
