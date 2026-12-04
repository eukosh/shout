from social_kit.core import assets
from social_kit.core.operation import operation
from social_kit.instagram import PLATFORM

from .fakes import IG_ID, instagram, page, write_json, write_login


def test_a_nested_operation_keeps_the_asset_it_was_called_under(config_dir, registry):
    write_login(config_dir, page(), instagram(), page("200"), instagram("17841400000000002", "other", via="200"))
    write_json(config_dir / "defaults.json", {"instagram": IG_ID})

    @operation(platform=PLATFORM, noun="test", verb="inner", safety="read")
    def inner() -> str:
        return assets.current().id

    @operation(platform=PLATFORM, noun="test", verb="outer", safety="read")
    def outer() -> tuple[str, str]:
        return assets.current().id, inner()

    assert outer(asset="@other") == ("17841400000000002", "17841400000000002")
