import json
import re
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from ...core import assets, pages
from ...core import media as media_slot
from ...core.errors import Forbidden, InvalidRequest, SkitError
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.pages import edge
from .. import PLATFORM, blocking, graph
from ..models import Block, Blocked, Page, Setting, SettingChanged, Settings, WrittenPage
from .post import upload_photo

FIELDS = "id,name,username,about,category,followers_count,link"
UPDATE_FIELDS = f"{FIELDS},description,website,phone,emails,hours,picture{{url}},cover{{source}}"
UPDATE_SCOPES = ("pages_show_list", "pages_read_engagement", "pages_manage_metadata")
PAGE_CAP = 100
BLOCK_SCOPES = ("pages_read_engagement", "pages_manage_metadata")
SETTINGS_SCOPES = ("pages_read_engagement", "pages_manage_metadata")
SETTING = re.compile(r"[A-Z][A-Z0-9_]*")


@operation(
    platform=PLATFORM, noun="page", verb="get", safety="read", scopes=("pages_show_list", "pages_read_engagement")
)
def get_page() -> Page:
    """Your Page: name, about, category, followers and link."""
    asset = assets.current()
    data = graph.get(f"/{asset.id}", fields=FIELDS)
    url = data.get("link") or f"https://www.facebook.com/{asset.id}"
    return Page.model_validate({**data, "url": url, "asset": ActingAsset.of(asset)})


@operation(platform=PLATFORM, noun="page", verb="update", safety="write", pacing="publish", scopes=UPDATE_SCOPES)
def update_page(
    *,
    about: str | None = None,
    description: str | None = None,
    website: str | None = None,
    phone: str | None = None,
    email: list[str] | None = None,
    hours: str | None = None,
    picture: str | None = None,
    cover: str | None = None,
) -> WrittenPage:
    """Edit your Page's details, profile picture or cover photo; what you leave out stays as it is.

    Needs full control of the Page (Meta's MANAGE task), which a system user's Page token lacks.

    Args:
        about: The short description.
        description: The long description.
        website: The Page's website.
        phone: The Page's phone number.
        email: The Page's email address; repeat for several. Replaces the ones set.
        hours: Opening hours as a JSON object in Meta's keys, e.g. {"mon_1_open": "09:00", "mon_1_close": "17:00"}.
        picture: A new profile picture: a local image file, or a public URL starting with http:// or https://.
        cover: A new cover photo, in the same forms as picture.
    """
    asset = assets.current()
    fields = _given(
        about=about,
        description=description,
        website=website,
        phone=phone,
        emails=json.dumps(email) if email else None,
        hours=_hours(hours),
    )
    images = {name: media_slot.item(value) for name, value in (("picture", picture), ("cover", cover)) if value}
    if not fields and not images:
        raise InvalidRequest(
            "Give at least one thing to change: about, description, website, phone, email, hours, picture or cover."
        )
    if any(item.kind != "image" for item in images.values()):
        raise InvalidRequest("picture and cover take an image (JPEG or PNG), not a video.")
    with _manage_task():
        uploaded = {name: str(upload_photo(asset.id, item, published="false")["id"]) for name, item in images.items()}
        if "cover" in uploaded:
            fields["cover"] = uploaded["cover"]
        if fields:
            graph.post(f"/{asset.id}", **fields)
        if "picture" in uploaded:
            graph.post(f"/{asset.id}/picture", photo=uploaded["picture"])
    try:
        data = graph.get(f"/{asset.id}", fields=UPDATE_FIELDS)
    except SkitError:
        data = {
            "id": asset.id,
            "note": "Updated, but reading the Page back failed. `skit fb page get` shows it.",
        }
    return WrittenPage.model_validate(
        {
            **data,
            "picture": ((data.get("picture") or {}).get("data") or {}).get("url"),
            "cover": (data.get("cover") or {}).get("source"),
            "url": data.get("link") or f"https://www.facebook.com/{asset.id}",
            "asset": ActingAsset.of(asset),
        }
    )


