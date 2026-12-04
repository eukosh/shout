from ...core import assets, audience, insights
from ...core.audience import Audience, By
from ...core.errors import SkitError
from ...core.insights import Insights, unix
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta import insights as meta_insights
from .. import PLATFORM, graph
from .. import insights as th_insights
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


@operation(platform=PLATFORM, noun="profile", verb="insights", safety="read", scopes=th_insights.SCOPES)
@insights.documented(th_insights.PROFILE)
def profile_insights(
    *, metric: list[str] | None = None, since: str | None = None, until: str | None = None, daily: bool = False
) -> Insights:
    """Your account's insights, totalled over the last 30 days unless since and until say otherwise.

    views (profile views) comes daily and is summed; followers_count is the latest count; clicks is
    {total, by_link: {url: n}}. With daily, only views is a daily series; the rest stay totals.

    Args:
        metric: A metric to read instead of the default set; repeat for several. Sent as typed. Known: {metrics}.
        since: Start of the range: ISO date or datetime (naive is local time), or a span back like 12h, 3d, 2w. Default: 30d.
        until: End of the range, in the same forms as since. Default: now.
        daily: One value per day instead of totals, for the metrics Meta has a daily series of.
    """
    asset = assets.current()
    names = insights.choose(metric, th_insights.PROFILE_DEFAULT, (), th_insights.PROFILE)
    start, end = insights.span(since, until)
    with meta_insights.refusals(names, th_insights.PROFILE, "th profile insights"):
        data = graph.get(f"/{asset.id}/threads_insights", metric=",".join(names), since=unix(start), until=unix(end))
    found = th_insights.read(data.get("data") or [], daily=daily)
    notes = []
    if daily and (as_totals := [name for name in names if name in found and not isinstance(found[name], list)]):
        notes.append(f"Meta has no daily series of {', '.join(as_totals)}; they are totals over the range.")
    missing = [name for name in names if name not in found]
    if missing:
        notes.append(th_insights.LEFT_OUT)
    used = meta_insights.bounds(data)
    return Insights(
        asset=ActingAsset.of(asset),
        since=used[0] or start,
        until=used[1] or end,
        metrics={name: found[name] for name in names if name in found},
        missing=missing or None,
        note=" ".join(notes) or None,
    )


BELOW_THRESHOLD = (801, 4279032)
"""Meta's code and subcode for a profile under 100 followers; its message comes in the account's language."""


@operation(platform=PLATFORM, noun="profile", verb="audience", safety="read", scopes=th_insights.SCOPES)
def profile_audience(*, by: list[By] | None = None) -> Audience:
    """Who follows your profile, by age, gender, country and city.

    One request per breakdown. Meta gives only the top 45 values of each, and nothing below 100 followers.

    Args:
        by: A breakdown to read: age, gender, country or city; repeat for several. Default: all four.
    """
    asset = assets.current()
    threshold = "Meta shows the audience of profiles with at least 100 followers."
    found = {}
    for key in audience.chosen(by):
        try:
            with meta_insights.refusals(["follower_demographics"], th_insights.PROFILE, "th profile audience"):
                data = graph.get(f"/{asset.id}/threads_insights", metric="follower_demographics", breakdown=key)
        except SkitError as e:
            meta = e.details.get("meta") or {}
            if (meta.get("code"), meta.get("error_subcode")) != BELOW_THRESHOLD:
                raise
            return audience.audience(ActingAsset.of(asset), {}, "followers", threshold)
        found[key] = meta_insights.demographics(data.get("data") or [])
    return audience.audience(ActingAsset.of(asset), found, "followers", threshold)
