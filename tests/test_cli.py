"""CLI contract: one JSON document on stdout, the error envelope on stderr, stable exit codes."""

import hashlib
import hmac
import io
import json
import re
import sys
from importlib.metadata import version

import pytest

from social_kit.cli import main

from .fakes import APP_SECRET, IG_ID, PAGE_TOKEN, ig_user, instagram, page, write_json, write_login

PROFILE_URL = f"graph.facebook.com/v26.0/{IG_ID}"


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


@pytest.mark.parametrize("platform", ["ig", "instagram"])
def test_profile_get_prints_the_profile_as_compact_json(capsys, config_dir, fake_graph, platform):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, ig_user(website=None))

    code, out, err = run(capsys, platform, "profile", "get")

    assert (code, err) == (0, "")
    assert out.count("\n") == 1
    assert json.loads(out) == {
        "id": IG_ID,
        "username": "language_ranch",
        "name": "Language Ranch",
        "biography": "Learn languages on the ranch.",
        "profile_picture_url": "https://scontent.example/pic.jpg",
        "followers_count": 120,
        "follows_count": 15,
        "media_count": 42,
        "url": "https://www.instagram.com/language_ranch/",
        "asset": {"id": IG_ID, "username": "language_ranch"},
    }


def test_instagram_calls_carry_the_page_token_and_its_appsecret_proof(capsys, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, ig_user())

    run(capsys, "ig", "profile", "get")

    params = fake_graph.params
    assert params["access_token"] == PAGE_TOKEN
    assert params["appsecret_proof"] == hmac.new(APP_SECRET.encode(), PAGE_TOKEN.encode(), hashlib.sha256).hexdigest()


def two_instagram_accounts(config_dir) -> None:
    write_login(config_dir)
    write_login(
        config_dir,
        page("200", "Other Page", "otherpage"),
        instagram("17841400000000002", "Other_Account", "Other Shop", via="200"),
        login_id="facebook-2",
    )


@pytest.mark.parametrize("ref", ["17841400000000002", "@other_account", "OTHER_ACCOUNT", "other shop"])
def test_as_picks_the_asset_by_id_username_or_name(capsys, config_dir, fake_graph, ref):
    two_instagram_accounts(config_dir)
    fake_graph.on("GET", "graph.facebook.com/v26.0/17841400000000002", ig_user(id="17841400000000002"))

    code, _, _ = run(capsys, "ig", "profile", "get", "--as", ref)

    assert code == 0
    assert fake_graph.calls[-1].url.path == "/v26.0/17841400000000002"


def test_the_default_asset_acts_when_none_is_named(capsys, config_dir, fake_graph):
    two_instagram_accounts(config_dir)
    write_json(config_dir / "defaults.json", {"instagram": "17841400000000002"})
    fake_graph.on("GET", "graph.facebook.com/v26.0/17841400000000002", ig_user(id="17841400000000002"))

    assert run(capsys, "ig", "profile", "get")[0] == 0


def test_several_assets_and_no_default_is_exit_2_naming_them(capsys, config_dir, fake_graph):
    two_instagram_accounts(config_dir)

    code, out, err = run(capsys, "ig", "profile", "get")

    assert (code, out) == (2, "")
    error = json.loads(err)["error"]
    assert error["type"] == "invalid_request"
    assert "@language_ranch" in error["message"]
    assert "@Other_Account" in error["message"]
    assert not fake_graph.calls


def test_as_matching_nothing_is_exit_3_listing_the_assets(capsys, config_dir, fake_graph):
    two_instagram_accounts(config_dir)

    code, _, err = run(capsys, "ig", "profile", "get", "--as", "@nobody")

    error = json.loads(err)["error"]
    assert (code, error["type"]) == (3, "not_found")
    assert {asset["id"] for asset in error["details"]["assets"]} == {IG_ID, "17841400000000002"}
    assert "skit auth login instagram" in error["message"]


def test_no_login_is_exit_4(capsys, config_dir):
    code, _, err = run(capsys, "ig", "profile", "get")

    assert (code, json.loads(err)["error"]["type"]) == (4, "not_authorized")


def test_meta_errors_keep_the_raw_codes(capsys, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.error("GET", PROFILE_URL, code=1234, subcode=5678, message="Something odd.")

    code, out, err = run(capsys, "ig", "profile", "get")

    assert (code, out) == (1, "")
    assert json.loads(err) == {
        "error": {
            "type": "error",
            "message": "Meta API error (1234/5678): Something odd.",
            "details": {"meta": {"code": 1234, "error_subcode": 5678, "fbtrace_id": "trace"}},
        }
    }


def test_meta_server_errors_are_exit_7(capsys, config_dir, fake_graph):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, {}, status=502)

    code, _, err = run(capsys, "ig", "profile", "get")

    assert (code, json.loads(err)["error"]["details"]["reason"]) == (7, "meta_unavailable")


def test_usage_errors_are_exit_2_with_type_usage(capsys):
    code, out, err = run(capsys, "ig", "profile", "get", "--nope")

    assert (code, out) == (2, "")
    assert json.loads(err)["error"]["type"] == "usage"


def test_version(capsys):
    code, out, _ = run(capsys, "--version")

    assert code == 0
    assert out.strip() == version("social-kit")


def test_a_terminal_gets_indented_coloured_json(capsys, config_dir, fake_graph, monkeypatch):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, ig_user())
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)

    code, out, _ = run(capsys, "ig", "profile", "get")

    plain = re.sub(r"\x1b\[[0-9;]*m", "", out)
    assert code == 0
    assert plain != out
    assert '\n  "username": "language_ranch"' in plain
    assert json.loads(plain)["id"] == IG_ID


def test_a_closed_pipe_is_not_an_error(config_dir, fake_graph, monkeypatch):
    write_login(config_dir)
    fake_graph.on("GET", PROFILE_URL, ig_user())

    class ClosedPipe(io.StringIO):
        def write(self, text):
            raise BrokenPipeError

    monkeypatch.setattr(sys, "stdout", ClosedPipe())

    assert main(["ig", "profile", "get"]) == 0


def test_an_asset_whose_page_is_missing_from_its_login_asks_to_log_in_again(capsys, config_dir, fake_graph):
    write_login(config_dir, instagram())

    code, _, err = run(capsys, "ig", "profile", "get")

    assert (code, json.loads(err)["error"]["type"]) == (4, "not_authorized")
    assert not fake_graph.calls
