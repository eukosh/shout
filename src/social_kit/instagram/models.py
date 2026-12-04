"""What Instagram operations return."""

from pydantic import BaseModel, Field

from ..core.models import ActingAsset


class Profile(BaseModel):
    id: str
    username: str
    name: str | None = None
    biography: str | None = None
    website: str | None = None
    profile_picture_url: str | None = None
    followers_count: int | None = None
    follows_count: int | None = None
    media_count: int | None = Field(None, description="Posts on the profile.")
    url: str
    asset: ActingAsset
