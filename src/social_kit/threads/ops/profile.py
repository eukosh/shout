from ...core import assets
from ...core.models import ActingAsset
from ...core.operation import operation
from .. import PLATFORM, graph
from ..models import Profile

FIELDS = "id,username,name,threads_profile_picture_url,threads_biography,is_verified"


@operation(platform=PLATFORM, noun="profile", verb="get", safety="read", scopes=("threads_basic",))
def get_profile() -> Profile:
    """Your Threads profile: name, bio, picture and whether it is verified."""
    asset = assets.current()
    data = graph.get(f"/{asset.id}", fields=FIELDS)
    return Profile.model_validate(
        {**data, "url": f"https://www.threads.com/@{data['username']}", "asset": ActingAsset.of(asset)}
    )
