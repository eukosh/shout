import os

import httpx
import pytest

from social_kit.meta import graph

from .fakes import FakeGraph, write_app


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    """Never read the developer's real logins or app credentials."""
    for name in [*os.environ]:
        if name.startswith("SKIT_"):
            monkeypatch.delenv(name)
    config_dir = tmp_path / "config"
    monkeypatch.setenv("SKIT_CONFIG_DIR", str(config_dir))
    return config_dir


@pytest.fixture(autouse=True)
def fake_graph(monkeypatch) -> FakeGraph:
    """Every Graph call lands here; nothing reaches Meta."""
    fake = FakeGraph()
    client = httpx.Client(transport=httpx.MockTransport(fake.handle))
    monkeypatch.setattr(graph, "_client", lambda: client)
    monkeypatch.setattr(graph, "RETRY_DELAYS", (0.0, 0.0))
    return fake


@pytest.fixture
def config_dir(isolated_env):
    write_app(isolated_env)
    return isolated_env


@pytest.fixture
def registry(monkeypatch) -> list:
    """A throwaway copy of the operation registry, so a test can register operations of its own."""
    from social_kit import surface
    from social_kit.core import operation

    copy = [*operation.OPERATIONS]
    monkeypatch.setattr(operation, "OPERATIONS", copy)
    monkeypatch.setattr(surface, "OPERATIONS", copy)
    return copy
