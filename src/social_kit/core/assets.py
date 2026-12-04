"""The logged-in assets, the one an operation acts as, and the ContextVar that carries it.

Every login file lists the assets it exposes. An asset runs on its own `token`; one reached through
another asset of the login (`via`, e.g. an Instagram account through its Page) on that asset's token;
the login's own account (its id is the login's `user_id`) on the login's token. Anything else is refused,
never sent with another token.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace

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
    token: str = field(default="", repr=False)
    scopes: frozenset[str] | None = None
    """Permissions the serving login was granted; None when it recorded none."""

    def label(self) -> str:
        handle = f"@{self.username}" if self.username else self.name
        return f"{handle} ({self.id})" if handle else self.id


@dataclass(frozen=True)
class _Seen:
    """An asset as a login file lists it; its token is resolved only once it is chosen."""

    asset: Asset
    entry: dict
    login: dict


_current: ContextVar[Asset | None] = ContextVar("social_kit_asset", default=None)


def current() -> Asset:
    """The asset the running operation acts as."""
    asset = _current.get()
    if asset is None:
        raise RuntimeError("No asset bound; only code inside an @operation may ask for it.")
    return asset


@contextmanager
def acting_as(platform: Platform, ref: str | None) -> Generator[Asset]:
    """Resolve `ref` (or the default asset) once and bind it for the block.

    Without `ref`, an operation called from another one on the same platform keeps its caller's asset.
    """
    bound = _current.get()
    if _given(ref) is None and bound is not None and bound.platform == platform.name:
        yield bound
        return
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
    seen = _logged_in(platform.name)
    if not seen:
        raise NotAuthorized(f"No {platform.asset_kind} is logged in. Run `skit auth login {platform.name}`.")
    found = [item.asset for item in seen]
    variable = f"SKIT_{platform.name.upper()}"
    if (named := _given(ref)) is not None:
        chosen = _match(platform, named, found)
    elif (named := _given(os.environ.get(variable))) is not None:
        chosen = _match(platform, named, found, source=variable)
    else:
        chosen = _default(platform, found)
    item = next(item for item in seen if item.asset is chosen)
    return replace(chosen, token=_token(item))


def _default(platform: Platform, found: list[Asset]) -> Asset:
    default = config.read_json(config.config_dir() / "defaults.json").get(platform.name)
    if default is not None and (by_default := [asset for asset in found if asset.id == str(default)]):
        return by_default[0]
    if len(found) == 1:
        return found[0]
    raise InvalidRequest(
        f"Several {platform.asset_kind}s are logged in and none is the default: {_labels(found)}. "
        f"Name one with --as (MCP: asset), or set a default with `skit auth switch {platform.name} ASSET`.",
        details={"assets": [_brief(asset) for asset in found]},
    )


def _logged_in(platform: str) -> list[_Seen]:
    """Assets on `platform` across every login. One seen through several logins is served by the newest."""
    directory = config.config_dir() / "logins"
    logins = sorted(
        ((path.stem, config.read_json(path)) for path in directory.glob("*.json")),
        key=lambda item: item[1].get("issued_at") or 0,
        reverse=True,
    )
    seen: dict[str, _Seen] = {}
    for login_id, login in logins:
        for entry in login.get("assets", []):
            asset_id = str(entry.get("id") or "").strip()
            if entry.get("platform") != platform or not asset_id or asset_id in seen:
                continue
            scopes = frozenset(login["scopes"]) if isinstance(login.get("scopes"), list) else None
            asset = Asset(platform, asset_id, entry.get("username"), entry.get("name"), login_id, scopes=scopes)
            seen[asset_id] = _Seen(asset, entry, login)
    return list(seen.values())


def _token(item: _Seen) -> str:
    entry, login = item.entry, item.login
    if "via" in entry:
        through = str(entry["via"])
        token = next((other.get("token") for other in login.get("assets", []) if str(other.get("id")) == through), "")
    elif str(entry.get("id")) == str(login.get("user_id")):
        token = entry.get("token") or login.get("token", "")
    else:
        token = entry.get("token", "")
    if not token:
        raise NotAuthorized(
            f"Login {item.asset.login} holds no token for {item.asset.label()}. "
            f"Run `skit auth login {item.asset.platform}` again."
        )
    return token


def _given(ref: str | None) -> str | None:
    """The ref without surrounding blanks; a blank one counts as none given."""
    return (ref or "").strip() or None


def _match(platform: Platform, ref: str, found: list[Asset], *, source: str | None = None) -> Asset:
    wanted = ref.casefold()
    matches = [
        asset
        for asset in found
        if wanted == asset.id
        or (asset.name and wanted == asset.name.casefold())
        or (asset.username and wanted.removeprefix("@") == asset.username.casefold())
    ]
    if len(matches) == 1:
        return matches[0]
    if matches:
        named = f"{source} is set to {ref!r}, which" if source else repr(ref)
        fix = f"Set {source} to an id, or name one with --as" if source else "Name one by id"
        raise InvalidRequest(
            f"{named} matches several {platform.asset_kind}s: {_labels(matches)}. {fix}.",
            details={"assets": [_brief(asset) for asset in matches]},
        )
    named = f"{source} is set to {ref!r}, but no" if source else "No"
    fix = f"Unset {source} or name one with --as" if source else f"To add one, run `skit auth login {platform.name}`"
    raise NotFound(
        f"{named} logged-in {platform.asset_kind} matches {'it' if source else repr(ref)}. "
        f"Logged in: {_labels(found)}. {fix}.",
        details={"assets": [_brief(asset) for asset in found]},
    )


def _labels(assets: list[Asset]) -> str:
    return ", ".join(asset.label() for asset in assets)


def _brief(asset: Asset) -> dict[str, str]:
    return {
        key: value for key, value in {"id": asset.id, "username": asset.username, "name": asset.name}.items() if value
    }
