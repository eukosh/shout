"""FakeGraph and on-disk fixtures: logins, defaults and app credentials as skit stores them."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx

IG_ID = "17841400000000001"
PAGE_ID = "100000000000001"
USER_TOKEN = "user-token"
PAGE_TOKEN = "page-token"
APP_SECRET = "app-secret"


@dataclass
class FakeGraph:
    """Answers Graph calls from responses keyed by (method, host, path) and records every request."""

    responses: dict[tuple[str, str, str], httpx.Response | list[httpx.Response]] = field(default_factory=dict)
    calls: list[httpx.Request] = field(default_factory=list)

    def on(self, method: str, url: str, json_body: dict | None = None, *, status: int = 200) -> None:
        """`url` is host plus path, e.g. "graph.facebook.com/v26.0/123"."""
        host, _, path = url.partition("/")
        self.responses[(method, host, f"/{path}")] = httpx.Response(status, json=json_body or {})

    def on_each(self, method: str, url: str, *bodies: dict) -> None:
        """Answer successive calls with `bodies` in order, the last one repeating."""
        host, _, path = url.partition("/")
        self.responses[(method, host, f"/{path}")] = [httpx.Response(200, json=body) for body in bodies]

    def error(self, method: str, url: str, *, code: int, message: str = "Meta says no.", subcode=None, status=400):
        body = {"error": {"message": message, "type": "OAuthException", "code": code, "fbtrace_id": "trace"}}
        if subcode is not None:
            body["error"]["error_subcode"] = subcode
        self.on(method, url, body, status=status)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        key = (request.method, request.url.host, request.url.path)
        if key not in self.responses:
            return httpx.Response(404, json={"error": {"message": f"FakeGraph has no {key}", "code": 803}})
        answer = self.responses[key]
        if isinstance(answer, list):
            return answer.pop(0) if len(answer) > 1 else answer[0]
        return answer

    @property
    def params(self) -> dict[str, str]:
        """Query parameters of the last call."""
        return dict(self.calls[-1].url.params)


def write_app(config_dir: Path, **meta) -> None:
    write_json(config_dir / "app.json", {"meta": {"app_id": "1", "app_secret": APP_SECRET, **meta}})


def write_login(config_dir: Path, *assets: dict, login_id: str = "facebook-1", **overrides) -> None:
    """A Facebook login exposing `assets` (default: one Page with its linked Instagram account)."""
    login = {
        "kind": "oauth",
        "app_id": "1",
        "user_id": login_id.rpartition("-")[2],
        "token": USER_TOKEN,
        "issued_at": 1793103247,
        "expires_at": 0,
        "data_access_expires_at": 1800879246,
        "scopes": ["instagram_basic", "pages_show_list"],
        "assets": list(assets) or [page(), instagram()],
        **overrides,
    }
    write_json(config_dir / "logins" / f"{login_id}.json", login)


def page(page_id: str = PAGE_ID, name: str = "Language Ranch", username: str = "languageranch") -> dict:
    return {"platform": "facebook", "id": page_id, "name": name, "username": username, "token": PAGE_TOKEN}


def instagram(
    ig_id: str = IG_ID, username: str = "language_ranch", name: str = "Language Ranch", via: str = PAGE_ID
) -> dict:
    return {
        "platform": "instagram",
        "id": ig_id,
        "username": username,
        "name": name,
        "via": via,
    }


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def ig_user(**overrides) -> dict:
    """Instagram profile as Graph returns it."""
    return {
        "id": IG_ID,
        "username": "language_ranch",
        "name": "Language Ranch",
        "biography": "Learn languages on the ranch.",
        "website": "https://languageranch.example",
        "profile_picture_url": "https://scontent.example/pic.jpg",
        "followers_count": 120,
        "follows_count": 15,
        "media_count": 42,
        **overrides,
    }
