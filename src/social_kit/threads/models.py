"""What Threads operations return."""

from typing import Literal

from pydantic import BaseModel, Field

from ..core.models import ActingAsset, Time, Written

Kind = Literal["text", "image", "video", "carousel", "audio", "repost"]


class Profile(BaseModel):
    id: str
    username: str
    name: str | None = None
    threads_biography: str | None = None
    threads_profile_picture_url: str | None = None
    is_verified: bool | None = None
    url: str
    asset: ActingAsset


class Post(BaseModel):
    """A text, image, video or carousel post, or a repost of someone else's."""

    id: str
    kind: Kind = Field(description="text also covers posts with a GIF or a poll.")
    text: str | None = None
    username: str | None = Field(None, description="The author.")
    media_url: str | None = Field(None, description="The image or video file.")
    thumbnail_url: str | None = Field(None, description="A video's cover image.")
    alt_text: str | None = None
    link_attachment_url: str | None = None
    topic_tag: str | None = None
    permalink: str | None = None
    shortcode: str | None = None
    timestamp: Time | None = Field(None, description="When it was published.")
    is_quote_post: bool | None = None
    url: str
    asset: ActingAsset


class WrittenPost(Post, Written):
    """The post as published."""

    note: str | None = None


class Quota(BaseModel):
    """One of Meta's publishing limits, over a rolling window."""

    quota_usage: int | None = Field(None, description="Used in the window. Meta updates it with a delay.")
    quota_total: int | None = None
    left: int | None = None
    quota_duration: int | None = Field(None, description="The window, in seconds.")


class Quotas(BaseModel):
    posts: Quota | None = None
    replies: Quota | None = None
    deletes: Quota | None = None
    note: str | None = None
    asset: ActingAsset


class Deleted(BaseModel):
    """A post or reply deleted, as it stood just before."""

    id: str
    kind: Kind | None = Field(None, description="Absent when it was already gone.")
    text: str | None = Field(None, description="Cut to 100 characters.")
    url: str | None = None
    timestamp: Time | None = Field(None, description="When it was published.")
    already_gone: bool | None = Field(None, description="True when Meta had no such thing to delete; success too.")
    note: str | None = None
    asset: ActingAsset
