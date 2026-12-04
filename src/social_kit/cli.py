"""`skit`: the command-line adapter. The `skit <platform> <noun> <verb>` tree is built from the registry.

Contract:
- stdout carries exactly one JSON document per successful command, nulls dropped; indented and
  coloured at a terminal, compact otherwise.
- Failures print {"error": {"type", "message", "details"}} to stderr and exit with the error's code;
  argument errors exit 2 with type "usage".
- When a newer release is out, stderr starts with an {"update": {...}} line, at most once a day per
  version (at a terminal, a reminder after the output), and usage errors carry it in `details.update`.
"""

import functools
import inspect
import io
import json
import sys
from collections.abc import Callable, Sequence
from importlib.metadata import version
from typing import Annotated

import cyclopts
from cyclopts import CycloptsError
from rich.console import Console
from rich.markup import escape

from . import surface
from .core import errors, notices, platforms, updates
from .core.operation import ASSET, info, publish_parameters
from .core.output import jsonable
from .core.redact import redact

app = cyclopts.App(
    name="skit",
    help="Instagram, Facebook Pages and Threads through Meta's official APIs. Prints JSON; see `skit <command> --help`.",
    version=version("social-kit"),
    # No --no-X / --empty-X flags unless an operation asks for them.
    default_parameter=cyclopts.Parameter(negative_bool=(), negative_iterable=()),
)
SETUP = "Setup"  # commands about skit itself, grouped apart in --help


def _build_tree(operations: list[Callable]) -> None:
    apps: dict[tuple[str, ...], cyclopts.App] = {}
    for operation in operations:
        meta = info(operation)
        platform = meta.platform
        if (platform.name,) not in apps:
            apps[(platform.name,)] = cyclopts.App(name=platform.name, help=f"{platform.title}.")
            app.command(apps[(platform.name,)], name=[platform.name, platform.alias])
        if (platform.name, meta.noun) not in apps:
            apps[(platform.name, meta.noun)] = apps[(platform.name,)].command(cyclopts.App(name=meta.noun))
        apps[(platform.name, meta.noun)].command(_command(operation), name=meta.verb)


def _command(operation: Callable) -> Callable:
    """The operation with its `asset` parameter spelled `--as`."""

    @functools.wraps(operation)
    def command(*args, **kwargs):
        return operation(*args, **kwargs)

    spelled = Annotated[str | None, cyclopts.Parameter(name="--as")]
    parameters = [
        p.replace(annotation=spelled)
        if p.name == ASSET
        # `--text-file -` reads stdin; cyclopts would otherwise take `-` for a flag.
        else p.replace(annotation=Annotated[p.annotation, cyclopts.Parameter(allow_leading_hyphen=True)])
        if p.name.endswith("_file")
        else p
        for p in inspect.signature(operation).parameters.values()
    ]
    publish_parameters(command, parameters)
    return command


_build_tree(surface.OPERATIONS)


@app.command(name="mcp", group=SETUP)
def serve_mcp(*, platform: str | None = None, read_only: bool = False) -> None:
    """Run the MCP server over stdio, exposing the same operations as tools.

    Args:
        platform: Serve only these platforms, comma-separated, e.g. ig,th. Default: all.
        read_only: Serve only the read-only tools.
    """
    chosen = None if platform is None else {platforms.named(name).name for name in platform.split(",")}
    from . import mcp_server  # deferred: FastMCP is slow to import and only needed here

    updates.refresh_in_background()
    # No terminal here, so the model passes the reminder on.
    update = updates.notice(stamp="noticed_mcp")
    mcp_server.build_server(chosen, read_only=read_only, update=update).run(show_banner=False)


@app.command(name="upgrade", group=SETUP)
def upgrade() -> updates.UpgradeResult:
    """Upgrade skit to the latest release, the way it was installed (uv tool, uvx or pipx).

    Does nothing if already the latest. Where it can't (pip; uv tool or pipx on Windows), exits 1
    with the command to run in `details.command`. Restart MCP clients afterwards.
    """
    if not sys.stderr.isatty():
        return updates.upgrade()
    with Console(stderr=True).status("Looking for a newer skit…"):
        return updates.upgrade()


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # JSON goes out as UTF-8 even where the console default isn't (Windows before Python 3.15). A lone
    # surrogate, which UTF-8 can't encode, goes out as a \udXXX escape: still valid JSON, never a crash.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    human = sys.stderr.isatty()
    notices.set_sink(functools.partial(_warn, human=human))
    # mcp owns stdio and puts the notice in its instructions; upgrade reports versions itself.
    remind = argv[:1] not in (["mcp"], ["upgrade"])
    if remind:
        updates.refresh_in_background()
    # Own stamp, so agent runs don't use up the person's daily reminder.
    if remind and not human and (update := updates.notice(stamp="noticed_agent")):
        print(json.dumps({"update": jsonable(update)}, ensure_ascii=False), file=sys.stderr)
    code = _run(argv, human)
    # After the output, never after an error.
    if remind and human and code == 0 and (update := updates.notice()):
        Console(stderr=True, highlight=False).print(
            f"[yellow]Update available:[/] skit {update.current} → {update.latest}. Run `{escape(update.command)}`."
            f" [dim]Changelog: {update.changelog}[/]",
            soft_wrap=True,
        )
    return code


def _run(argv: list[str], human: bool) -> int:
    try:
        result = app(argv, exit_on_error=False, print_error=human, result_action="return_value")
    except CycloptsError as e:
        # The command may only exist in a newer release.
        update = updates.pending()
        if human:  # a person got cyclopts' formatted message already
            if update:
                Console(stderr=True, highlight=False).print(
                    f"[dim]skit {update.latest} is out and may have this command. Run `{escape(update.command)}`.[/]",
                    soft_wrap=True,
                )
        else:
            details = {"update": jsonable(update)} if update else {}
            error = {"type": "usage", "message": redact(str(e)), "details": details}
            print(json.dumps({"error": error}, ensure_ascii=False), file=sys.stderr)
        return 2
    except errors.SkitError as e:
        return _fail(e)
    except KeyboardInterrupt:
        return 130
    except Exception as e:  # noqa: BLE001  -- keep the JSON contract even for bugs and odd responses
        return _fail(errors.SkitError(f"{type(e).__name__}: {e}"))
    if result is not None:
        _print(result)
    return 0


def _print(result: object) -> None:
    text = json.dumps(jsonable(result), ensure_ascii=False)
    try:
        if sys.stdout.isatty():
            Console(highlight=True).print_json(text, indent=2)
        else:
            print(text)
            sys.stdout.flush()
    except BrokenPipeError:  # e.g. piped into head
        sys.stdout = None  # stop the interpreter's final flush from raising again


def _warn(warning: dict, *, human: bool) -> None:
    if human:
        Console(stderr=True, highlight=False).print(
            f"Warning: {warning['warning']['message']}", style="yellow", markup=False, soft_wrap=True
        )
    else:
        print(json.dumps(warning, ensure_ascii=False), file=sys.stderr)


def _fail(error: errors.SkitError) -> int:
    print(json.dumps({"error": error.envelope()}, ensure_ascii=False), file=sys.stderr)
    return error.exit_code
