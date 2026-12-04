"""Where skit keeps its files, and the user's app credentials per provider."""

import json
import os
from pathlib import Path

from platformdirs import user_config_path

from .errors import NotAuthorized


def config_dir() -> Path:
    if value := os.environ.get("SKIT_CONFIG_DIR"):
        return Path(value).expanduser()
    return user_config_path("social-kit")


def app_credential(provider: str, key: str) -> str | None:
    """One app credential, e.g. ("meta", "app_secret"); `SKIT_META_APP_SECRET` overrides `app.json`."""
    if value := os.environ.get(f"SKIT_{provider}_{key}".upper()):
        return value
    return read_json(config_dir() / "app.json").get(provider, {}).get(key)


def read_json(path: Path) -> dict:
    """The file's JSON object, or {} when it doesn't exist."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise NotAuthorized(f"{path} is not valid JSON ({e}). Fix or delete it, then run `skit auth login`.") from e
    if not isinstance(data, dict):
        raise NotAuthorized(f"{path} does not hold a JSON object. Fix or delete it, then run `skit auth login`.")
    return data
