# Instagram (`shout ig`)

Instagram professional accounts, each linked to a Facebook Page. POST is one of your posts by id, link (`/p/…`, `/reel/…`) or shortcode; anyone else's posts, and all comments, by id. `@USER` reads another professional account instead of yours.

```
shout ig profile get [@USER]
shout ig profile insights [--metric M]... [--breakdown B]... [--since T] [--until T] [--daily]
shout ig profile audience [--by age|gender|country|city]... [--engaged] [--timeframe this_week|this_month]

shout ig post list [@USER] [--collab] [--since T] [--until T] [--insights] [--metric M]...
shout ig post get POST                    shout ig post insights POST [--metric M]... [--breakdown B]...
shout ig post create MEDIA... [--caption C] [--alt-text A] [--cover IMAGE] [--thumb-offset MS] [--no-feed]
    [--ai-generated] [--collaborator @U]... [--tag @U[:x,y]]... [--location PAGE_ID] [--audio AUDIO_ID]
    [--trial manual|auto] [--poll "A|B[|C|D]"] [--comment-prompt] [--sponsor @BRAND]...
shout ig post update POST --comments on|off
shout ig post delete POST                 shout ig post quota
shout ig post like|unlike POST            shout ig post tagged          shout ig post live

shout ig story list                       shout ig story create MEDIA
shout ig story insights STORY             shout ig story delete STORY

shout ig comment list POST [--order newest|top]        shout ig comment replies COMMENT
shout ig comment create POST TEXT         shout ig comment reply COMMENT TEXT
shout ig comment hide|unhide COMMENT      shout ig comment delete COMMENT
shout ig comment dm COMMENT --text T

shout ig dm list [--waiting] [--since T]  shout ig dm get CONVERSATION [--all] [--save DIR]
shout ig dm send TARGET [MEDIA...] --text T [--reply-to MESSAGE] [--human-agent]
shout ig dm react MESSAGE [--reaction love]                shout ig dm unreact MESSAGE
shout ig dm seen|block|unblock|spam TARGET

shout ig hashtag search TAG               shout ig hashtag posts TAG --top|--recent    shout ig hashtag searched
shout ig mention get LINK --from @AUTHOR
shout ig mention reply LINK TEXT --from @AUTHOR [--comment COMMENT]
shout ig collab list                      shout ig collab accept|decline INVITE
shout ig audio search QUERY --music|--original
```

## Caveats

- `post create`: one image is a photo, one video a reel, two or more items a carousel. Video processing can take up to 15 minutes before shout publishes.
- `post quota` shows publishes left in the rolling 24 h (Meta's limit, read live). Check it before a batch.
- `post update` only switches comments on or off: a caption can't be edited after publishing.
- `@USER` (business discovery) reads professional accounts only.
- `hashtag search` and `hashtag posts` each take one of 30 unique hashtags per rolling 7 days; `hashtag searched` shows the slots used.
- Mentions have no feed: `mention get` and `mention reply` start from a link the user has, and need a professional author whose caption mentions you. Story mentions arrive as DMs (`dm get`, kind `story_mention`).
- `comment reply` works on top-level comments only, and not on hidden ones.
- `comment dm`: one private reply per comment, within 7 days of it.
- DMs: past 24 h after their last message, sending needs `--human-agent` (up to 7 days). `dm list` shows `reply_window_left` in seconds. Reading marks nothing seen; `dm seen` does.
- Insights: totals cover at most 30 days (`range_too_long`); `--daily` takes longer ranges. Below 100 followers Meta withholds some metrics, listed in `missing`. Story insights last 24 h, longer when the story is in a highlight. `profile audience --timeframe` is `this_week` or `this_month` only.

## Recipes

```bash
# Top 10 posts by reach over the last 30 days
shout ig post list --since 30d --metric reach --limit 500 \
  | jq '.items | sort_by(-(.insights.reach // 0)) | .[:10]'

# Comments on your 5 latest posts that you haven't answered
me=$(shout ig profile get | jq -r .username)
shout ig post list --limit 5 | jq -r '.items[] | select(.comments_count > 0) | .id' | while read -r post; do
  shout ig comment list "$post" --limit 100 | jq -c --arg me "$me" '.items[] | select(.username != $me)' \
  | while read -r comment; do
      shout ig comment replies "$(jq -r .id <<<"$comment")" \
        | jq -e --arg me "$me" 'any(.items[]; .username == $me)' >/dev/null || echo "$comment"
    done
done

# Conversations waiting on you, with the hours left to answer freely
shout ig dm list --waiting \
  | jq '.items[] | {username, text: .last_message.text, hours_left: ((.reply_window_left // 0) / 3600 | floor)}'

# Publishes left before a batch
shout ig post quota | jq .left
```

Not in Meta's API: caption editing, a feed of mentions, personal accounts' posts, starting a live broadcast, bulk download. More, and what needs App Review: https://github.com/eukosh/shout/blob/main/docs/known-limitations.md#instagram