def _hours(text: str | None) -> str | None:
    if text is None:
        return None
    try:
        hours = json.loads(text)
    except ValueError:
        hours = None
    if not isinstance(hours, dict):
        raise InvalidRequest(
            'hours takes a JSON object in Meta\'s keys, e.g. {"mon_1_open": "09:00", "mon_1_close": "17:00"}.'
        )
    return json.dumps(hours)


@contextmanager
def _manage_task() -> Generator[None]:
    """Meta's refusal of a Page edit, with what it most likely lacks."""
    try:
        yield
    except Forbidden as e:
        raise Forbidden(
            f"{e} Editing the Page needs full control of it (Meta's MANAGE task). A system user's Page token lacks it: "
            "sign in as a person with full control of the Page with `skit auth login facebook`.",
            reason=e.reason or "manage_task_missing",
            details=e.details,
        ) from e


def _given(**params: object) -> dict:
    return {key: value for key, value in params.items() if value is not None}


@operation(platform=PLATFORM, noun="page", verb="settings", safety="read", scopes=("pages_read_engagement",))
def get_settings() -> Settings:
    """Your Page's settings, each with its value. `page settings set` changes one."""
    asset = assets.current()
    data = graph.get(f"/{asset.id}/settings")
    return Settings(
        settings=[Setting.model_validate(item) for item in data.get("data") or []], asset=ActingAsset.of(asset)
    )


@operation(
    platform=PLATFORM, noun="page", verb="settings set", safety="write", pacing="publish", scopes=SETTINGS_SCOPES
)
def set_setting(name: str, value: str) -> SettingChanged:
    """Change one of your Page's settings, as `page settings` names them.

    Args:
        name: The setting, e.g. USERS_CAN_MESSAGE (any case).
        value: Its new value: true or false for most; a word or number for the rest.
    """
    asset = assets.current()
    setting = name.strip().upper()
    if not SETTING.fullmatch(setting):
        raise InvalidRequest(f"{name!r} is not a setting name. Run `skit fb page settings` for the names.")
    parsed = _value(value)
    graph.post(f"/{asset.id}/settings", option=json.dumps({setting: parsed}))
    try:
        found = {
            item.get("setting"): item.get("value") for item in graph.get(f"/{asset.id}/settings").get("data") or []
        }
    except SkitError:
        found = {}
    note = None if setting in found else "Changed, but reading it back failed. `skit fb page settings` shows it."
    return SettingChanged(setting=setting, value=found.get(setting, parsed), note=note, asset=ActingAsset.of(asset))


def _value(text: str) -> Any:
    """true and false in any case, numbers and JSON as such; anything else as the word given."""
    if (word := text.strip().lower()) in ("true", "false"):
        return word == "true"
    try:
        return json.loads(text)
    except ValueError:
        return text


@operation(platform=PLATFORM, noun="page", verb="blocked", safety="read", scopes=BLOCK_SCOPES, paginated=True)
def list_blocked(*, limit: int = 25, cursor: str | None = None) -> pages.Listing[Blocked]:
    """The people and Pages blocked from your Page.

    Args:
        limit: How many, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
    """
    asset = assets.current()
    fetch = edge(graph, f"/{asset.id}/blocked", fields="id,name")
    read = pages.read(fetch, listing="facebook page blocked", limit=limit, cursor=cursor, cap=PAGE_CAP)
    return pages.Listing(items=[Blocked.model_validate(item) for item in read.items], next_cursor=read.next_cursor)


@operation(platform=PLATFORM, noun="page", verb="unblock", safety="write", pacing="reply", scopes=BLOCK_SCOPES)
def unblock(user: str) -> Block:
    """Let someone blocked from your Page back: they can comment on, like and message it again.

    Args:
        user: Their id, as `page blocked` lists it.
    """
    return blocking.unblock(user)
