"""The logged-in assets, the one an operation acts as, and the ContextVar that carries it.

Every login file lists the assets it exposes. An asset runs on its own `token`; one reached through
another asset of the login (`via`, e.g. an Instagram account through its Page) on that asset's token;
otherwise on the login's token.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from . import config
from .errors import InvalidRequest, NotAuthorized, NotFound
from .platforms import Platform


@dataclass(frozen=True)
class Asset:
    platform: str
    id: str
    username: str | None
    name: str | None
    login: str
    """Id of the login serving this asset."""
    token: str = field(repr=False)

    def label(self) -> str:
        handle = f"@{self.username}" if self.username else self.name
        return f"{handle} ({self.id})" if handle else self.id


_current: ContextVar[Asset | None] = ContextVar("social_kit_asset", default=None)


def current() -> Asset:
    """The asset the running operation acts as."""
    asset = _current.get()
    if asset is None:
        raise RuntimeError("No asset bound; only code inside an @operation may ask for it.")
    return asset


@contextmanager
def acting_as(platform: Platform, ref: str | None) -> Generator[Asset]:
    """Resolve `ref` (or the default asset) once and bind it for the block."""
    asset = resolve(platform, ref)
    token = _current.set(asset)
    try:
        yield asset
    finally:
        _current.reset(token)


def resolve(platform: Platform, ref: str | None) -> Asset:
    """`ref` is an id, a username with or without @, or an exact display name, all case-insensitive.

    Without one: `SKIT_<PLATFORM>`, then the stored default, then the only asset there is.
    """
    found = logged_in(platform.name)
    if not found:
        raise NotAuthorized(f"No {platform.asset_kind} is logged in. Run `skit auth login {platform.name}`.")
    if ref is None:
        ref = os.environ.get(f"SKIT_{platform.name.upper()}") or None
    if ref is not None:
        return _match(platform, ref, found)
    default = config.read_json(config.config_dir() / "defaults.json").get(platform.name)
    if by_default := [asset for asset in found if asset.id == default]:
        return by_default[0]
    if len(found) == 1:
        return found[0]
    raise InvalidRequest(
        f"Several {platform.asset_kind}s are logged in and none is the default: {_labels(found)}. "
        f"Name one with --as (MCP: asset), or set a default with `skit auth switch {platform.name} ASSET`.",
        details={"assets": [_brief(asset) for asset in found]},
    )


def logged_in(platform: str) -> list[Asset]:
    """Assets on `platform` across every login. One seen through several logins is served by the newest."""
    directory = config.config_dir() / "logins"
    logins = sorted(
        ((path.stem, config.read_json(path)) for path in directory.glob("*.json")),
        key=lambda item: item[1].get("issued_at") or 0,
        reverse=True,
    )
    found: dict[str, Asset] = {}
    for login_id, login in logins:
        entries = login.get("assets", [])
        for entry in entries:
            if entry.get("platform") != platform or str(entry.get("id")) in found:
                continue
            found[str(entry["id"])] = Asset(
                platform=platform,
                id=str(entry["id"]),
                username=entry.get("username"),
                name=entry.get("name"),
                login=login_id,
                token=_token(entry, entries, login, login_id),
            )
    return list(found.values())


def _token(entry: dict, entries: list[dict], login: dict, login_id: str) -> str:
    if "via" not in entry:
        return entry.get("token") or login.get("token", "")
    token = next((other.get("token") for other in entries if str(other.get("id")) == str(entry["via"])), None)
    if not token:
        raise NotAuthorized(
            f"Login {login_id} has no token for {entry['via']}, which {entry['id']} is reached through. "
            "Run `skit auth login` again."
        )
    return token


def _match(platform: Platform, ref: str, found: list[Asset]) -> Asset:
    wanted = ref.strip().casefold()
    matches = [
        asset
        for asset in found
        if wanted in (asset.id, (asset.name or "").casefold())
        or (asset.username and wanted.removeprefix("@") == asset.username.casefold())
    ]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise InvalidRequest(
            f"{ref!r} matches several {platform.asset_kind}s: {_labels(matches)}. Name one by id.",
            details={"assets": [_brief(asset) for asset in matches]},
        )
    raise NotFound(
        f"No logged-in {platform.asset_kind} matches {ref!r}. Logged in: {_labels(found)}. "
        f"To add one, run `skit auth login {platform.name}`.",
        details={"assets": [_brief(asset) for asset in found]},
    )


def _labels(assets: list[Asset]) -> str:
    return ", ".join(asset.label() for asset in assets)


def _brief(asset: Asset) -> dict[str, str]:
    return {
        key: value for key, value in {"id": asset.id, "username": asset.username, "name": asset.name}.items() if value
    }
