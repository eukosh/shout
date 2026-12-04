"""Facebook Pages, on each Page's own token."""

from ..core.platforms import Platform, register
from ..meta.graph import FACEBOOK_HOST, Graph

PLATFORM = register(
    Platform(
        name="facebook",
        alias="fb",
        tool_prefix="fb",
        title="Facebook Pages",
        asset_kind="Facebook Page",
        provider="meta",
        app_id_key="app_id",
    )
)

graph = Graph(FACEBOOK_HOST)
