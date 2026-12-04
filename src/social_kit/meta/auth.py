"""Meta logins: pasted tokens checked with `debug_token`, asset discovery, and live checks of stored logins.

Facebook tokens (system user or user) are debugged with the app token `{app_id}|{app_secret}`, Threads
tokens with `TH|{threads_app_id}|{threads_app_secret}`; app-token calls carry no `appsecret_proof`.
"""

import time
from dataclasses import dataclass
from typing import Any

from ..core import config, logins
from ..core.errors import InvalidRequest, NetworkError, NotAuthorized, SkitError
from . import graph
from .graph import FACEBOOK_HOST, THREADS_HOST

PROVIDER = "meta"
PAGE_FIELDS = "id,name,username,access_token,instagram_business_account{id,username,name}"
NO_PAGES = (
    "This token sees no Facebook Page. In Business settings, assign the Page to the system user (its linked "
    "Instagram account comes with it), then paste the same token again; if it still sees nothing, generate a new "
    "token."
)
KEEP_NEVER = "A system-user token generated with Expiration: Never doesn't expire."
INACTIVE_APP = (
    "Meta invalidates the tokens of an app that made no API calls for 90 days. Run `skit auth login` again; "
    "any skit command keeps the app active."
)
SYSTEM_USER_STEPS = """\
Paste a system-user token. To make one, in Business settings (https://business.facebook.com/latest/settings/system_users):
  1. Pick the business portfolio that owns your Page and app, and add a system user named social-kit (Employee).
  2. Assign assets: your Page without full control (its linked Instagram account comes with it), and your app with
     full control.
  3. Generate token: pick your app, Expiration: Never, and untick every permission the dialog marks as not added to
     the app (keeping one would add it and accept the Product Catalog Terms).
A long-lived Threads token goes in the same way."""
THREADS_STEPS = """\
Paste a long-lived Threads token: in your app's dashboard, Use cases > Access the Threads API > Settings >
User Token Generator, generate a token for your Threads account."""
REVOKE = (
    "skit deleted only its local copy. To revoke access too: Facebook Settings > Business Integrations "
    "(https://www.facebook.com/settings/?tab=business_tools) for Facebook Login, Business settings > System users > "
    "Revoke tokens for a system user, and Threads Settings > Account > Website permissions for Threads."
)


@dataclass(frozen=True)
class App:
    """One of the Meta app's two credential pairs, and the host its tokens are checked on."""

    host: str
    id_key: str
    secret_key: str
    token_prefix: str
    login_prefix: str
    title: str

    def variables(self) -> str:
        return " and ".join(f"SKIT_{PROVIDER}_{key}".upper() for key in (self.id_key, self.secret_key))


FACEBOOK = App(FACEBOOK_HOST, "app_id", "app_secret", "", "facebook", "Facebook")
THREADS = App(THREADS_HOST, "threads_app_id", "threads_app_secret", "TH|", "threads", "Threads")


def app_for_token(token: str) -> App:
    """Threads user tokens start with TH; Facebook ones (EAA…) don't."""
    return THREADS if token.startswith("TH") else FACEBOOK


def app_for_login(login: dict) -> App:
    return THREADS if login.get("kind") == "threads" else FACEBOOK


def missing_credentials(app: App) -> list[str]:
    return [key for key in (app.id_key, app.secret_key) if not config.app_credential(PROVIDER, key)]


@dataclass(frozen=True)
class Pasted:
    """A pasted token Meta confirmed, not yet saved."""

    app: App
    token: str
    kind: str
    debug: dict
    credentials: dict[str, str]
    """The app credentials it was checked with."""
    new_credentials: bool
    """The credentials came from the user just now and are saved with the login."""

    @property
    def expires_at(self) -> int:
        return int(self.debug.get("expires_at") or 0)


def inspect(token: str, credentials: dict[str, str] | None = None) -> Pasted:
    """Check a pasted token with Meta: valid, issued by this app, and of a kind skit can use."""
    token = token.strip()
    if not token:
        raise InvalidRequest("No token was pasted.")
    app = app_for_token(token)
    if credentials:
        given = dict(credentials)
    else:
        if missing_credentials(app):
            raise NotAuthorized(
                f"No {app.title} app credentials are set up. Set {app.variables()}, "
                "or run `skit auth login --token` in a terminal to enter them."
            )
        given = {key: str(config.app_credential(PROVIDER, key)) for key in (app.id_key, app.secret_key)}
    data = _debug(app, given, token)
    app_id = given[app.id_key]
    if data.get("app_id") and str(data["app_id"]) != app_id:
        raise NotAuthorized(
            f"This token belongs to another app ({data.get('application') or data['app_id']}), not to your "
            f"app {app_id}. Generate the token for your own app and paste it again.",
            reason="token_other_app",
        )
    if not data.get("is_valid"):
        reason = (data.get("error") or {}).get("message") or "no reason given"
        raise NotAuthorized(f"Meta says this token isn't valid ({reason}). Generate a new one and paste it again.")
    kind = "threads" if app is THREADS else _facebook_kind(data)
    return Pasted(app, token, kind, data, given, new_credentials=bool(credentials))


