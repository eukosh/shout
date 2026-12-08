"""How the live suite runs an operation: as the named test asset, paced, recorded, and cleaned up after."""

import contextlib
import inspect
import json
import math
import time
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from shout.core import ledger
from shout.core.errors import ShoutError
from shout.core.operation import info
from shout.core.platforms import PLATFORMS

from .acceptance import Run, operation_name

ASSETS = {"instagram": "SHOUT_LIVE_IG", "facebook": "SHOUT_LIVE_FB", "threads": "SHOUT_LIVE_TH"}
"""The variable naming each platform's test asset; a platform without one is not run."""
DEFAULTS = {
    "SHOUT_LIVE_IG_OTHER": "instagram",
    "SHOUT_LIVE_TH_OTHER": "threads",
    "SHOUT_LIVE_IG_HASHTAG": "coffee",
    "SHOUT_LIVE_IG_AUDIO": "piano",
}
SETTINGS = (*DEFAULTS, "SHOUT_LIVE_IMAGE", "SHOUT_LIVE_VIDEO", "SHOUT_LIVE_IG_MENTION")
BUDGET = 3
"""Publishes per platform in one run."""
SPACING = ledger.SPACING
"""The skill's pacing defaults; a delete is spaced as a reply."""
SHOW_WAIT, SHOW_EVERY = 60.0, 5.0
"""How long, and how often, a listing is read for what a write made before it's given up on."""


def enabled(environ: Mapping[str, str]) -> bool:
    return environ.get("SHOUT_LIVE") == "1" and not environ.get("CI")


def writes_enabled(environ: Mapping[str, str]) -> bool:
    return enabled(environ) and environ.get("SHOUT_LIVE_WRITES") == "1"


class Missing(Exception):
    """The test asset has nothing the step can act on: the run can't cover the operation."""


class NotReady(Exception):
    """The run isn't set up for the step, or an earlier step didn't give it what it needs: skipped, unrecorded."""


class Unexpected(Exception):
    """The call succeeded but its result doesn't look like Meta answered as shout expects."""


class Leftover(NamedTuple):
    delete: Callable
    platform: str
    id: str
    unseen: str | None = None
    """Set when what the write made never showed in its listing: its delete could only answer already gone."""


