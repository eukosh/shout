"""Time inputs (`--since`, `--until`): ISO date or datetime, or a span counted back from now."""

import re
from datetime import UTC, datetime, timedelta

from .errors import InvalidRequest

_SPAN = re.compile(r"(\d+)([hdw])", re.IGNORECASE)
_UNITS = {"h": "hours", "d": "days", "w": "weeks"}

FORMS = "an ISO date or datetime (2026-12-01, 2026-12-01T08:30, naive is local time) or a span back like 12h, 3d, 2w"


def parse(text: str, *, now: datetime | None = None) -> datetime:
    """`text` as an aware UTC time. A date is its local midnight."""
    given = text.strip()
    if span := _SPAN.fullmatch(given):
        amount, unit = int(span[1]), _UNITS[span[2].lower()]
        return (now or datetime.now(UTC)) - timedelta(**{unit: amount})
    try:
        parsed = datetime.fromisoformat(given)
    except ValueError:
        raise InvalidRequest(f"{given!r} is not a time. Use {FORMS}.") from None
    # astimezone() reads a naive time as the machine's local time.
    return parsed.astimezone(UTC)
