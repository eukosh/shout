# Known limitations

What shout can't do, and why. Most of it is missing from Meta's APIs; the rest sits behind App Review, which a bring-your-own-app user in development mode doesn't have.

## All platforms

- **Bursts can get an account suspended.** A new Threads account was locked pending appeal after about 15 near-identical test posts and replies through the API in a few hours, then restored. Space publishes out and vary the text.
- **Local files on Instagram and Threads need `cloudflared`.** Both APIs publish only from a URL Meta fetches, so shout exposes the file through a temporary Cloudflare Quick Tunnel until Meta has it. Keep the machine online until the command returns. The file passes through Cloudflare on its way to Meta. Meta downloads it at your upload speed, so on a slow connection a large video can time out on Meta's side; a 300 MB video went through in about 90 seconds on a 26 Mbit/s uplink. Cloudflare calls Quick Tunnels "for testing and development", with no uptime guarantee, and if Meta's fetchers ever start honouring Cloudflare's injected robots.txt, this route stops working. Passing a URL you host always works. Facebook and DMs upload the file directly and don't need it.
- **HEIC photos** are refused before upload; Meta asks for JPEG. Convert first (macOS: `sips -s format jpeg IN.heic --out OUT.jpg`; elsewhere: `magick IN.heic OUT.jpg`), or host a JPEG.

## Instagram

Not in the API:

- **Editing a caption** after publishing. Only comments can be switched on or off.
- **A feed of your mentions.** Meta sends mentions only to webhooks. `mention get` and `mention reply` work from a link you have, and only when a professional account mentioned you in a caption (or in a comment under such a post).
- **Posts by personal accounts**, through discovery or mentions.
- **Starting a live broadcast.** `post live` only lists broadcasts in progress.
- **Bulk download or archive** of your media. Meta's Developer Policies forbid it.
- **Your linked Threads account** (`connected_threads_user`) is refused; Threads has its own login.

Unreachable without App Review, or built for ads:

- **Product tagging and shopping.**
- **Branded content** beyond the Paid partnership label (`--sponsor`): creator lists, boost status, partnership ads, Creator Marketplace.
- **Place search.** `--location` takes a Page id only.
- **Upcoming events and welcome message flows.** Built for ads.
- **Embedding** (oEmbed), a reviewed feature of its own.

Limits:

- **Hashtag search** allows 30 unique hashtags per rolling 7 days.

## Facebook Pages

Not in the API:

- **Deleting a photo story.** Meta has no delete for it; it expires 24 hours after posting. Video stories can be deleted.
- **Story insights.** Meta removed the old story metrics; the one reach metric added in v25 has no reference page, so shout doesn't read it yet.
- **Followers by age or gender.** Meta removed them in 2024; `shout fb page audience` gives country and city.
- **A publish quota.** There's no endpoint; Meta allows 30 reels per rolling 24 hours.
- **Reactions other than like**, posted as the Page.
- **Share links.** `facebook.com/share/…` and `pfbid…` links carry no id shout can use. Take the id from `shout fb post list`.
- **Events, ratings, Page roles, visitor posts, albums, live video, commerce orders.**
- **Creating lead forms.** That's ads work; shout only reads leads.
- **The Page header button**, organic audience targeting and backdating.

Unreachable without App Review:

- **Mentioning a Page in a comment** (`@[page-id]`) needs Meta's reviewed Page Mentioning feature.

Untested:

- **Leads** (`lead forms`, `lead list`, `lead get`) need ads permissions, a lead form and a person allowed to advertise on the Page. Not yet checked against a real form.

## Instagram and Facebook messages

Unreachable without App Review:

- **Strangers' Instagram DMs.** In development mode, `ig dm list` shows only conversations with people who have a role on your app (including Instagram Testers). Everyone else is left out without an error, older conversations included. Reaching them needs App Review for Advanced Access, which also takes Business Verification. shout doesn't guide that path. Facebook isn't affected: `fb dm` reaches everyone who messages the Page.
- **Private replies on Instagram** (`comment dm`) reach people without a role today, and are how shout reaches strangers. Meta's docs say they need Advanced Access, so this may stop working. The person's answer lands in the Instagram app, where shout can't read it.
- **Answering after 24 hours.** Meta refuses ordinary messages once the reply window closes. `--human-agent` extends it to 7 days; Meta accepts it toward people with a role on your app, and toward everyone else only after review.
- **If you submit for App Review yourself**, Meta wants a privacy policy you host, not shout's, and a Terms of Service URL if the app goes Live.

Not in the API:

- **Unread on Instagram.** Instagram reports no unread state; `dm list --waiting` shows conversations whose last message is theirs. Reading through shout never marks anything read.
- **Read receipts, delivery, button taps and real-time messages.** Meta sends these only to webhooks, which shout doesn't run.
- **Conversation starters** (ice breakers) and the Messenger greeting. A tap reaches only webhooks and leaves no message shout can read, so shout doesn't manage them.
- **Group chats.**

## Threads

Not in the API:

- **Scheduling.** No scheduled publish time. Run `shout th post create` from an outside scheduler (`at`, cron, launchd, or your agent's scheduled tasks).
- **Editing** a post or reply after publishing. Delete and republish instead.
- **Likes**, and **follower or following lists**.
- **Following.** `shout th profile follow @user` only opens Threads' follow page; you click Follow yourself.
- **DMs.**
- **Text styling in the main text.** Bold, italic, highlight, underline and strikethrough work only in a post's long text; the main text takes spoilers only.
- **Poll duration.** Polls can't be timed or closed.

Unreachable without App Review:

- **Location tagging.** In development mode, location search returns only places around Menlo Park, whatever you search for.
- **Quoting, reposting and replying** on other people's posts reach only the app's Threads Testers' posts. Your own posts and everyone's replies under them are not affected.
- **Search** covers only your own posts.
- **Profile discovery** (`profile get @user`, `post list @user`) reaches only @threads, @meta, @instagram and @facebook.
- **Mentions** (`mention list`) shows only mentions made by the app's Threads Testers.
- **Other people's posts** can't be read by id. Replies to your own posts are not affected: everyone's replies show.

Other:

- **Embedding** (oEmbed).
- **Sharing to Instagram Stories.** The API has it, but the Threads use case doesn't offer its permission, so shout can't request it.
- **Hiding replies** works only on top-level replies to your posts, not nested ones or your own.
- **Geo-gating** (`--countries`) works only for accounts Meta marks eligible, and only on posts, not replies.
