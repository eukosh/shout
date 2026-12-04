from ...core import assets
from ...core.models import ActingAsset
from ...core.operation import operation
from .. import PLATFORM, graph
from ..models import Profile

FIELDS = "id,username,name,biography,website,profile_picture_url,followers_count,follows_count,media_count"


@operation(
    platform=PLATFORM,
    noun="profile",
    verb="get",
    safety="read",
    scopes=("instagram_basic", "pages_read_engagement"),
)
def get_profile() -> Profile:
    """Your Instagram profile: name, bio, website, picture, and follower, following and post counts."""
    asset = assets.current()
    data = graph.get(f"/{asset.id}", fields=FIELDS)
    return Profile.model_validate(
        {**data, "url": f"https://www.instagram.com/{data['username']}/", "asset": ActingAsset.of(asset)}
    )
