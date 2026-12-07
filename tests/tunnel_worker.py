"""Run by a test as `skit mcp` runs an operation: a tunnel opened in a worker thread, with skit mcp's signal
handling. Prints the tunnel's URLs, then waits to be stopped. argv: the fake cloudflared, a local file."""

import sys
import time
from pathlib import Path
from types import SimpleNamespace

import anyio
import anyio.to_thread
import httpx

from social_kit import cli
from social_kit.core.media import tunnel

executable, file = sys.argv[1:3]
tunnel._find = lambda: executable
resolved = {"Status": 0, "Answer": [{"data": "192.0.2.1"}]}
tunnel._client = lambda: httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=resolved)))


def publish() -> None:
    with tunnel.Tunnel() as opened:
        print(opened.urls([SimpleNamespace(path=Path(file), ext="png", url=None)]), flush=True)
        time.sleep(60)


async def serve() -> None:
    await anyio.to_thread.run_sync(publish)


cli.exit_on_signals()
anyio.run(serve)
