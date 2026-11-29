# Insights metrics, periods, breakdowns and errors (Instagram, Facebook Pages, Threads)

Research for [#26](https://github.com/eukosh/social-kit/issues/26), 2026-11-29. Graph API v27.0 (released 2026-11-04), Threads API v1.0. Builds on the insights sections of the three surface research docs (`research/instagram-api-surface`, `research/facebook-pages-api-surface`, `research/threads-api-surface`) and corrects them where noted.

Two kinds of claim, kept apart:

- **Documented**: Meta's reference, guide, changelog or blog, linked inline.
- **Observed**: read-only GETs on 2026-11-29 against the `social-kit` app (development mode, Standard Access) with the stored OAuth Page token for Language Ranch (Page `1291050850768488`, 0 followers) and `language_ranch` on Instagram (`17841467033749974`, 1 follower, reels and one carousel, no live story, no feed image), and the stored Threads token for `@language_ranch` (0 followers). 74 GETs, 2.5 s apart. No writes. Small accounts: anything gated on 100 followers was seen only from the refusing side.

Sources used throughout:
[IG User insights](https://developers.facebook.com/docs/instagram-platform/api-reference/instagram-user/insights) ·
[IG Media insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights) ·
[IG insights guide](https://developers.facebook.com/docs/instagram-platform/insights) ·
[IG changelog](https://developers.facebook.com/docs/instagram-platform/changelog) ·
[Page insights reference](https://developers.facebook.com/docs/graph-api/reference/insights/) ·
[Get Page Insights guide](https://developers.facebook.com/documentation/pages-api/platforminsights/page.md) ·
[Deprecated Page metrics](https://developers.facebook.com/documentation/pages-api/platforminsights/page/deprecated-metrics) ·
[Pages API changelog](https://developers.facebook.com/documentation/pages-api/changelog) ·
[Graph API changelog](https://developers.facebook.com/docs/graph-api/changelog/) ·
[v25.0 changelog](https://developers.facebook.com/docs/graph-api/changelog/version25.0) ·
[v26.0 changelog](https://developers.facebook.com/docs/graph-api/changelog/version26.0) ·
[v25.0 blog](https://developers.facebook.com/blog/post/2026/02/18/introducing-graph-api-v25-and-marketing-api-v25) ·
[v23.0 blog](https://developers.facebook.com/blog/post/2025/05/29/introducing-graph-api-v23-and-marketing-api-v23/) ·
[Video insights](https://developers.facebook.com/docs/graph-api/reference/video/video_insights/) ·
[Post insights](https://developers.facebook.com/docs/graph-api/reference/post/insights/) ·
[Threads insights guide](https://developers.facebook.com/docs/threads/insights) ·
[Threads insights reference](https://developers.facebook.com/documentation/threads/reference/insights) ·
[Threads changelog](https://developers.facebook.com/docs/threads/changelog) ·
[Graph API paging](https://developers.facebook.com/docs/graph-api/results) ·
[Field expansion](https://developers.facebook.com/docs/graph-api/guides/field-expansion)

## 1. Instagram (Facebook Login path, `graph.facebook.com`)

`GET /{ig-user-id}/insights`, `GET /{ig-media-id}/insights`. Permissions `instagram_basic`, `instagram_manage_insights`, `pages_read_engagement`. The Instagram Login path (`graph.instagram.com`, `instagram_business_manage_insights`) has the same metrics minus the FBL-only ones marked below.

### 1.1 Account metrics

Documented ([IG User insights](https://developers.facebook.com/docs/instagram-platform/api-reference/instagram-user/insights)); "Observed" column from live calls.

| Metric | Period | `metric_type` | Breakdowns | Observed |
|---|---|---|---|---|
| `reach` | `day` | `total_value`, `time_series` | `media_product_type`, `follow_type` | both types answer; `period=week` refused |
| `views` | `day` | `total_value` only | `follow_type`, `media_product_type` (doc says `follower_type`, see 1.5) | `time_series` refused |
| `accounts_engaged` | `day` | `total_value` | none | answers |
| `total_interactions` | `day` | `total_value` | `media_product_type` | answers |
| `likes`, `comments`, `shares`, `saves` | `day` | `total_value` | `media_product_type` | answer |
| `replies` (story replies) | `day` | `total_value` | none | answers |
| `reposts` | `day` | `total_value` | none | answers (added 2025-12-03) |
| `profile_links_taps` | `day` | `total_value` | `contact_button_type` | answers |
| `follows_and_unfollows` | `day` | `total_value` | `follow_type` | under 100 followers: silently missing from a multi-metric response, no error |
| `follower_demographics` | `lifetime` | `total_value` | `age`, `city`, `country`, `gender` | under 100 followers: `{"data": []}` |
| `engaged_audience_demographics` | `lifetime` | `total_value` | `age`, `city`, `country`, `gender` | `timeframe=last_30_days` refused (see below) |
| `follower_count`, `online_followers` | not in the metric table; named only in Limitations | | | accepted, `{"data": []}` with paging under 100 followers |

Breakdown values ([IG User insights](https://developers.facebook.com/docs/instagram-platform/api-reference/instagram-user/insights)): `media_product_type` = `AD`, `STORY`, `REEL`, `CAROUSEL_CONTAINER`, `POST`; `follow_type` = `FOLLOWER`, `NON_FOLLOWER`, `UNKNOWN`; `contact_button_type` = `BOOK_NOW`, `CALL`, `DIRECTION`, `EMAIL`, `INSTANT_EXPERIENCE`, `TEXT`, `UNDEFINED`. Breakdowns only with `total_value`. Observed: two breakdowns in one call work (`breakdown=media_product_type,follow_type` returns `dimension_keys` and `dimension_values` pairs).

Parameters:

- `since`/`until` (Unix seconds). **Max range 30 days**: observed `(#100) There cannot be more than 30 days (2592000 s) between since and until.` The reference states no max. Omitted: the reference says 24 h lookback; observed two daily values.
- **Retention 2 years**: observed `(#100) since param is not valid. Metrics data is available for the last 2 years` for 2024-11; a window 14 months back returned data. The guide's "User Metrics data is stored for up to 90 days" ([guide](https://developers.facebook.com/docs/instagram-platform/insights)) is contradicted live.
- `timeframe` (demographics, overrides `since`/`until`): the current reference lists `last_14_days`, `last_30_days`, `last_90_days`, `prev_month`, `this_month`, `this_week` and also says the first four are unsupported from v20.0. Observed: `last_30_days` refused with `(#100) The timeframe parameter specified last_30_days is no longer supported for engaged_audience_demographics and reached_audience_demographics starting from version 20+`. Valid: **`this_month`, `this_week`**.
- Thresholds (documented): `follower_count`, `online_followers`, `follows_and_unfollows`, `follower_demographics` need 100 followers; `engaged_audience_demographics` needs 100 engagements in the timeframe; `online_followers` covers the last 30 days; demographics return the top 45 values; data can lag 48 h; unavailable data is an empty set, not 0.
- Days end at 07:00/08:00 UTC (Pacific midnight) in observed `end_time`.

The parser's accepted name list (from the observed error, not proof each works): `reach, follower_count, website_clicks, profile_views, online_followers, accounts_engaged, total_interactions, likes, comments, shares, saves, replies, engaged_audience_demographics, reached_audience_demographics, follower_demographics, follows_and_unfollows, profile_links_taps, views, threads_likes, threads_replies, reposts, quotes, threads_followers, threads_follower_demographics, content_views, threads_views, threads_clicks, threads_reposts`. `website_clicks` and `profile_views` were removed in v21 per the earlier research; the `threads_*` names are undocumented here.

### 1.2 Media metrics

Documented ([IG Media insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)). All return `period: lifetime`, one value each.

| Kind | Metrics | Observed |
|---|---|---|
| FEED (image, carousel parent) | `comments`, `facebook_views`, `follows`, `likes`, `profile_activity`, `profile_visits`, `reach`, `reposts`, `saved`, `shares`, `total_interactions`, `views`, `total_comments`†, `total_likes`†, `total_views`† | carousel: all answer except `facebook_views` (see 1.5) |
| REELS | `comments`, `crossposted_views`, `facebook_views`, `ig_reels_avg_watch_time`, `ig_reels_video_view_total_time`, `likes`, `reach`, `reels_skip_rate`, `reposts`, `saved`, `shares`, `total_interactions`, `views`, `total_comments`†, `total_likes`†, `total_views`† | all answer except `crossposted_views`/`facebook_views` on a non-crossposted reel; `follows`, `profile_visits` refused for reels |
| STORY | `facebook_views`, `follows`, `link_clicks`†, `navigation`, `profile_activity`, `profile_visits`, `reach`, `replies`, `reposts`, `shares`, `total_interactions`, `views`, `total_views`† | not observed (no live story) |

† Facebook Login only. `total_*` added 2026-04-22 (organic plus boosted, matches the app's dashboard); `link_clicks` added 2026-06-22 ([changelog](https://developers.facebook.com/docs/instagram-platform/changelog)).

Breakdowns: `profile_activity` by `action_type` (`BIO_LINK_CLICKED`, `CALL`, `DIRECTION`, `EMAIL`, `OTHER`, `TEXT`); `navigation` by `story_navigation_action_type` (`SWIPE_FORWARD`, `TAP_BACK`, `TAP_EXIT`, `TAP_FORWARD`). Observed: `profile_activity&breakdown=action_type` with a 0 total returns no `breakdowns` block at all.

Limits (documented): carousel children have no insights (observed: `(#100) Field is not available for Carousel children media.`); story metrics live 24 h (longer if in a highlight), the `story_insights` webhook (FBL only) captures them; under 5 story viewers returns `(#10) Not enough viewers for the media to show insights`; story `replies` is 0 for EU and Japan; media metrics stored up to 2 years; `comments`, `likes`, `views`, `total_interactions` are organic only.

Media parser's accepted names (observed error): `impressions, reach, replies, saved, likes, comments, shares, total_interactions, follows, profile_visits, profile_activity, navigation, ig_reels_video_view_total_time, ig_reels_avg_watch_time, views, reels_skip_rate, reposts, facebook_views, crossposted_views, total_views, total_likes, total_comments, link_clicks, viewers, total_viewers`. `viewers`, `total_viewers` are undocumented and were refused for a reel ("does not support ... for this media product type"); they may be story-only.

### 1.3 Deprecated and removed (2025–2026)

| Metric | Level | Status |
|---|---|---|
| `impressions` | account, media | deprecated v22.0, all versions 2025-04-21; media created before 2024-07-02 keep it. Observed: absent from the account parser list; on a 2026 carousel `(#100) Starting from version v22.0 and above, the impressions metric is no longer supported for the queried media.` |
| `plays`, `clips_replays_count`, `ig_reels_aggregated_all_plays_count` | media | removed 2025-04-21, replaced by `views`. Observed: `plays` not in the parser list |
| `video_views`, `profile_views`, `website_clicks`, `email_contacts`, `get_direction_clicks`, `phone_call_clicks`, `text_message_clicks` | media / account | removed v21 (2024), per the earlier research |
| demographics `timeframe` `last_14_days`, `last_30_days`, `last_90_days`, `prev_month` | account | unsupported from v20 |

Added: `views` (2025-01-21), `reposts` and `reels_skip_rate` and `crossposted_views` and `facebook_views` (2025-12-03), `total_likes`/`total_comments`/`total_views` and `facebook_views` on feed and story (2026-04-22), `link_clicks` on stories (2026-06-22). No insights entries after that; the latest changelog entry is 2026-07-30.

### 1.4 Errors and partial failure (observed)

Every error below fails the whole request: no partial data comes back.

| Cause | Shape |
|---|---|
| Unknown or removed name | HTTP 400, code 100, `(#100) metric[N] must be one of the following values: ...` (N is the bad metric's index) |
| Metric not valid for this media kind | code 100, `(#100) The Media Insights API does not support the follows, profile_visits metric for this media product type.` (names every offender) |
| `impressions` on newer media | code 100, `Starting from version v22.0 and above, the impressions metric is no longer supported for the queried media.` |
| `facebook_views`/`crossposted_views` on media not on Facebook | HTTP 400, code **-1**, subcode **2207086**, message `Fatal`, `error_user_title` `Insights are not available` |
| Wrong `metric_type` | `(#100) The following metric (views) is incompatible with the metric type (time_series)` |
| Wrong `period` | `(#100) The following periods (week) are incompatible with the metric (reach)` |
| Bad breakdown name | `(#100) breakdown[0] must be one of the following values: country, city, age, gender, follow_type, media_product_type, contact_button_type` |
| Breakdown on a metric without it | documented: "An unknown error has occurred." |
| Range, retention, timeframe | see 1.1 |

Exception: a metric that is valid but unavailable (under the follower threshold) is dropped from the response silently.

### 1.5 Doc conflicts (Instagram)

1. `views` breakdown named `follower_type` in the table; live only `follow_type` is accepted (the bad-breakdown error lists the valid names).
2. `facebook_views` "supports Feed post, Reels, and Story" since 2026-04-22, but on a carousel and a reel that were never shared to Facebook it fails the whole request with 2207086. The error text mentions reels only.
3. Retention: 2 years (media reference, observed for account metrics) vs "90 days" (insights guide).
4. Demographic timeframes: listed and declared unsupported on the same page.
5. Media `period` parameter lists six values; responses are always `lifetime`.

## 2. Facebook Pages (`graph.facebook.com`, Page token)

`GET /{page-id}/insights`, `GET /{post-id}/insights`, `GET /{video-id}/video_insights`. Permissions `read_insights`, `pages_read_engagement` (video insights: `pages_manage_engagement`, `read_insights`), task ANALYZE. Parameters: `metric` (required; missing gives 3001/1504028), `period` (`day`, `week`, `days_28`, `month`, `lifetime`, `total_over_range`), `since`/`until`, `date_preset` (ignored when `since`/`until` are present), `breakdown`. There is no `metric_type`: the period picks the shape, and `total_over_range` gives one value for the range.

### 2.1 Page metrics still valid

Documented in the [reference](https://developers.facebook.com/docs/graph-api/reference/insights/); all observed answering on 2026-11-29 with `period=day`.

| Metric | Periods | Breakdown | Note |
|---|---|---|---|
| `page_media_view` | day, week, days_28 | `is_from_ads`, `is_from_followers` (values `"0"`/`"1"`) | "Facebook views"; replaces `page_impressions` |
| `page_total_media_view_unique` | day, week, days_28 | none | replaces `page_impressions_unique` (reach) |
| `page_post_engagements` | day, week, days_28 | | |
| `page_follows` | day | | lifetime follower total per day; replaces `page_fans` |
| `page_daily_follows`, `page_daily_follows_unique`, `page_daily_unfollows_unique` | day (`_unique`: day, week, days_28) | | descriptions "not defined" |
| `page_views_total` | day, week, days_28 | | profile views |
| `page_total_actions` | day, week, days_28 | | CTA and contact clicks |
| `page_video_views` | day, week, days_28 | | 3 s views |
| `page_actions_post_reactions_total` | day | | |
| `page_follows_country`, `page_follows_city` | day | | replacements named by the deprecation page, absent from the reference; observed accepted (`{"data": []}` on a 0-follower Page) |

Observed also: `period=total_over_range` with `since`/`until` returns one value per metric (good for "over 30 days").

The reference still lists many removed names (`page_impressions*`, `page_fans*`, `page_posts_impressions*`, `post_impressions*`): don't build from that list.

### 2.2 Post, video, reel and story metrics

| Object | Metrics (documented) | Observed |
|---|---|---|
| Post (`/{page-id}_{post-id}/insights`) | `post_media_view` (breakdowns `is_from_ads`, `is_from_followers`), `post_total_media_view_unique`, `post_clicks`, `post_clicks_by_type`, `post_reactions_by_type_total`, `post_reactions_{like,love,wow,haha,sorry,anger}_total`, `post_activity_by_action_type`, `post_video_views` (lifetime, day), `post_video_*` family, `content_monetization_earnings` (lifetime, day), `monetization_approximate_earnings` (day, lifetime) | `post_media_view` (with breakdown), `post_total_media_view_unique`, `post_clicks` answer. One 9-metric request on an album post returned code 2 "unexpected error" (`is_transient: true`); not retried, cause unknown |
| Video (`/{video-id}/video_insights`), lifetime | `total_video_views`, `total_video_views_unique`, `total_video_complete_views*`, `total_video_10s_views*`, `total_video_15s_views`, `total_video_30s_views`, `total_video_60s_excludes_shorter_views`, `total_video_avg_time_watched`, `total_video_view_total_time*`, `total_video_retention_graph*`, `total_video_reactions_by_type_total`, `total_video_stories_by_action_type`, demographic view breakdowns, live metrics, ad-break metrics | not observed (no video on the Page) |
| Reel (`/{video-id}/video_insights`), lifetime | `blue_reels_play_count`, `fb_reels_total_plays`, `fb_reels_replay_count`, `post_impressions_unique`, `post_video_avg_time_watched`, `post_video_view_time`, `post_video_followers`, `post_video_likes_by_reaction_type`, `post_video_social_actions`, `post_video_retention_graph` | not observed (no reel) |
| Story | v25 adds `PAGE_STORY_TOTAL_MEDIA_VIEW_UNIQUE` at `{stories-id}/insights/metric` ([blog](https://developers.facebook.com/blog/post/2026/02/18/introducing-graph-api-v25-and-marketing-api-v25)); the v25 changelog names the replacements `STORY_MEDIA_VIEW` and `STORY_TOTAL_MEDIA_VIEW_UNIQUE` | not observed (no live story); no current story-insights reference page found |

Note: the video_insights reference marks nothing deprecated, yet v25 removes `total_video_impressions*`, `total_video_views_unique`, `total_video_views_{paid,organic}_unique` and the reel metric `post_impressions_unique` is on the removal list too. Expect `post_impressions_unique` on a reel to fail; verify on a real reel before shipping reel insights.

### 2.3 Removed (2024–2026)

All return `(#100) The value must be a valid insights metric` in every API version.

| When | Metrics | Replacement |
|---|---|---|
| 2024-03-14 | 69 metrics: `page_engaged_users`, `page_consumptions`, `page_content_activity*`, `page_positive_feedback*`, `page_views_logged_in_*`, `page_views_by_*`, `page_fans_gender_age`, `page_follows_gender_age`, `page_follows_locale`, click and check-in breakdowns, `post_activity`, `post_activity_unique`, ... | none ([list](https://developers.facebook.com/documentation/pages-api/platforminsights/page/deprecated-metrics)) |
| 2025-11-15 | `page_fans`, `page_fans_locale`, `page_fans_city`, `page_fans_country`, `page_fan_adds`, `page_fan_adds_unique`, `page_fan_removes`, `page_fan_removes_unique`, `page_impressions`, `page_impressions_paid`, `page_impressions_viral`, `page_impressions_nonviral`, `post_impressions`, `post_impressions_paid`, `post_impressions_fan`, `post_impressions_organic`, `post_impressions_viral`, `post_impressions_nonviral` | `page_follows`, `page_follows_city`, `page_follows_country`, `page_media_view` (+`is_from_ads`), `post_media_view` (+`is_from_ads` / `is_from_followers`) |
| Announced "June 2026" (blog, reference) / "when v26.0 ships" (v25 changelog); the deprecation page files them under "June 15, 2025", apparently a typo | reach: `page_impressions_unique`, `page_impressions_{paid,viral,nonviral}_unique`, all `page_posts_impressions*`, `page_posts_served_impressions_organic_unique`, `post_impressions_unique`, `post_impressions_{paid,fan,organic,viral,nonviral}_unique`; 3 s viewers: `page_video_views_unique`, `post_video_views_unique`, `post_video_views_{paid,organic}_unique`, `total_video_views_unique`, `total_video_views_{paid,organic}_unique`; video: `total_video_impressions*`; story: `PAGE_STORY_IMPRESSIONS_BY_STORY_ID`, `PAGE_STORY_IMPRESSIONS_BY_STORY_ID_UNIQUE` | `page_total_media_view_unique`, `post_total_media_view_unique`, `page_media_view`/`post_media_view` for paid/organic, story `*_TOTAL_MEDIA_VIEW_UNIQUE` |

What happened: v26.0 shipped **2026-07-29** (not June); its changelog has no insights entry, and no later Pages changelog entry exists (latest 2026-01-30). Observed on 2026-11-29: `page_impressions_unique`, `page_impressions`, `page_fans`, `page_posts_impressions`, `page_video_views_unique`, `post_impressions_unique`, `post_impressions` all refused. So the announced reach removals have happened, at least for these names. `post_media_view` is **not** removed (one search summary claimed it was; live it answers).

### 2.4 Limits

- **Max range 93 days**, not the documented 90: observed code 100, subcode **1504016**, `error_user_title` `Time range too long`, `error_user_msg` `There cannot be more than 93 days (8035200 s) between since and from.`
- Retention: last 2 years ([reference](https://developers.facebook.com/docs/graph-api/reference/insights/)); unpublished Page data 5 days ([guide](https://developers.facebook.com/documentation/pages-api/platforminsights/page.md)).
- "Page Insights data is only available on Pages with 100 or more likes": contradicted live, the 0-follower Page returns real non-zero `page_media_view`, `page_views_total` and post values. Demographic metrics need 100 people (documented, not observable here).
- Omitted `since`/`until` with `period=day`: observed the last 2 days.
- Most metrics refresh daily; breakdowns return non-zero values only; Reels interactions are not in Page metrics (documented).
- Errors: invalid name gives `(#100) The value must be a valid insights metric` with **no index**; one bad metric fails the whole call (observed `page_media_view,page_impressions_unique`). Bisect, or check names against a local table before sending.

### 2.5 Monetisation

Documented: `content_monetization_earnings` (v23, "in development"): Page `day`, `week`, `days_28` with breakdown `earning_source`; post `lifetime`, `day`, no breakdown. `monetization_approximate_earnings`: Page `day`, `week`, `days_28`, `month`; post `day`, `lifetime`; breakdown `monetization_tool`. Neither breakdown's values are listed anywhere. Ad-break metrics (`page_daily_video_ad_break_*`, `post_video_ad_break_*`, `total_video_ad_break_*`, `creator_monetization_qualified_views`) also exist. Requirement: the requester must "access the monetization insights" ([guide](https://developers.facebook.com/documentation/pages-api/platforminsights/page.md)), which maps to the task `VIEW_MONETIZATION_INSIGHTS`; "Only Page admins can query earnings insights" ([video insights](https://developers.facebook.com/docs/graph-api/reference/video/video_insights/)). No separate permission beyond `read_insights` is named.

Observed: on the unmonetised Page, through the OAuth Page token whose user's tasks are `MANAGE CREATE_CONTENT MODERATE MESSAGING ADVERTISE ANALYZE MANAGE_LEADS` (no `VIEW_MONETIZATION_INSIGHTS` listed, per [#24](https://github.com/eukosh/social-kit/issues/24)), both Page-level metrics answered with zeros. Shapes differ: `content_monetization_earnings` values are objects `{"currency": "USD", "microAmount": 0}`; `monetization_approximate_earnings` values are plain numbers ("in USD"). Whether a non-MANAGE user is refused was not tested.

## 3. Threads (`graph.threads.net/v1.0`)

Permission `threads_manage_insights` (plus `threads_basic`).

### 3.1 Profile metrics (`GET /{threads-user-id}/threads_insights`)

| Metric | Shape | `since`/`until` | Observed |
|---|---|---|---|
| `views` | `values[]` daily time series, `period: day` | yes | profile views ("The number of times your profile was viewed.") |
| `likes`, `replies` (top-level only), `reposts`, `quotes` | `total_value` | yes | answer |
| `clicks` | `link_total_values[]`: `{value, link_url}` per link | yes | answers; added 2025-07-02 |
| `followers_count` | `total_value` | documented not supported | `since`/`until` accepted and ignored, no error |
| `follower_demographics` | `total_value`, exactly one `breakdown`: `country`, `city`, `age`, `gender` | not supported | under 100 followers: code **801**, subcode **4279032**, `error_user_title`/`error_user_msg` localised to the account's language (German here) |

- Default range yesterday through today ([reference](https://developers.facebook.com/documentation/threads/reference/insights)). `since`/`until` take Unix seconds or `YYYY-MM-DD`.
- Earliest timestamp 1712991600 (2024-04-13), "not guaranteed before June 1, 2024" ([guide](https://developers.facebook.com/docs/threads/insights)). Now moot: observed `since param is not valid. Metrics data is available for the last 2 years` (code 100, `THApiException`) for 2024-06-01, so the floor is a rolling 2 years. Max range not observed beyond 30 days; none documented.
- Since 2026-01-30, `followers_count` and `follower_demographics` also work for profiles without a linked Instagram account ([changelog](https://developers.facebook.com/docs/threads/changelog)).
- Observed: response ids use a different user id (`17841455232351436/insights/views/day`) from the Threads user id (`40052343924364138`). Don't parse ids out of `id`.

### 3.2 Post and reply metrics (`GET /{threads-media-id}/insights`)

Documented: `views`, `likes`, `replies`, `reposts`, `quotes`, `shares`, all `lifetime`. `views` and `shares` still "in development" (observed descriptions say so). `replies` on a root post counts all replies, on a reply only direct ones; nested replies' metrics aren't included; `REPOST_FACADE` media return `[]`. `shares` was added 2024-10-28.

Observed: all six answer on a root post (and on a reply, per [#24](https://github.com/eukosh/social-kit/issues/24)). **`clicks` also answers at post level** (`id` `.../insights/threads_media_clicks/lifetime`) though documented only for the profile. Response `id`s carry internal names (`thread_replies`, `thread_shares`, `threads_media_clicks`); `name` keeps the public one.

### 3.3 Errors

Unknown metric: observed **HTTP 500**, code 100, `THApiException`, `metric[1] must be one of the following values: likes, replies, followers_count, follower_demographics, reposts, views, quotes, clicks`. Whole request fails. No Threads insights deprecations in 2025–2026.

## 4. Bulk reads through field expansion

Not documented for insights on any platform ([field expansion guide](https://developers.facebook.com/docs/graph-api/guides/field-expansion) covers only `.limit()` and nesting). Observed working:

| Call | Result |
|---|---|
| IG `/{ig-user-id}/media?fields=id,media_product_type,insights.metric(reach,views,likes)` | each media item carries `insights.data` |
| same with `insights.metric(reach,ig_reels_avg_watch_time)` over reels and a carousel | reels get both; the carousel gets only `reach`, **no error** (unlike the direct call, which fails) |
| same with `insights.metric(reach,plays)` | whole list call fails with the `metric[1] must be one of` error |
| FB `/{page-id}/published_posts?fields=id,created_time,insights.metric(post_media_view,post_total_media_view_unique,post_clicks)` | works; each post's insights carry their own `paging`; `post_total_media_view_unique` came back twice, once `lifetime` and once `day` with two values |
| same with a removed metric | whole call fails, `The value must be a valid insights metric` |
| FB `/{page-id}?fields=insights.metric(page_media_view,page_follows).period(day)` | works |
| Threads `/me/threads?fields=id,insights.metric(views,likes)` | works |
| Threads `/me/threads?fields=id,views,like_count` | unknown fields silently ignored, only `id` returned |

Caveats: one invalid name kills the whole list call; IG kind-specific metrics are dropped quietly for other kinds (so "top posts by reach over 30 days" can be one call over `/media` filtered by `timestamp`); expansion presumably counts toward the same rate limits (not documented); media metrics are lifetime, so the account-level 30-day window doesn't limit them.

## 5. Paging of time series

Documented: time-based paging with `since`/`until`, `previous`/`next` links; keep spans to about 6 months ([paging](https://developers.facebook.com/docs/graph-api/results)). Observed on all three platforms: insights responses carry `paging.previous` and `paging.next` URLs whose `since`/`until` shift by the length of the requested window (a 30-day IG request pages by 30 days; default requests page by 2 days). `next` points into the future and is returned even when there is no more data. There is no end marker, so a client pages by its own `--since`/`--until` and ignores `next`. The paging URLs embed `access_token` in the query string (observed), so they must never be logged or printed raw. List edges with expanded insights use cursor paging (`cursors.before/after`, `next`).

## 6. Corrections to the earlier research docs

- IG account `views` is `total_value` only; its breakdown is `follow_type`, not `follower_type`.
- IG account `since`/`until` max is 30 days; retention is 2 years, not 90 days.
- FB max range is 93 days; the 100-likes gate doesn't hold on the dev-mode Page.
- FB June 2026 reach removals: happened (v26 shipped 2026-07-29), confirmed live for the names tested.
- `page_follows_city`, `page_follows_country` exist though the reference omits them.
- Threads `clicks` works per post; the 2024-04-13 floor is replaced by a rolling 2 years; `follower_demographics` refusal is code 801 / subcode 4279032.

## 7. Not verified

Story insights on IG (no live story); any FB video, reel or story insights (none on the Page); IG demographics with data (1 follower); whether `VIEW_MONETIZATION_INSIGHTS` is ever enforced; the album-post code 2 error; Threads max `since`/`until` span; `breakdown` value lists for `earning_source` and `monetization_tool`. The live checks used 74 calls, above the 60 planned.
