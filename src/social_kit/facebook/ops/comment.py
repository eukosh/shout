import re

from ...core import assets, deletes, inputs, pages
from ...core.deletes import Deleted, Plan
from ...core.errors import InvalidRequest, SkitError
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.pages import edge
from .. import PLATFORM, graph
from ..models import Comment, WrittenComment
from .post import node

FIELDS = "id,message,created_time,from,is_hidden,like_count,comment_count,parent{id},permalink_url"
PAGE_CAP = 100
READ_SCOPES = ("pages_read_engagement", "pages_read_user_content")
WRITE_SCOPES = (*READ_SCOPES, "pages_manage_engagement")
COMMENT_ID = re.compile(r"\d+(_\d+)*")


@operation(platform=PLATFORM, noun="comment", verb="list", safety="read", scopes=READ_SCOPES, paginated=True)
def list_comments(post: str, *, limit: int = 25, cursor: str | None = None) -> pages.Listing[Comment]:
    """Top-level comments on a post or reel. Replies under them: `comment replies`.

    Args:
        post: The post's id or link, or a reel's video id, as `post get` takes them.
        limit: How many comments, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
    """
    target, _ = node(post)
    fetch = edge(graph, f"/{target}/comments", fields=FIELDS)
    listing = f"facebook comment list {target}"
    return _listing(pages.read(fetch, listing=listing, limit=limit, cursor=cursor, cap=PAGE_CAP), post=target)


@operation(platform=PLATFORM, noun="comment", verb="replies", safety="read", scopes=READ_SCOPES, paginated=True)
def list_replies(comment: str, *, limit: int = 25, cursor: str | None = None) -> pages.Listing[Comment]:
    """The replies under a comment.

    Args:
        comment: The comment's id.
        limit: How many replies, 1 to 500.
        cursor: The next_cursor of the previous page, to read on.
    """
    parent = comment_id(comment)
    fetch = edge(graph, f"/{parent}/comments", fields=FIELDS)
    listing = f"facebook comment replies {parent}"
    return _listing(pages.read(fetch, listing=listing, limit=limit, cursor=cursor, cap=PAGE_CAP))


@operation(platform=PLATFORM, noun="comment", verb="create", safety="write", pacing="reply", scopes=WRITE_SCOPES)
def create_comment(post: str, text: str | None = None, *, text_file: str | None = None) -> WrittenComment:
    """Comment on a post or reel as your Page.

    Args:
        post: The post's id or link, or a reel's video id, as `post get` takes them.
        text: What to say.
        text_file: Read the text from this file instead (on the command line, - reads standard input).
    """
    message = inputs.text(text, text_file)
    target, _ = node(post)
    created = graph.post(f"/{target}/comments", message=message)
    return _read_back(created["id"], {"message": message}, post=target)


@operation(platform=PLATFORM, noun="comment", verb="reply", safety="write", pacing="reply", scopes=WRITE_SCOPES)
def reply_to_comment(comment: str, text: str | None = None, *, text_file: str | None = None) -> WrittenComment:
    """Reply under a comment as your Page.

    Args:
        comment: The comment's id.
        text: What to say.
        text_file: Read the text from this file instead (on the command line, - reads standard input).
    """
    message = inputs.text(text, text_file)
    parent = comment_id(comment)
    created = graph.post(f"/{parent}/comments", message=message)
    return _read_back(created["id"], {"message": message, "parent": {"id": parent}})


@operation(platform=PLATFORM, noun="comment", verb="hide", safety="write", pacing="reply", scopes=WRITE_SCOPES)
def hide_comment(comment: str) -> WrittenComment:
    """Hide a comment on your Page's post from everyone but its author and their friends.

    Args:
        comment: The comment's id.
    """
    return _set_hidden(comment, True)


@operation(platform=PLATFORM, noun="comment", verb="unhide", safety="write", pacing="reply", scopes=WRITE_SCOPES)
def unhide_comment(comment: str) -> WrittenComment:
    """Show a hidden comment again.

    Args:
        comment: The comment's id.
    """
    return _set_hidden(comment, False)


@operation(platform=PLATFORM, noun="comment", verb="delete", safety="delete", scopes=WRITE_SCOPES)
def delete_comment(comment: str, *, confirm: str | None = None) -> Deleted:
    """Delete a comment on your Page's posts, or one your Page wrote. It can't be undone.

    Without confirm nothing is deleted: the answer is confirmation_required with the plan (the comment's
    text, link and time) and the command that deletes it.

    Args:
        comment: The comment's id.
        confirm: The comment's id again, once the user agreed to delete it.
    """
    target = comment_id(comment)

    def plan() -> Plan:
        data = graph.get(f"/{target}", fields=FIELDS)
        return Plan(
            kind="comment",
            id=target,
            text=data.get("message"),
            url=data.get("permalink_url"),
            created_time=data.get("created_time"),
        )

    return deletes.run(
        target=target, confirm=confirm, plan=plan, remove=lambda: graph.delete(f"/{target}").get("success") is not False
    )


def _set_hidden(comment: str, hidden: bool) -> WrittenComment:
    target = comment_id(comment)
    graph.post(f"/{target}", is_hidden="true" if hidden else "false")
    return _read_back(target, {"is_hidden": hidden})


def _read_back(comment: str, known: dict, *, post: str | None = None) -> WrittenComment:
    """The comment as Meta now has it; what the write itself told us when reading it fails, as the write is done."""
    try:
        data = graph.get(f"/{comment}", fields=FIELDS)
    except SkitError:
        data = {**known, "id": comment}
    return _comment(data, WrittenComment, post=post)


def comment_id(comment: str) -> str:
    given = comment.strip()
    if not COMMENT_ID.fullmatch(given):
        raise InvalidRequest(f"{given!r} is not a comment id. Comments are named by id, as `comment list` shows.")
    return given


def _listing(listing: pages.Listing, *, post: str | None = None) -> pages.Listing[Comment]:
    return pages.Listing(items=[_comment(item, post=post) for item in listing.items], next_cursor=listing.next_cursor)


def _comment[T: Comment](data: dict, model: type[T] = Comment, *, post: str | None = None) -> T:
    author = data.get("from") or {}
    return model.model_validate(
        {
            **data,
            "user_id": author.get("id"),
            "user_name": author.get("name"),
            "parent_id": (data.get("parent") or {}).get("id"),
            "post_id": post,
            "url": data.get("permalink_url"),
            "asset": ActingAsset.of(assets.current()),
        }
    )
