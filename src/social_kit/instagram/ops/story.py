from ...core import assets, insights
from ...core.errors import InvalidRequest
from ...core.insights import Insights
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta.errors import MetaError
from .. import PLATFORM, graph
from .. import insights as ig_insights


@operation(platform=PLATFORM, noun="story", verb="insights", safety="read", scopes=ig_insights.SCOPES)
@insights.documented(ig_insights.STORY)
def story_insights(story: str, *, metric: list[str] | None = None, breakdown: list[str] | None = None) -> Insights:
    """A story's insights over its lifetime.

    By default reach, views, replies, shares, total_interactions, follows, profile_visits, navigation
    and link_clicks. Meta keeps them 24 hours after posting (longer in a highlight) and shows none under
    5 viewers. replies is 0 in the EU and Japan.

    Args:
        story: The story's id.
        metric: A metric to read instead of the default set; repeat for several. Sent as typed. Known: {metrics}.
        breakdown: Split each total by this; repeat for several. With the default set, only the metrics that take it are read. Known: {breakdowns}.
    """
    asset = assets.current()
    story_id = story.strip()
    if not story_id.isdigit():
        raise InvalidRequest(f"{story!r} is not a story id. Story ids are numbers, as story list gives them.")
    breakdowns = list(breakdown or ())
    names = insights.choose(metric, ig_insights.STORY_DEFAULT, breakdowns, ig_insights.STORY)
    extra = {"breakdown": ",".join(breakdowns)} if breakdowns else {}
    try:
        with ig_insights.refusals(names, ig_insights.STORY, "ig story insights"):
            data = graph.get(f"/{story_id}/insights", metric=",".join(names), **extra)
    except MetaError as e:
        if e.code != 10 or "not enough viewers" not in e.text.casefold():
            raise
        note = "Fewer than 5 accounts viewed this story; Meta shows story insights from 5 viewers."
        return Insights(asset=ActingAsset.of(asset), metrics={}, note=note)
    found = ig_insights.totals(data.get("data") or [], breakdowns)
    missing = [name for name in names if name not in found]
    return Insights(
        asset=ActingAsset.of(asset),
        metrics={name: found[name] for name in names if name in found},
        missing=missing or None,
        note="Meta left out metrics it has no value for." if missing else None,
    )
