"""`--save`: attachments fetched from the CDN into a folder."""

import httpx
import pytest

from social_kit.core import downloads
from social_kit.core.errors import InvalidRequest

URL = "https://cdn.example/x.png"


@pytest.fixture
def cdn(monkeypatch):
    def serve(body: bytes, **headers: str) -> None:
        response = httpx.Response(200, content=body, headers={"content-type": "image/png", **headers})
        monkeypatch.setattr(
            downloads, "_client", lambda: httpx.Client(transport=httpx.MockTransport(lambda _: response))
        )

    return serve


def test_a_planted_symlink_at_the_staging_name_is_left_alone(cdn, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("precious")
    folder = tmp_path / "saved"
    folder.mkdir()
    (folder / "m-1.png.part").symlink_to(victim)
    cdn(b"picture")

    path = downloads.save(URL, folder, "m-1")

    assert victim.read_text() == "precious"
    assert (path.is_symlink(), path.read_bytes()) == (False, b"picture")


def test_an_attachment_over_the_cap_is_refused_and_leaves_nothing(cdn, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "MAX_BYTES", 4)
    cdn(b"too large")

    with pytest.raises(InvalidRequest, match="larger than"):
        downloads.save(URL, tmp_path, "m-1")
    assert list(tmp_path.iterdir()) == []


class _CutOff(httpx.SyncByteStream):
    def __iter__(self):
        yield b"half"
        raise httpx.ReadError("cut off")


def test_a_download_cut_off_midway_leaves_no_staging_file(tmp_path, monkeypatch):
    response = httpx.Response(200, stream=_CutOff(), headers={"content-type": "image/png"})
    monkeypatch.setattr(downloads, "_client", lambda: httpx.Client(transport=httpx.MockTransport(lambda _: response)))

    with pytest.raises(Exception, match="Could not download"):
        downloads.save(URL, tmp_path, "m-1")
    assert list(tmp_path.iterdir()) == []
