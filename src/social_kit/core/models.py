"""Model pieces every platform uses."""

from datetime import UTC, datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel

from .assets import Asset

Time = Annotated[datetime, AfterValidator(lambda value: value.astimezone(UTC))]
"""A time, always serialised as RFC 3339 UTC with Z."""


class ActingAsset(BaseModel):
    """The asset that acted."""

    id: str
    username: str | None = None

    @classmethod
    def of(cls, asset: Asset) -> Self:
        return cls(id=asset.id, username=asset.username)
