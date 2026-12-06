"""Files fetched from a provider's CDN onto this machine (`--save`)."""

import mimetypes
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .errors import InvalidRequest, NetworkError

_TIMEOUT = httpx.Timeout(30.0, read=120.0)
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]+")
MAX_BYTES = 100 * 2**20
"""Largest attachment saved; Meta's own attachment limits are lower."""


def save(url: str, directory: str | Path, stem: str) -> Path:
    """`url` saved in `directory` (made if missing) as `stem` plus the extension its Content-Type names."""
    folder = Path(directory).expanduser()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise InvalidRequest(f"Can't save into {folder} ({e.strerror}). Pass a directory you can write to.") from e
    stem = _UNSAFE.sub("_", stem)[:120]
    try:
        with _client() as client, client.stream("GET", url) as response:
            response.raise_for_status()
            path = folder / f"{stem}{_extension(response.headers.get('content-type'), url)}"
            _stage(response, folder, path)
    except httpx.HTTPError as e:
        raise NetworkError(f"Could not download {url} ({type(e).__name__}). Retry later.") from e
    except OSError as e:
        raise InvalidRequest(f"Can't write into {folder} ({e.strerror}). Pass a directory you can write to.") from e
    return path


def _stage(response: httpx.Response, folder: Path, path: Path) -> None:
    """Stream into a staging file only this call created, then move it onto `path`."""
    if int(response.headers.get("content-length") or 0) > MAX_BYTES:
        raise _too_large(path)
    descriptor, staging = tempfile.mkstemp(dir=folder, prefix=f".{path.name}.", suffix=".part")
    try:
        with os.fdopen(descriptor, "wb") as file:
            written = 0
            for chunk in response.iter_bytes():
                written += len(chunk)
                if written > MAX_BYTES:
                    raise _too_large(path)
                file.write(chunk)
        os.replace(staging, path)
    except BaseException:
        Path(staging).unlink(missing_ok=True)
        raise


def _too_large(path: Path) -> InvalidRequest:
    return InvalidRequest(f"{path.name} is larger than {MAX_BYTES // 2**20} MB, so it wasn't saved.")


def _extension(content_type: str | None, url: str) -> str:
    found = mimetypes.guess_extension((content_type or "").split(";")[0].strip().lower())
    return found or Path(urlsplit(url).path).suffix.lower()


def _client() -> httpx.Client:
    return httpx.Client(timeout=_TIMEOUT, follow_redirects=True)
