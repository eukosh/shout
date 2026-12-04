from datetime import datetime

from pydantic import BaseModel

from social_kit.core.models import Time
from social_kit.core.output import jsonable


class Stamped(BaseModel):
    at: Time
    note: str | None = None


def test_times_go_out_as_utc_with_z_and_nulls_are_dropped():
    assert jsonable(Stamped(at="2026-01-02T05:04:05+0200")) == {"at": "2026-01-02T03:04:05Z"}
    assert jsonable(Stamped(at=datetime.fromisoformat("2026-01-02T03:04:05+00:00"))) == {"at": "2026-01-02T03:04:05Z"}