@dataclass
class Context:
    """What the run acts as, its settings, and what earlier steps found on the accounts or made."""

    assets: dict[str, str]
    settings: dict[str, str]
    found: dict[tuple[str, str], str] = field(default_factory=dict)
    broken: set[tuple[str, str]] = field(default_factory=set)
    looked: set[tuple[str, str]] = field(default_factory=set)
    """What a step of this session looked for and the account answered, found or not."""
    unreachable: dict[tuple[str, str], str] = field(default_factory=dict)
    """What a waived step would have found, and why it can't: later steps are waived for the same reason."""
    made: dict[tuple[str, str], str] = field(default_factory=dict)
    leftovers: list[Leftover] = field(default_factory=list)
    copy: dict[str, str] = field(default_factory=dict)
    """Your own text for the writes, by key, from the JSON file SHOUT_LIVE_COPY names."""
    copy_keys: Sequence[str] = ()
    """Every key a write's text is looked up by."""
    stamp: str = field(default_factory=lambda: datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"))

    @classmethod
    def from_env(cls, environ: Mapping[str, str], copy_keys: Collection[str] = ()) -> "Context":
        """Refuses a SHOUT_LIVE_COPY with a key outside `copy_keys` or a value that isn't text, before any write."""
        path = environ.get("SHOUT_LIVE_COPY")
        copy = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
        if not isinstance(copy, dict):
            raise TypeError(f"SHOUT_LIVE_COPY ({path}) must hold a JSON object of texts by key.")
        if unknown := sorted(set(copy) - set(copy_keys)):
            raise ValueError(f"SHOUT_LIVE_COPY ({path}) has keys no write uses: {', '.join(unknown)}.")
        if blank := sorted(key for key, text in copy.items() if not isinstance(text, str) or not text.strip()):
            raise ValueError(f"SHOUT_LIVE_COPY ({path}) needs a text for: {', '.join(blank)}.")
        return cls(
            assets={platform: environ[name] for platform, name in ASSETS.items() if environ.get(name)},
            settings={**DEFAULTS, **{name: environ[name] for name in SETTINGS if environ.get(name)}},
            copy=copy,
            copy_keys=tuple(copy_keys),
        )

    def asset(self, platform: str) -> str:
        if platform not in self.assets:
            raise NotReady(f"set {ASSETS[platform]} to your test {PLATFORMS[platform].asset_kind} to run it")
        return self.assets[platform]

    def find(self, platform: str, what: str) -> str:
        """Something an earlier read found on the test asset."""
        key = (platform, what)
        if key in self.found:
            return self.found[key]
        if key in self.unreachable:
            raise Missing(self.unreachable[key])
        if key in self.broken:
            raise NotReady(f"the step that finds a {what} didn't pass")
        if key not in self.looked:
            raise NotReady(f"the step that finds a {what} didn't run in this session")
        raise Missing(f"the test {PLATFORMS[platform].asset_kind} has no {what}")

    def take(self, platform: str, what: str) -> str:
        """Something an earlier write of this run made."""
        if (platform, what) not in self.made:
            raise NotReady(f"the step that makes the {what} didn't pass")
        return self.made[(platform, what)]

    def setting(self, name: str) -> str:
        if name not in self.settings:
            raise NotReady(f"set {name} to run it")
        return self.settings[name]

    def text(self, key: str, what: str) -> str:
        """The write's text from SHOUT_LIVE_COPY, else a test text naming `what`, different for each write."""
        return self.copy.get(key) or f"shout live check, {self.stamp}: {what}"


@dataclass(frozen=True)
class Step:
    """One call of an operation, built from what earlier steps found or made."""

    op: Callable
    args: Callable[[Context], dict[str, Any]] = lambda ctx: {}
    keep: Mapping[str, Callable[[Any], str | None]] = field(default_factory=dict)
    """What to remember from the result for later steps, by name."""
    check: Callable[[Any], str | None] | None = None
    """The problem with a successful result, if it shows Meta answered in a shape shout doesn't expect."""
    label: str | None = None
    makes: str | None = None
    """A write's name for what it made (result.id), for later steps."""
    undo: Callable | None = None
    """The delete that cleans up what it made, run at the end unless a step deleted it already."""
    listed_by: Callable | None = None
    """The listing that shows what it made, read until it does before later steps act on it."""
    waive_on: Mapping[str, str] = field(default_factory=dict)
    """Meta refusals that mean the test setup can't cover the operation: text in the refusal, and the waiver."""

    @property
    def name(self) -> str:
        return operation_name(self.op)

    @property
    def platform(self) -> str:
        return info(self.op).platform.name

    @property
    def kind(self) -> str | None:
        """How the step is paced: None for a read."""
        meta = info(self.op)
        return "delete" if meta.safety == "delete" else meta.pacing

    @property
    def id(self) -> str:
        return f"{self.name} [{self.label}]" if self.label else self.name


class Outcome(NamedTuple):
    status: str
    """passed, failed, waived or skipped."""
    message: str = ""


def run_step(step: Step, ctx: Context, run: Run, *, pacer: "Pacer | None" = None) -> Outcome:
    try:
        asset = ctx.asset(step.platform)
        kwargs = step.args(ctx)
    except Missing as e:
        run.waive(step.name, str(e))
        ctx.unreachable.update({(step.platform, what): str(e) for what in step.keep})
        return Outcome("waived", str(e))
    except NotReady as e:
        _broken(step, ctx)
        return Outcome("skipped", str(e))
    pace = pacer.write(f"{step.platform} {asset}", step.kind) if pacer and step.kind else contextlib.nullcontext()
    try:
        with pace:
            result = step.op(**kwargs, asset=asset)
    except ShoutError as e:
        if reason := next((why for text, why in step.waive_on.items() if text in str(e)), None):
            run.waive(step.name, reason)
            ctx.unreachable.update({(step.platform, what): reason for what in step.keep})
            return Outcome("waived", reason)
        run.failed(step.name, e)
        _broken(step, ctx)
        return Outcome("failed", f"{step.id}: {type(e).__name__}: {e}")
    except Exception as e:  # noqa: BLE001  -- a model that can't read Meta's answer is a live finding too
        run.failed(step.name, e)
        _broken(step, ctx)
        return Outcome("failed", f"{step.id}: {type(e).__name__}: {e}")
    if step.kind == "delete":
        ctx.leftovers = [left for left in ctx.leftovers if left.id not in kwargs.values()]
    unseen = _unseen(step, result, asset, pacer) if step.listed_by else None
    if step.makes:
        if not unseen:
            ctx.made[(step.platform, step.makes)] = result.id
        if step.undo:
            ctx.leftovers.append(Leftover(step.undo, step.platform, result.id, unseen))
    if step.check and (problem := step.check(result)):
        run.failed(step.name, Unexpected(problem))
        _broken(step, ctx)
        return Outcome("failed", f"{step.id}: {problem}")
    run.passed(step.name)
    for what, pick in step.keep.items():
        ctx.looked.add((step.platform, what))
        if (value := pick(result)) is not None:
            ctx.found[(step.platform, what)] = value
    return Outcome("passed")


def _unseen(step: Step, result: Any, asset: str, pacer: "Pacer | None") -> str | None:
    """None once what the write made shows in its listing; else what to delete by hand."""
    assert step.listed_by is not None
    clock, sleep = (pacer.clock, pacer.sleep) if pacer else (time.monotonic, time.sleep)
    ids = {result.id, getattr(result, "media_id", None)} - {None}
    deadline = clock() + SHOW_WAIT
    while True:
        with contextlib.suppress(Exception):
            listing = step.listed_by(asset=asset)
            if any({item.id, getattr(item, "media_id", None)} & ids for item in listing.items):
                return None
        if clock() >= deadline:
            break
        sleep(SHOW_EVERY)
    listing_name = operation_name(step.listed_by)
    return (
        f"{step.id}: {', '.join(sorted(ids))} never showed in `{listing_name}` within {SHOW_WAIT:.0f} s,"
        " so it wasn't deleted. Delete it by hand."
    )


def _broken(step: Step, ctx: Context) -> None:
    ctx.broken.update((step.platform, what) for what in step.keep)


def clean_up(ctx: Context, run: Run, *, pacer: "Pacer | None" = None) -> list[Outcome]:
    """Delete what the run made and no step deleted, newest first."""
    outcomes = []
    while ctx.leftovers:
        left = ctx.leftovers[-1]
        if left.unseen:
            outcomes.append(Outcome("failed", left.unseen))
            ctx.leftovers.pop()
            continue
        target = next(iter(inspect.signature(left.delete).parameters))
        step = Step(left.delete, lambda ctx, target=target, id=left.id: {target: id, "confirm": id})
        outcomes.append(run_step(step, ctx, run, pacer=pacer))
        if ctx.leftovers and ctx.leftovers[-1] == left:
            ctx.leftovers.pop()
    return outcomes


def settle(outcomes: Sequence[Outcome]) -> None:
    """Fail the pytest test on any failure; skip it when nothing ran."""
    if failed := [outcome.message for outcome in outcomes if outcome.status == "failed"]:
        pytest.fail("\n".join(failed), pytrace=False)
    if outcomes and all(outcome.status in ("waived", "skipped") for outcome in outcomes):
        pytest.skip("; ".join(dict.fromkeys(f"{outcome.status}: {outcome.message}" for outcome in outcomes)))


@dataclass
class Pacer:
    """Spaces writes of one kind on one asset by the skill's defaults, and any two writes on it by a reply's
    spacing, sleeping as long as it takes."""

    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    notify: Callable[[str], None] = lambda text: None
    last: dict[tuple[str, str | None], float] = field(default_factory=dict)
    """When the last write of a kind, or of any kind (None), ended on an asset."""

    @contextlib.contextmanager
    def write(self, asset: str, kind: str) -> Generator[None]:
        now = self.clock()
        waits = [
            spacing.total_seconds() - (now - last)
            for key, spacing in (((asset, kind), _spacing(kind)), ((asset, None), SPACING["reply"]))
            if (last := self.last.get(key)) is not None
        ]
        if (wait := max(waits, default=0)) > 0:
            if wait >= 60:
                self.notify(f"Waiting {round(wait / 60)} min before the next {kind} on {asset}.")
            self.sleep(wait)
        try:
            yield
        finally:
            self.last[(asset, kind)] = self.last[(asset, None)] = self.clock()


def _spacing(kind: str) -> timedelta:
    return SPACING["reply" if kind == "delete" else kind]


def statement(plan: Mapping[str, Sequence[Sequence[Step]]], ctx: Context) -> str:
    """What the writes will do, counted per platform, with their spacing and the time it all takes."""
    nouns = {**ledger.NOUNS, "delete": "deletes"}
    lines, rounds, others = [], 0, 0
    for platform, planned in plan.items():
        if platform not in ctx.assets:
            continue
        kinds = [step.kind for steps in planned for step in steps]
        counts = {kind: kinds.count(kind) for kind in nouns if kind in kinds}
        lines.append(
            f"  {platform} as {ctx.assets[platform]}: up to "
            + ", ".join(f"{count} {nouns[kind]}" for kind, count in counts.items())
        )
        rounds = max(rounds, len(planned))
        others += sum(count for kind, count in counts.items() if kind != "publish")
    publish, reply = SPACING["publish"], SPACING["reply"]
    minutes = math.ceil((max(rounds - 1, 0) * publish + others * reply).total_seconds() / 60)
    spacing = (
        f"Posts go about {_spoken(publish)} apart per account, everything else about {_spoken(reply)} apart:"
        f" about {minutes} min in all."
    )
    return "\n".join(
        ["The live writes act as your test accounts and delete what they make:", *lines, spacing, *_placeholders(ctx)]
    )


def _placeholders(ctx: Context) -> list[str]:
    """The line naming the writes that post the plain test text, for lack of SHOUT_LIVE_COPY text."""
    keys = [key for key in ctx.copy_keys if key.split()[0] in ctx.assets and key not in ctx.copy]
    if not keys:
        return []
    return [f'These post the plain "shout live check" text, missing from SHOUT_LIVE_COPY: {", ".join(keys)}.']


def _spoken(span: timedelta) -> str:
    seconds = int(span.total_seconds())
    return f"{seconds // 60} min" if seconds >= 60 else f"{seconds} s"


def ask(text: str, answer: Callable[[str], str]) -> bool:
    return answer(f"{text}\nStart? [y/N] ").strip().lower() in {"y", "yes"}
