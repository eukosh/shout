from datetime import datetime

from ...core import assets, audience, insights
from ...core.audience import Audience, By
from ...core.errors import InvalidRequest
from ...core.insights import Insights, Point, unix
from ...core.models import ActingAsset
from ...core.operation import operation
from ...meta import insights as meta_insights
from .. import PLATFORM, graph
from .. import insights as fb_insights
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


@operation(platform=PLATFORM, noun="page", verb="insights", safety="read", scopes=fb_insights.SCOPES)
@insights.documented(fb_insights.PAGE)
def page_insights(
    *,
    metric: list[str] | None = None,
    breakdown: list[str] | None = None,
    since: str | None = None,
    until: str | None = None,
    daily: bool = False,
) -> Insights:
    """Your Page's insights, totalled over the last 30 days unless since and until say otherwise.

    Meta totals over at most 93 days. page_follows is the follower count on the last day. Daily values are
    read in 93-day windows and stitched. Earnings metrics (content_monetization_earnings,
    monetization_approximate_earnings) pass through metric as Meta gives them, for Page admins.

    Args:
        metric: A metric to read instead of the default set; repeat for several. Sent as typed. Known: {metrics}.
        breakdown: Split each total by this; repeat for several. With the default set, only the metrics that take it are read. Known: {breakdowns}.
        since: Start of the range: ISO date or datetime (naive is local time), or a span back like 12h, 3d, 2w. Default: 30d.
        until: End of the range, in the same forms as since. Default: now.
        daily: One value per day instead of totals.
    """
    asset = assets.current()
    breakdowns = list(breakdown or ())
    if daily and breakdowns:
        raise InvalidRequest("Breakdowns apply to totals only. Leave out daily or breakdown.")
    names = insights.choose(metric, fb_insights.PAGE_DEFAULT, breakdowns, fb_insights.PAGE)
    start, end = insights.span(since, until)
    metrics: dict = {}
    spans = []
    if daily:
        parts: dict[str, list[list[Point]]] = {}
        for first, last in insights.windows(start, end, fb_insights.RANGE_CAP):
            data = _read(asset.id, names, first, last, "day", ())
            for name, points in meta_insights.series(data.get("data") or []).items():
                parts.setdefault(name, []).append(points)
            spans.append(meta_insights.bounds(data))
        metrics = {name: insights.stitch(found) for name, found in parts.items()}
    else:
        summed = [name for name in names if name not in fb_insights.RUNNING]
        running = [name for name in names if name in fb_insights.RUNNING]
        for group, period, split in ((summed, "total_over_range", breakdowns), (running, "day", ())):
            if group:
                data = _read(asset.id, group, start, end, period, split)
                metrics.update(fb_insights.read(data.get("data") or [], split))
                spans.append(meta_insights.bounds(data))
    missing = [name for name in names if name not in metrics]
    return Insights(
        asset=ActingAsset.of(asset),
        since=spans[0][0] or start,
        until=spans[-1][1] or end,
        metrics={name: metrics[name] for name in names if name in metrics},
        missing=missing or None,
        note="Meta left out metrics it has no value for." if missing else None,
    )


@operation(platform=PLATFORM, noun="page", verb="audience", safety="read", scopes=fb_insights.SCOPES)
def page_audience(*, by: list[By] | None = None) -> Audience:
    """Who follows your Page, by country and city, as of the latest day Meta has.

    One request per breakdown. Meta gives only the top 45 values of each, nothing below 100 followers,
    and no age or gender for Pages since 2024.

    Args:
        by: A breakdown to read: country or city; repeat for both. Default: both.
    """
    asset = assets.current()
    keys = audience.chosen(by, ("country", "city"))
    if gone := [key for key in keys if key in ("age", "gender")]:
        raise InvalidRequest(
            f"Meta removed Page age and gender data in 2024. Leave out {' and '.join(gone)}; country and city remain."
        )
    found = {}
    for key in keys:
        metric = f"page_follows_{key}"
        with meta_insights.refusals([metric], fb_insights.PAGE, "fb page audience"):
            data = graph.get(f"/{asset.id}/insights", metric=metric, period="day")
        value = fb_insights.read(data.get("data") or []).get(metric)
        found[key] = value if isinstance(value, dict) else {}
    threshold = "Meta shows a Page's audience from 100 followers."
    return audience.audience(ActingAsset.of(asset), found, "followers", threshold)


def _read(page: str, names: list[str], first: datetime, last: datetime, period: str, breakdowns: list) -> dict:
    with meta_insights.refusals(names, fb_insights.PAGE, "fb page insights", fb_insights.RANGE_CAP.days):
        return graph.get(
            f"/{page}/insights",
            metric=",".join(names),
            period=period,
            since=unix(first),
            until=unix(last),
            **({"breakdown": ",".join(breakdowns)} if breakdowns else {}),
        )
