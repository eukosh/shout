"""What Facebook Page operations return."""

from typing import Literal

from pydantic import BaseModel, Field

from ..core.models import ActingAsset, Time, Written


class Page(BaseModel):
    id: str
    name: str | None = None
    username: str | None = None
    about: str | None = None
    category: str | None = None
    followers_count: int | None = None
    link: str | None = None
    url: str
    asset: ActingAsset


class Reactions(BaseModel):
    """Reaction counts by type. Meta counts Care as a like."""

    like: int | None = None
    love: int | None = None
    wow: int | None = None
    haha: int | None = None
    sad: int | None = None
    angry: int | None = None


class Post(BaseModel):
    """A text, link, photo, video or reel post."""

    id: str = Field(description="PAGEID_POSTID for posts; the video id for reels and videos read by video id.")
    kind: Literal["text", "link", "photo", "video", "reel"]
    message: str | None = Field(None, description="The text; a reel's or video's description.")
    title: str | None = Field(None, description="Videos and reels.")
    picture: str | None = Field(None, description="The image, or a video's thumbnail.")
    length: float | None = Field(None, description="Videos and reels, in seconds.")
    permalink_url: str | None = None
    created_time: Time | None = None
    scheduled_publish_time: Time | None = Field(None, description="Scheduled posts: when it goes out.")
    is_published: bool | None = None
    reactions: Reactions | None = Field(None, description="`post get` only.")
    url: str
    asset: ActingAsset


class WrittenPost(Post, Written):
    """The post as it stands after the write."""

    kind: Literal["text", "link", "photo", "video", "reel"] | None = Field(  # type: ignore[assignment]
        None, description="Absent when reading an edited post back failed."
    )
    note: str | None = Field(None, description="Set when reading the post back failed; the write went through.")


class Comment(BaseModel):
    """A comment on a post or reel, or a reply under one."""

    id: str
    message: str | None = None
    created_time: Time | None = None
    user_id: str | None = Field(None, description="Who wrote it (Meta's from.id); your Page's id when it was you.")
    user_name: str | None = Field(None, description="Their name (Meta's from.name).")
    is_hidden: bool | None = None
    like_count: int | None = None
    comment_count: int | None = Field(None, description="Replies under it.")
    parent_id: str | None = Field(None, description="The comment it replies to; absent on a top-level comment.")
    post_id: str | None = Field(None, description="The post or reel it is on, when known.")
    permalink_url: str | None = None
    url: str | None = None
    asset: ActingAsset


class WrittenComment(Comment, Written):
    """The comment as it stands after the write."""


class Story(BaseModel):
    """A Page story: up 24 hours after posting, then archived."""

    id: str = Field(description="The story's post id.")
    kind: Literal["photo", "video"]
    media_id: str | None = Field(None, description="The photo's or video's id.")
    status: str | None = Field(
        None, description="PUBLISHED, or ARCHIVED once it expired (kept when the archive is on)."
    )
    created_time: Time | None = None
    url: str
    asset: ActingAsset


class WrittenStory(Story, Written):
    """The story as posted."""

    note: str | None = Field(None, description="Set when the story wasn't listed yet when read back.")


class Deleted(BaseModel):
    """A post, story or comment deleted, as it stood just before."""

    id: str
    kind: Literal["text", "link", "photo", "video", "reel", "story", "comment", "reply"] | None = Field(
        None, description="Absent when it was already gone."
    )
    text: str | None = Field(None, description="The post's text or the comment, cut to 100 characters.")
    url: str | None = None
    created_time: Time | None = None
    scheduled_publish_time: Time | None = Field(
        None, description="A scheduled post's time to go out: deleting it cancels it."
    )
    already_gone: bool | None = Field(None, description="True when Meta had no such thing to delete; success too.")
    note: str | None = None
    asset: ActingAsset
