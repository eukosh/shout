"""What Instagram operations return."""

from typing import Literal

from pydantic import BaseModel, Field

from ..core.models import ActingAsset, Time, Written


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


class Post(BaseModel):
    """A photo, reel or carousel."""

    id: str
    kind: Literal["photo", "reel", "carousel"]
    caption: str | None = None
    media_url: str | None = Field(None, description="The photo or video file. Meta leaves it out for some reels.")
    thumbnail_url: str | None = Field(None, description="A reel's cover image.")
    permalink: str | None = None
    shortcode: str | None = None
    timestamp: Time | None = Field(None, description="When it was published.")
    like_count: int | None = Field(None, description="Absent when the owner hides likes.")
    comments_count: int | None = None
    is_comment_enabled: bool | None = None
    url: str
    asset: ActingAsset


class Comment(BaseModel):
    """A comment on a post, or a reply under one."""

    id: str
    text: str | None = None
    timestamp: Time | None = None
    username: str | None = Field(None, description="Who wrote it.")
    user_id: str | None = Field(None, description="Their Instagram-scoped id (Meta's from.id).")
    hidden: bool | None = None
    like_count: int | None = None
    parent_id: str | None = Field(None, description="The comment it replies to; absent on a top-level comment.")
    post_id: str | None = Field(None, description="The post it is on.")
    url: str | None = Field(None, description="The post it is on.")
    asset: ActingAsset


class WrittenComment(Comment, Written):
    """The comment as it stands after the write."""