def _facebook_kind(data: dict) -> str:
    kind = str(data.get("type") or "SYSTEM_USER").upper().replace(" ", "_")
    if kind == "PAGE":
        raise InvalidRequest("That's a Page token. Paste the system user's token; skit reads the Page tokens from it.")
    return "oauth" if kind == "USER" else "system_user"


def save(pasted: Pasted) -> str:
    """Discover the token's assets and store the login; returns its id."""
    secret = pasted.credentials[pasted.app.secret_key]
    who, found = _discover(pasted.app, pasted.token, secret)
    if pasted.app is FACEBOOK and not any(entry["platform"] == "facebook" for entry in found):
        raise NotAuthorized(NO_PAGES, reason="no_pages")
    data = pasted.debug
    login_id = f"{pasted.app.login_prefix}-{data['user_id']}"
    login = {
        "kind": pasted.kind,
        "app_id": pasted.credentials[pasted.app.id_key],
        "user_id": str(data["user_id"]),
        **who,
        "token": pasted.token,
        "issued_at": data.get("issued_at"),
        "expires_at": int(data.get("expires_at") or 0),
        "data_access_expires_at": int(data.get("data_access_expires_at") or 0),
        "scopes": data.get("scopes", []),
        "assets": found,
    }
    if pasted.new_credentials:
        config.save_app_credentials(PROVIDER, pasted.credentials)
    logins.save(login_id, login)
    return login_id


def rediscover(login_id: str, login: dict) -> None:
    """Read the login's assets again with its stored token."""
    app = app_for_login(login)
    secret = config.app_credential(PROVIDER, app.secret_key)
    if not secret:
        raise NotAuthorized(f"No {app.title} app credentials are set up. Set {app.variables()}.")
    who, found = _discover(app, login.get("token", ""), secret)
    logins.update(login_id, {**who, "assets": found})


def check(login_id: str, login: dict) -> None:
    """One `debug_token` on the login's token, recorded as its last live check."""
    app = app_for_login(login)
    credentials = {key: config.app_credential(PROVIDER, key) or "" for key in (app.id_key, app.secret_key)}
    result: dict[str, Any] = {"at": int(time.time())}
    changes: dict[str, Any] = {}
    try:
        data = _debug(app, credentials, login.get("token", ""))
    except NetworkError:
        raise
    except SkitError as e:
        result |= {"valid": False, "error": str(e)}
    else:
        result["valid"] = bool(data.get("is_valid"))
        if not result["valid"]:
            result["error"] = (data.get("error") or {}).get("message") or "Meta reports the token as not valid."
        changes = {key: int(data[key] or 0) for key in ("expires_at", "data_access_expires_at") if key in data}
    if "inactive" in result.get("error", "").lower():
        result["error"] += f" {INACTIVE_APP}"
    logins.update(login_id, {**changes, "check": result, "previous_check": login.get("check")})


def _debug(app: App, credentials: dict[str, str], token: str) -> dict:
    app_token = f"{app.token_prefix}{credentials[app.id_key]}|{credentials[app.secret_key]}"
    try:
        answer = graph.send("GET", _url(app.host, "/debug_token"), {"input_token": token, "access_token": app_token})
    except NetworkError:
        raise
    except SkitError as e:
        raise NotAuthorized(
            f"Meta refused to check the token with app {credentials[app.id_key]} ({e}). "
            f"Check the {app.title} app id and secret.",
            details=e.details,
        ) from e
    return answer.get("data") or {}


def _discover(app: App, token: str, secret: str) -> tuple[dict, list[dict]]:
    """Who the token belongs to, and the assets it exposes."""
    if app is THREADS:
        me = _get(app.host, "/me", token, secret, fields="id,username,name")
        entry = {"platform": "threads", "id": str(me["id"]), "username": me.get("username"), "name": me.get("name")}
        who = {"username": me.get("username"), "name": me.get("name")}
        return _present(who), [_present({**entry, "token": token})]
    me = _get(app.host, "/me", token, secret, fields="id,name")
    pages = _all(app.host, "/me/accounts", token, secret, fields=PAGE_FIELDS, limit=100)
    found = [
        _present(
            {
                "platform": "facebook",
                "id": str(page["id"]),
                "name": page.get("name"),
                "username": page.get("username"),
                "token": page.get("access_token"),
            }
        )
        for page in pages
    ]
    for page in pages:
        if linked := page.get("instagram_business_account"):
            found.append(
                _present(
                    {
                        "platform": "instagram",
                        "id": str(linked["id"]),
                        "username": linked.get("username"),
                        "name": linked.get("name"),
                        "via": str(page["id"]),
                    }
                )
            )
    return _present({"name": me.get("name")}), found


def _get(host: str, path: str, token: str, secret: str, **params: Any) -> dict:
    signed = {**params, "access_token": token, "appsecret_proof": graph.appsecret_proof(secret, token)}
    return graph.send("GET", _url(host, path), signed)


def _all(host: str, path: str, token: str, secret: str, **params: Any) -> list[dict]:
    items: list[dict] = []
    while True:
        page = _get(host, path, token, secret, **params)
        items += page.get("data", [])
        paging = page.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after")
        if not paging.get("next") or not after:
            return items
        params["after"] = after


def _url(host: str, path: str) -> str:
    return f"https://{host}/{graph.VERSIONS[host]}{path}"


def _present(values: dict) -> dict:
    return {key: value for key, value in values.items() if value is not None}
