from ...core import assets, links
from ...core.models import ActingAsset
from ...core.operation import operation
from .. import PLATFORM, graph
from ..discovery import discover
from ..models import Profile
from .post import SITES

FIELDS = "id,username,name,biography,website,profile_picture_url,followers_count,follows_count,media_count"


@operation(
    platform=PLATFORM,
    noun="profile",
    verb="get",
    safety="read",
    scopes=("instagram_basic", "pages_read_engagement", "instagram_manage_insights"),
)
def get_profile(user: str | None = None) -> Profile:
    """An Instagram profile: name, bio, website, picture, and follower, following and post counts.

    Yours, or with a user, another Business or Creator account's (business discovery).

    Args:
        user: Another account's @username or profile link. Omit for your own.
    """
    asset = assets.current()
    if user is None:
        data = graph.get(f"/{asset.id}", fields=FIELDS)
    else:
        data = discover(links.username(user, sites=SITES), FIELDS)
    return Profile.model_validate(
        {**data, "url": f"https://www.instagram.com/{data['username']}/", "asset": ActingAsset.of(asset)}
    )
