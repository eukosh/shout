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
    monkeypatch.setattr(graph, "_http", httpx.Client(transport=httpx.MockTransport(fake.handle)))
    return fake


@pytest.fixture
def config_dir(isolated_env):
    write_app(isolated_env)
    return isolated_env
