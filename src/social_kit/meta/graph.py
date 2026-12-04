"""The Graph API transport: one pinned version per host, the bound asset's token, `appsecret_proof` on every call."""

import functools
import hashlib
import hmac
from typing import Any

import httpx

from ..core import assets, config
from ..core.errors import NetworkError, NotAuthorized
from . import errors

FACEBOOK_HOST = "graph.facebook.com"
THREADS_HOST = "graph.threads.net"
# Bumped only in a release that passed the live suite.
VERSIONS = {FACEBOOK_HOST: "v26.0", THREADS_HOST: "v1.0"}


@functools.cache
def _client() -> httpx.Client:
    """Built on the first call, so proxy or certificate settings fail inside a command, not at import."""
    return httpx.Client(timeout=httpx.Timeout(30.0))


class Graph:
    """Calls one Graph host with the token of the asset the running operation acts as."""

    def __init__(self, host: str, *, secret: str = "app_secret"):
        self.base = f"https://{host}/{VERSIONS[host]}"
        self.secret = secret
        """Which of the Meta app credentials signs the calls."""

    def get(self, path: str, **params: Any) -> dict:
        return self._call("GET", path, params)

    def _call(self, method: str, path: str, params: dict[str, Any]) -> dict:
        token = assets.current().token
        secret = config.app_credential("meta", self.secret)
        if not secret:
            raise NotAuthorized("No Meta app credentials are set up. Run `skit auth login`.")
        params = {**params, "access_token": token, "appsecret_proof": appsecret_proof(secret, token)}
        return send(method, f"{self.base}{path}", params)


def send(method: str, url: str, params: dict[str, Any]) -> dict:
    """One Graph request as given: no token or proof added."""
    try:
        response = _client().request(method, url, params=params)
    except httpx.TransportError as e:
        raise NetworkError(f"Could not reach Meta ({type(e).__name__}). Retry later.", reason="meta_unavailable") from e
    if response.is_error:
        raise errors.from_response(response)
    return response.json()


def appsecret_proof(secret: str, token: str) -> str:
    return hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()
