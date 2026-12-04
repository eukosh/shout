from ...core import assets
from ...core.models import ActingAsset
from ...core.operation import operation
from .. import PLATFORM, graph
from ..models import Page

FIELDS = "id,name,username,about,category,followers_count,link"


@operation(
    platform=PLATFORM, noun="page", verb="get", safety="read", scopes=("pages_show_list", "pages_read_engagement")
)
def get_page() -> Page:
    """Your Page: name, about, category, followers and link."""
    asset = assets.current()
    data = graph.get(f"/{asset.id}", fields=FIELDS)
    url = data.get("link") or f"https://www.facebook.com/{asset.id}"
    return Page.model_validate({**data, "url": url, "asset": ActingAsset.of(asset)})
