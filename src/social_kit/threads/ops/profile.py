import sys
import webbrowser
from urllib.parse import urlencode

from ...core import assets, links
from ...core.errors import SkitError
from ...core.models import ActingAsset
from ...core.operation import operation
from .. import PLATFORM, graph, reach
from ..models import FollowLink, Profile
from .post import DISCOVERY, SITES

FIELDS = "id,username,name,threads_profile_picture_url,threads_biography,is_verified"


@operation(platform=PLATFORM, noun="profile", verb="get", safety="read", scopes=("threads_basic", DISCOVERY))
def get_profile(user: str | None = None) -> Profile:
    """A Threads profile: name, bio, picture and whether it is verified.

    Yours, or with a user another account's, with its follower, like, quote, reply, repost and view counts
    (discovery: public profiles with 100 or more followers, 1,000 lookups a day; until the app passes
    App Review, only @threads, @meta, @instagram and @facebook).

    Args:
        user: Another account's @username or profile link. Omit for your own.
    """
    asset = assets.current()
    if user is None:
        data = graph.get(f"/{asset.id}", fields=FIELDS)
    else:
        try:
            found = graph.get("/profile_lookup", username=links.username(user, sites=SITES))
        except SkitError as e:
            raise reach.discovery(e) from e
        data = {
            **found,
            "threads_biography": found.get("biography"),
            "threads_profile_picture_url": found.get("profile_picture_url"),
        }
    return Profile.model_validate(
        {**data, "url": f"https://www.threads.com/@{data['username']}", "asset": ActingAsset.of(asset)}
    )


@operation(platform=PLATFORM, noun="profile", verb="follow", safety="read", scopes=("threads_basic",))
def follow(user: str, *, no_browser: bool = False) -> FollowLink:
    """Threads' page for following an account: its address, opened in the browser when run at a terminal.
    You click Follow there: the API has no follow call and skit follows no one.

    Args:
        user: The account's @username or profile link.
        no_browser: Only give the page's address, even at a terminal.
    """
    name = links.username(user, sites=SITES)
    url = f"https://www.threads.com/intent/follow?{urlencode({'username': name})}"
    opened = not no_browser and sys.stdin.isatty() and sys.stderr.isatty() and webbrowser.open(url)
    return FollowLink(
        username=name,
        url=url,
        opened=bool(opened),
        note=f"Click Follow on that page, signed in to threads.com as the account that should follow @{name}.",
        asset=ActingAsset.of(assets.current()),
    )
