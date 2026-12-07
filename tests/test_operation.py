import inspect
import shlex

import httpx
import pytest

from social_kit import surface
from social_kit.cli import app
from social_kit.core import assets
from social_kit.core.errors import NetworkError
from social_kit.core.operation import check_command, info, operation
from social_kit.instagram import PLATFORM, graph

from .fakes import IG_ID, instagram, page, write_json, write_login


def test_a_nested_operation_keeps_the_asset_it_was_called_under(config_dir, registry):
    write_login(config_dir, page(), instagram(), page("200"), instagram("17841400000000002", "other", via="200"))
    write_json(config_dir / "defaults.json", {"instagram": IG_ID})

    @operation(platform=PLATFORM, noun="test", verb="inner", safety="read")
    def inner() -> str:
        return assets.current().id

    @operation(platform=PLATFORM, noun="test", verb="outer", safety="read")
    def outer() -> tuple[str, str]:
        return assets.current().id, inner()

    assert outer(asset="@other") == ("17841400000000002", "17841400000000002")


def test_writes_are_never_retried(config_dir, registry, fake_graph):
    write_login(config_dir)
    fake_graph.respond("POST", f"graph.facebook.com/v26.0/{IG_ID}/media", httpx.Response(503))

    @operation(platform=PLATFORM, noun="test", verb="write", safety="write", pacing="publish")
    def write() -> dict:
        return graph.post(f"/{IG_ID}/media", caption="hi")

    with pytest.raises(NetworkError):
        write()
    assert len(fake_graph.calls) == 1


STATE_SETTING = {"like", "unlike", "hide", "unhide", "block", "unblock", "react", "unreact", "seen", "spam"}
STATE_SETTING |= {"approve", "ignore", "unrepost"}
"""Verbs of writes that only set a state: running them again sets the same one, and no listing shows it, so a
listing as their check would only mislead."""

REPEAT_SAFE = {
    "fb comment update",
    "fb comment dm",
    "ig comment dm",
    "fb page update",
    "fb page settings set",
}
"""Other paced writes with no read to look at. Running them again sets the same state, and Meta takes a second
private reply to a comment as already sent, so they need no check."""


def test_every_paced_write_names_a_runnable_read_to_look_at_before_rerunning():
    without, state_setting = set(), set()
    for operation_ in surface.OPERATIONS:
        op_info = info(operation_)
        if not op_info.pacing:
            continue
        name = f"{op_info.platform.alias} {op_info.noun} {op_info.verb}"
        if op_info.verb in STATE_SETTING:
            state_setting.add(name)
        arguments = {p.name: "1" for p in inspect.signature(operation_).parameters.values() if p.default is p.empty}
        check = check_command(op_info, arguments, "999")
        if check is None:
            without.add(name)
            continue
        command, _, _ = app.parse_args(shlex.split(check)[1:])
        assert info(command).safety == "read", name
        assert check.endswith(" --as 999"), name

    assert {"fb post like", "ig dm seen", "th reply hide", "th post unrepost"} <= state_setting
    assert without == REPEAT_SAFE | state_setting
