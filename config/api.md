# YouTube Playlist Manager API

Every route this server answers, apart from the pages at /login/*, /join/*, /i/{scope} and /docs/*. Generated from the code by scripts/api_docs.sh: an app's own routes get their docs the same way, and a test fails until they do.

This file is generated: do not edit it. Change the docs next to the handlers and run `scripts/api_docs.sh`.

## Contents

- [Calling the API](#calling-the-api)
- [Errors](#errors)
- [YouTube](#youtube)
- [Library](#library)
- [Account](#account)
- [Sign-in](#sign-in)
- [API keys](#api-keys)
- [Files](#files)
- [Admin](#admin)
- [Invite links](#invite-links)
- [Owner](#owner)
- [Webhooks](#webhooks)
- [Monitoring](#monitoring)
- [Censoring](#censoring)
- [Find on YouTube](#find-on-youtube)
- [Instances](#instances)
- [Managed playlists](#managed-playlists)
- [MediaTracker](#mediatracker)
- [Notifications](#notifications)
- [Own playlists](#own-playlists)
- [Playlist editing](#playlist-editing)
- [Real titles](#real-titles)
- [Today](#today)
- [Watch progress](#watch-progress)
- [Your channel](#your-channel)
- [Your data](#your-data)
- [Schemas](#schemas)

## Calling the API

| Way in | How |
|---|---|
| Browser session | A browser session. Its POSTs carry csrf_token in the body. The cookie's name is server.cookie_name, with the __Host- prefix while server.secure_cookies is on. |
| API key | An API key, as Authorization: Bearer <id>.<secret>. |

## Errors

An error reply is a JSON object whose `error` says what went wrong.

| Status | Meaning | Body |
|---|---|---|
| 400 | The request was refused as it stands. | [`Error`](#error) |
| 401 | Not signed in. | [`Error`](#error) |
| 403 | Not allowed, or a bad csrf_token. | [`Error`](#error) |
| 404 | No such thing, or this feature is switched off. | [`Error`](#error) |
| 409 | The record has moved on: an undo too late, or a stale edit. | [`Error`](#error) |
| 410 | Gone for good: an instance that was deleted. | [`Error`](#error) |
| 413 | Over a size or storage limit. | [`Error`](#error) |
| 429 | Too many requests. | [`Error`](#error) |
| 503 | In maintenance mode, or the instance is being restored. Retry-After says when to try again. | [`Maintenance`](#maintenance) |

## YouTube

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/owner/youtube`](#get-apiowneryoutube) | YouTube setup | browser session only, the owner |
| POST | [`/api/owner/youtube/allowances/default`](#post-apiowneryoutubeallowancesdefault) | Set the default allowance | browser session only, the owner |
| POST | [`/api/owner/youtube/allowances/{iid}/{user_id}`](#post-apiowneryoutubeallowancesiiduser_id) | Set one person's allowance | browser session only, the owner |
| POST | [`/api/owner/youtube/client`](#post-apiowneryoutubeclient) | Set the Google client | browser session only, the owner |
| GET | [`/api/youtube`](#get-apiyoutube) | YouTube connection | browser session or API key, anyone signed in |
| GET | [`/api/youtube/allowance`](#get-apiyoutubeallowance) | Today's YouTube allowance | browser session or API key, anyone signed in |
| POST | [`/api/youtube/connect`](#post-apiyoutubeconnect) | Start connecting YouTube | browser session only, anyone signed in |
| POST | [`/api/youtube/connect/finish`](#post-apiyoutubeconnectfinish) | Finish connecting YouTube | browser session only, anyone signed in |
| POST | [`/api/youtube/disconnect`](#post-apiyoutubedisconnect) | Disconnect YouTube | browser session only, anyone signed in |
| POST | [`/api/youtube/sync`](#post-apiyoutubesync) | Sync now | browser session or API key, anyone signed in |

### GET /api/owner/youtube

YouTube setup

The Google client every instance uses, today's units, the default daily limit, and everyone who connected YouTube.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `client_id` | string | yes |  | The Google client in use, or empty. |
| `google_limit` | integer | yes |  |  |
| `google_used` | integer | yes |  |  |
| `mode` | string | yes | one of `unlimited`, `split`, `fixed` |  |
| `people` | array of object | yes |  |  |
| `people[].channel` | string | yes |  |  |
| `people[].display_name` | string | yes |  |  |
| `people[].iid` | string | yes |  |  |
| `people[].instance` | string | yes |  | The name of the instance they are in. |
| `people[].limit` | integer or null | yes |  |  |
| `people[].own` | boolean | yes |  | Has a limit of their own rather than the default. |
| `people[].used` | integer | yes |  |  |
| `people[].user_id` | integer | yes |  |  |
| `redirect_uri` | string | yes |  | The address to allow in Google Cloud. |
| `resets_at` | string (date-time) | yes |  |  |
| `units` | integer | yes |  |  |

### POST /api/owner/youtube/allowances/default

Set the default allowance

The daily limit for everyone, in every instance, without one of their own.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `mode` | string | yes | one of `unlimited`, `split`, `fixed` | unlimited: no limit of ours. split: Google's daily units shared evenly. fixed: units each. |
| `units` | integer | no | 0 to 10000 |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/youtube/allowances/{iid}/{user_id}

Set one person's allowance

Give one person a daily limit of their own, no limit, or the default again.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  |  |
| `user_id` | path | integer | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `mode` | string | yes | one of `default`, `unlimited`, `fixed` | default: the same as everyone. unlimited: no limit of ours. fixed: units. |
| `units` | integer | no | 0 to 10000 |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/youtube/client

Set the Google client

The Google Cloud OAuth client everyone, in every instance, connects YouTube with. The secret is stored encrypted and never shown again.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `client_id` | string | yes |  |  |
| `client_secret` | string | yes | 10 to 200 characters |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/youtube

YouTube connection

Which YouTube channel is connected, when it was last synced, and how much is in the library.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`youtube_status`](mcp.md#youtube_status) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel` | [`ConnectedChannel`](#connectedchannel) or null | yes |  |  |
| `google_ready` | boolean | yes |  | The owner has set the Google client, so people can connect. |
| `playlists` | integer | yes |  |  |
| `subscriptions` | integer | yes |  |  |
| `videos` | integer | yes |  |  |
| `waiting` | integer | yes |  | Videos whose length and details are still to be fetched. |

### GET /api/youtube/allowance

Today's YouTube allowance

How many YouTube units you and the whole app have used today, and when the count starts again.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`youtube_allowance`](mcp.md#youtube_allowance) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `google_limit` | integer | yes |  |  |
| `google_used` | integer | yes |  |  |
| `limit` | integer or null | yes |  | Your daily limit, or null for no limit of ours. Google's still applies. |
| `resets_at` | string (date-time) | yes |  |  |
| `searches_limit` | integer | yes |  |  |
| `searches_used` | integer | yes |  |  |
| `used` | integer | yes |  |  |

### POST /api/youtube/connect

Start connecting YouTube

Answers Google's sign-in page. Google sends the browser back to the Connections screen, which finishes it.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `comments` | boolean | no |  | Ask Google for comments on your channel as well. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `url` | string | yes |  | Google's page, to send the browser to. |

### POST /api/youtube/connect/finish

Finish connecting YouTube

Takes the code and state Google sent back. Only the account that started the sign-in can finish it, once, within 15 minutes.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes | 1 to 2000 characters |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `state` | string | yes | 1 to 200 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/youtube/disconnect

Disconnect YouTube

Ends the app's access at Google and deletes your subscriptions and playlists from the app. Nothing on YouTube changes.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/youtube/sync

Sync now

Read your subscriptions, playlists and new uploads from YouTube now. It happens every hour by itself.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`youtube_sync`](mcp.md#youtube_sync) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## Library

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/history`](#get-apihistory) | List the watch history | browser session or API key, anyone signed in |
| GET | [`/api/history/insights`](#get-apihistoryinsights) | Sum up the watch history | browser session or API key, anyone signed in |
| GET | [`/api/history/videos`](#get-apihistoryvideos) | List watched videos with their counts | browser session or API key, anyone signed in |
| GET | [`/api/history/videos/{video_id}`](#get-apihistoryvideosvideo_id) | Show a watched video's history | browser session or API key, anyone signed in |
| GET | [`/api/library/videos`](#get-apilibraryvideos) | List videos | browser session or API key, anyone signed in |
| GET | [`/api/playlists`](#get-apiplaylists) | List playlists | browser session or API key, anyone signed in |
| GET | [`/api/playlists/{playlist_id}`](#get-apiplaylistsplaylist_id) | Show a playlist | browser session or API key, anyone signed in |
| GET | [`/api/subscriptions`](#get-apisubscriptions) | List subscriptions | browser session or API key, anyone signed in |
| GET | [`/api/videos/{video_id}/playlists`](#get-apivideosvideo_idplaylists) | Show which playlists a video is in | browser session or API key, anyone signed in |

### GET /api/history

List the watch history

What you watched on YouTube, newest first, a page at a time, from your Google Takeout file and from the browser extension, which reads your YouTube history page and sees what you play. A video is there once for each day you watched it, with the time of each playing that is known. Its watched field says how far you got, over all days.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_history`](mcp.md#list_history) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no | at most 200 characters | Keep videos whose title or channel contains this, in any case. |
| `kind` | query | string | no | one of ``, `video`, `short` | Only this kind. Empty is everything. |
| `since` | query | string | no |  | Watched on or after this day, as 2026-12-31. |
| `until` | query | string | no |  | Watched on or before this day, as 2026-12-31. |
| `limit` | query | integer | no | 1 to 1000; default `50` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `entries` | array of [`HistoryEntry`](#historyentry) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### GET /api/history/insights

Sum up the watch history

What your watch history adds up to: playings, videos, rewatches, channels and time spent, the busiest day and streaks, playings per month and by hour of the week, and the most watched videos and channels.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`history_insights`](mcp.md#history_insights) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `kind` | query | string | no | one of ``, `video`, `short` | Only this kind. Empty is everything. |
| `since` | query | string | no |  | From this day, as 2026-12-31. |
| `until` | query | string | no |  | To this day, as 2026-12-31. |
| `tz_offset` | query | integer | no | -900 to 900 | Minutes your clock is ahead of UTC, for the hours of the day: 60 in Paris in winter, -300 in New York. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `active_days` | integer | yes |  | Days with anything watched. |
| `busiest_day` | string | yes |  |  |
| `busiest_day_plays` | integer | yes |  |  |
| `channels` | integer | yes |  |  |
| `current_streak` | integer | yes |  | Days in a row up to today or yesterday. |
| `first_day` | string | yes |  |  |
| `hours` | array of array of integer | yes |  | Playings by weekday (Monday first) and hour of the day, in your time. |
| `last_day` | string | yes |  |  |
| `longest_streak` | [`Streak`](#streak) | yes |  | The most days in a row with something watched. |
| `measured_seconds` | integer | yes |  | How much of watch_seconds was measured. |
| `months` | array of [`MonthCount`](#monthcount) | yes |  |  |
| `plays` | integer | yes |  | Playings in all. A day with no known times counts each video once. |
| `rewatched` | integer | yes |  | Videos played more than once. |
| `short_plays` | integer | yes |  | How many of the playings were Shorts. |
| `timed_plays` | integer | yes |  | Playings whose time is known: what hours counts. |
| `top_channels` | array of [`ChannelCount`](#channelcount) | yes |  |  |
| `top_videos` | array of [`HistoryVideo`](#historyvideo) | yes |  |  |
| `videos` | integer | yes |  | Different videos. |
| `watch_seconds` | integer | yes |  | Estimated time spent: measured by the browser extension where it was, else each playing to its estimate, or whole. |

### GET /api/history/videos

List watched videos with their counts

Each video in your watch history once, with how many times and on how many days you watched it, when first and last, and the time spent on it. Sorted by plays, most first, unless sort says otherwise. since and until count only the playings in those days.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_history_videos`](mcp.md#list_history_videos) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no | at most 200 characters | Keep videos whose title or channel contains this, in any case. |
| `kind` | query | string | no | one of ``, `video`, `short` | Only this kind. Empty is everything. |
| `since` | query | string | no |  | Count playings on or after this day, as 2026-12-31. |
| `until` | query | string | no |  | Count playings on or before this day, as 2026-12-31. |
| `sort` | query | string | no | one of `plays`, `last`, `first`, `days`, `watch_time`, `title`; default `plays` | plays (the default), last or first watched, days watched on, watch_time, or title. |
| `dir` | query | string | no | one of ``, `asc`, `desc` | Default desc, and asc for title. |
| `limit` | query | integer | no | 1 to 1000; default `50` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `videos` | array of [`HistoryVideo`](#historyvideo) | yes |  |  |

### GET /api/history/videos/{video_id}

Show a watched video's history

Every time you watched one video: each playing, how many there were and on how many days, how far you got, the time spent, and the playings per month.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_history_video`](mcp.md#get_history_video) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Reply 200**: Success

[`HistoryVideoDetail`](#historyvideodetail).

### GET /api/library/videos

List videos

Videos from every channel you subscribe to, newest first, a page at a time. Search covers titles and descriptions.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_videos`](mcp.md#list_videos) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no | at most 200 characters | Words in the title or description. |
| `channel_id` | query | string | no |  | Only this channel. |
| `kind` | query | string | no | one of ``, `video`, `short`, `live`, `upcoming` | Only this kind. Empty is everything but Shorts. |
| `min_seconds` | query | integer | no | at least 0 | At least this long. 0 is any length. |
| `max_seconds` | query | integer | no | at least 0 | At most this long. 0 is any length. |
| `since` | query | string | no |  | Published on or after this date, as 2026-12-31. |
| `until` | query | string | no |  | Published on or before this date, as 2026-12-31. |
| `sort` | query | string | no | one of `published_at`, `duration`, `title`, `views`; default `published_at` |  |
| `dir` | query | string | no | one of `asc`, `desc`; default `desc` | Default desc. |
| `limit` | query | integer | no | 1 to 1000; default `50` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `videos` | array of [`Video`](#video) | yes |  |  |

### GET /api/playlists

List playlists

Your YouTube playlists, a page at a time, as of the last sync. YouTube keeps Watch Later and History out of its API, so they are not here; your history, from Google Takeout and the browser extension, is in GET /api/history (list_history over MCP).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_playlists`](mcp.md#list_playlists) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `playlists` | array of [`Playlist`](#playlist) | yes |  |  |
| `total` | integer | yes |  |  |

### GET /api/playlists/{playlist_id}

Show a playlist

A playlist and its videos in order, a page at a time.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_playlist`](mcp.md#get_playlist) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `entries` | array of string | yes |  | The id of each video's entry in the playlist, in the order of videos: what the editing routes take. |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `playlist` | [`Playlist`](#playlist) | yes |  |  |
| `seconds` | integer | yes |  | How long the whole playlist is, counting videos whose length is known. |
| `total` | integer | yes |  |  |
| `videos` | array of [`Video`](#video) | yes |  |  |
| `watched_estimated` | boolean | yes |  | Whether watched_seconds has any estimate in it. |
| `watched_seconds` | integer | yes |  | How much of that you have watched at least once. A video with only an estimate counts by its estimate. |

### GET /api/subscriptions

List subscriptions

Every channel you subscribe to, a page at a time, with its newest upload and how many of its videos are in the library.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_subscriptions`](mcp.md#list_subscriptions) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep channels whose name contains this, in any case. |
| `sort` | query | string | no | one of `title`, `since`, `known`, `newest`, `plays`, `last_played`; default `title` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `subscriptions` | array of [`Subscription`](#subscription) | yes |  |  |
| `total` | integer | yes |  |  |

### GET /api/videos/{video_id}/playlists

Show which playlists a video is in

Every playlist of yours, on YouTube and in the app, with where the video is in it and the order the playlist is in. The video can be any on YouTube, a Short too.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_video_playlists`](mcp.md#list_video_playlists) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlists` | array of [`PlaceForVideo`](#placeforvideo) | yes |  | The app's own first, each kind by name. |
| `youtube` | boolean | yes |  | Whether YouTube is connected, which changing a playlist there needs. |

## Account

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/account/login-link`](#post-apiaccountlogin-link) | A login link for yourself | browser session or API key, anyone signed in |
| POST | [`/api/account/login-link/cancel`](#post-apiaccountlogin-linkcancel) | Stop your own login link working | browser session or API key, anyone signed in |
| POST | [`/api/account/password`](#post-apiaccountpassword) | Set or clear your password | browser session only, anyone signed in |
| POST | [`/api/account/pin`](#post-apiaccountpin) | Set or clear your PIN | browser session only, anyone signed in |
| POST | [`/api/account/rename`](#post-apiaccountrename) | Rename your account | browser session or API key, anyone signed in |
| GET | [`/api/account/sessions`](#get-apiaccountsessions) | Your signed-in devices | browser session or API key, anyone signed in |
| POST | [`/api/account/sessions/revoke-others`](#post-apiaccountsessionsrevoke-others) | Sign out every other device | browser session or API key, anyone signed in |
| POST | [`/api/account/sessions/{session_id}/label`](#post-apiaccountsessionssession_idlabel) | Name one of your devices | browser session or API key, anyone signed in |
| POST | [`/api/account/sessions/{session_id}/revoke`](#post-apiaccountsessionssession_idrevoke) | Sign out one of your devices | browser session or API key, anyone signed in |
| POST | [`/api/account/shortcuts`](#post-apiaccountshortcuts) | Change your keyboard shortcuts | browser session or API key, anyone signed in |
| POST | [`/api/account/theme`](#post-apiaccounttheme) | Pick your theme | browser session or API key, anyone signed in |
| POST | [`/api/account/themes`](#post-apiaccountthemes) | Replace your own themes | browser session or API key, anyone signed in |
| POST | [`/api/account/two-factor/confirm`](#post-apiaccounttwo-factorconfirm) | Turn two-factor on | browser session only, anyone signed in |
| POST | [`/api/account/two-factor/disable`](#post-apiaccounttwo-factordisable) | Turn two-factor off | browser session only, anyone signed in |
| POST | [`/api/account/two-factor/start`](#post-apiaccounttwo-factorstart) | Begin two-factor setup | browser session only, anyone signed in |
| GET | [`/api/account/view-links`](#get-apiaccountview-links) | Your view links | browser session only, anyone signed in |
| POST | [`/api/account/view-links`](#post-apiaccountview-links) | Make a view link to your account | browser session only, anyone signed in |
| POST | [`/api/account/view-links/{link_id}/revoke`](#post-apiaccountview-linkslink_idrevoke) | Stop one of your view links | browser session only, anyone signed in |
| POST | [`/api/bulk/account/sessions/revoke`](#post-apibulkaccountsessionsrevoke) | Sign out one of your devices, for many at once | browser session or API key, anyone signed in |
| GET | [`/api/changes`](#get-apichanges) | Hear when what a page shows has changed | browser session only, anyone signed in |
| GET | [`/api/language`](#get-apilanguage) | The UI's text | anyone |
| POST | [`/api/logout`](#post-apilogout) | Sign out | browser session or API key, anyone signed in |
| POST | [`/api/logs/events`](#post-apilogsevents) | Record what happened on the page | browser session or API key, anyone signed in |
| GET | [`/api/me`](#get-apime) | Who am I | browser session or API key, anyone signed in |
| GET | [`/api/team`](#get-apiteam) | List team | browser session or API key, anyone signed in |

### POST /api/account/login-link

A login link for yourself

A link that signs your own account in on a browser or another device. An API key may ask only if your account let it, from a browser session (POST /api/keys/{key_id}/sign-in); its link works once, for at most 15 minutes.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`create_my_login_link`](mcp.md#create_my_login_link) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### POST /api/account/login-link/cancel

Stop your own login link working

Void your account's live login link without making a new one. Devices it already signed in stay signed in. Answers with removed: 0 or 1.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`cancel_my_login_link`](mcp.md#cancel_my_login_link) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  | Links removed: 0 or 1. |

### POST /api/account/password

Set or clear your password

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `password_digest` | string | yes |  |  |
| `username` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `has_password` | boolean | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/account/pin

Set or clear your PIN

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `pin` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `has_pin` | boolean | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/account/rename

Rename your account

Change your own display name (1-80 characters). expect, when given, is the name you think it has now; if someone changed it meanwhile the rename is refused with the current name, so nothing is overwritten unseen.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`rename_account`](mcp.md#rename_account) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `display_name` | string | yes | 1 to 80 characters |  |
| `expect` | string or null | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### GET /api/account/sessions

Your signed-in devices

Where your account is signed in, a page at a time: id, when it started and was last seen, the browser, and the name you gave it. Through an API key no device is current. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_my_sessions`](mcp.md#list_my_sessions) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `sessions` | array of [`Session`](#session) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/account/sessions/revoke-others

Sign out every other device

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`revoke_my_other_sessions`](mcp.md#revoke_my_other_sessions) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  |  |

### POST /api/account/sessions/{session_id}/label

Name one of your devices

Give one of your devices a name (at most 80 characters; empty clears it). expect, when given, is the name you think it has now.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`label_my_session`](mcp.md#label_my_session) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `session_id` | path | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `label` | string | yes | at most 80 characters | At most 80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `label` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/account/sessions/{session_id}/revoke

Sign out one of your devices

End one of your signed-in sessions; that browser has to sign in again.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`revoke_my_session`](mcp.md#revoke_my_session) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `session_id` | path | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/account/shortcuts

Change your keyboard shortcuts

Replace your changed keyboard shortcuts: action name to binding, such as "search": "Mod+K" (Mod is Cmd on a Mac, Ctrl elsewhere). Send the whole set; an empty binding switches a key off, and {} puts every key back to its default.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_shortcuts`](mcp.md#set_shortcuts) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `shortcuts` | map of string | yes |  | Action name to binding, such as "search": "Mod+K". Mod is Cmd on a Mac and Ctrl elsewhere. Only changed shortcuts are listed; an empty binding switches that key off. Replaces the whole set; {} puts every key back to its default. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `shortcuts` | map of string | yes |  |  |

### POST /api/account/theme

Pick your theme

Switch to another theme from your list (or the defaults), by its id.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_theme`](mcp.md#set_theme) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `theme_id` | string | yes |  | A theme's id. Empty for the first in the list. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `theme_id` | string | yes |  |  |

### POST /api/account/themes

Replace your own themes

Replace your whole list of color themes (1 to 40) and pick the one you use. themes: null goes back to following the app's defaults. A theme is the Theme schema in the API reference (config/api.json): id, name, mode light|dark, accent, second, and optional colors as #rrggbb.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_themes`](mcp.md#set_themes) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | no |  | Which built-in themes this list has seen: the highest since in Theme.builtIn (static/js/theme.js) when it was saved. Built-in themes added after that join the list the browser shows. Left out: 0, the first ones. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `theme_id` | string | no |  | The theme you use. |
| `themes` | array of [`Theme`](#theme) or null | no |  | Your whole list, 1 to 40 themes. null goes back to following the app's defaults. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `theme_id` | string | yes |  |  |
| `themes` | array of [`Theme`](#theme) or null | yes |  | What you now see; null while the built-in themes apply. |
| `themes_builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `themes_custom` | boolean | yes |  |  |

### POST /api/account/two-factor/confirm

Turn two-factor on

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `recovery_codes` | array of string | yes |  |  |

### POST /api/account/two-factor/disable

Turn two-factor off

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/account/two-factor/start

Begin two-factor setup

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `secret` | string | yes |  |  |

### GET /api/account/view-links

Your view links

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 401, 403, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `links` | array of [`ViewLink`](#viewlink) | yes |  | Newest first, revoked and expired ones included for 30 days. |

### POST /api/account/view-links

Make a view link to your account

A link that shows your account to whoever opens it, read-only, with no sign-in. It lasts 7 days and any number of visits unless you say otherwise. The path is shown only now.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | no |  | Open the view as soon as the link is visited, without the visitor pressing Open view. Needs max_uses 0 (unlimited). Default false. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default 10080 (7 days). |
| `label` | string | no | at most 80 characters | What the link is for, shown in the list of links. At most 80 characters. |
| `max_uses` | integer or null | no | 0 to 1000 | Visits the link allows: 1-1000, or 0 (the default) for unlimited. |
| `show_banner` | boolean | no |  | Show the visitor a banner saying whose account this is, read-only, with a Stop viewing button. Default false: the view is read-only either way, with nothing saying so. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link` | [`ViewLink`](#viewlink) | yes |  |  |
| `view_path` | string | yes |  | Path of the view link. Anyone holding it sees the account read-only: treat it like a password. Shown only now. |

### POST /api/account/view-links/{link_id}/revoke

Stop one of your view links

The link stops working, and every view it has open ends.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes | 1 to 64 characters | The link's id, from the list of the account's view links. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ended` | integer | yes |  | Views it had open, now ended. |
| `link` | [`ViewLink`](#viewlink) | yes |  |  |

### POST /api/bulk/account/sessions/revoke

Sign out one of your devices, for many at once

Runs POST /api/account/sessions/{session_id}/revoke once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`revoke_my_session_bulk`](mcp.md#revoke_my_session_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### GET /api/changes

Hear when what a page shows has changed

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `topics` | query | string | no |  | The topics this page watches, comma-separated: lower-case words like jobs or files, at most 32. |

**Reply 200**: Success

Text, as `text/event-stream`.

### GET /api/language

The UI's text

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

An empty object.

### POST /api/logout

Sign out

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Ends a browser session; a key has none to end. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/logs/events

Record what happened on the page

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The browser's own activity reports (track.js), not an action. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `events` | array of object | yes |  |  |
| `tab` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accepted` | integer | yes |  |  |

### GET /api/me

Who am I

The account this API key belongs to, the role it acts with (role -- never higher than the key's own scope), and the account's own role.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`whoami`](mcp.md#whoami) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

[`Me`](#me).

### GET /api/team

List team

People with an active account, a page at a time: id and display name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_team`](mcp.md#list_team) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `members` | array of [`Member`](#member) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

## Sign-in

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/login`](#post-apilogin) | Redeem a login link | anyone |
| GET | [`/api/login/options`](#get-apiloginoptions) | What sign-in offers | anyone |
| POST | [`/api/login/password`](#post-apiloginpassword) | Sign in with a password | anyone |
| POST | [`/api/login/two-factor`](#post-apilogintwo-factor) | Finish a sign-in with a code | anyone |
| POST | [`/api/view`](#post-apiview) | Open a view link | anyone |

### POST /api/login

Redeem a login link

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |

**Reply 200**: Success

[`SignIn`](#signin).

### GET /api/login/options

What sign-in offers

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `passwords` | boolean | yes |  |  |
| `salt` | string | no |  |  |
| `two_factor` | boolean | yes |  |  |

### POST /api/login/password

Sign in with a password

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `password_digest` | string | yes |  |  |
| `username` | string | yes |  |  |

**Reply 200**: Success

[`SignIn`](#signin).

### POST /api/login/two-factor

Finish a sign-in with a code

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `challenge` | string | yes |  |  |
| `code` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/view

Open a view link

Opens the account a view link shows, read-only, in this browser. Any session the browser held ends first. A view never asks for a two-factor code: it can change nothing. With auto, a link made without auto_open answers 409 and spends nothing.

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto` | boolean | no |  |  |
| `credential` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## API keys

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/admin/keys`](#get-apiadminkeys) | Every key in the app | browser session only, admins |
| POST | [`/api/admin/keys`](#post-apiadminkeys) | Create a key that acts as someone else | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/delete`](#post-apiadminkeyskey_iddelete) | Delete anyone's key | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/expiry`](#post-apiadminkeyskey_idexpiry) | Change when anyone's key expires | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/rename`](#post-apiadminkeyskey_idrename) | Rename anyone's key | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/restore`](#post-apiadminkeyskey_idrestore) | Undo deleting anyone's key | browser session only, admins |
| POST | [`/api/admin/keys/{key_id}/revoke`](#post-apiadminkeyskey_idrevoke) | Revoke anyone's key | browser session or API key, admins |
| GET | [`/api/admin/users/{user_id}/keys`](#get-apiadminusersuser_idkeys) | An account's keys | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/keys`](#post-apiadminusersuser_idkeys) | Make a key for an account | browser session or API key, admins |
| GET | [`/api/keys`](#get-apikeys) | Your API keys | browser session only, anyone signed in |
| POST | [`/api/keys`](#post-apikeys) | Create an API key | browser session only, anyone signed in |
| POST | [`/api/keys/self/mint`](#post-apikeysselfmint) | Make a short-lived key for an agent | API key only, anyone signed in |
| POST | [`/api/keys/self/revoke`](#post-apikeysselfrevoke) | Revoke the calling key | API key only, anyone signed in |
| POST | [`/api/keys/self/rotate`](#post-apikeysselfrotate) | Rotate the calling key | API key only, anyone signed in |
| POST | [`/api/keys/{key_id}/delete`](#post-apikeyskey_iddelete) | Delete one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/expiry`](#post-apikeyskey_idexpiry) | Change when one of your keys expires | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/mint-keys`](#post-apikeyskey_idmint-keys) | Let one of your keys make keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/rename`](#post-apikeyskey_idrename) | Rename one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/restore`](#post-apikeyskey_idrestore) | Undo deleting one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/revoke`](#post-apikeyskey_idrevoke) | Revoke one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/rotate`](#post-apikeyskey_idrotate) | Rotate one of your keys | browser session only, anyone signed in |
| POST | [`/api/keys/{key_id}/sign-in`](#post-apikeyskey_idsign-in) | Let one of your keys make sign-in links | browser session only, anyone signed in |

### GET /api/admin/keys

Every key in the app

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep keys whose name or owner contains this, in any case. |
| `live` | query | string | no | one of `true` | Leave out revoked and expired keys. |
| `sort` | query | string | no | one of `display_name`, `name`, `role`, `last_used_at`, `expires_at`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `keys` | array of [`APIKey`](#apikey) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/admin/keys

Create a key that acts as someone else

Any admin may do this for an ordinary user, and only the owner for another admin. Nobody may do it for the owner. The key records who made it and shows that to the person it acts as.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer or null | no | 0 to 3650 | Absent or null: the configured default. 0: never expires. |
| `name` | string | yes | 1 to 80 characters |  |
| `role` | string | no | one of `admin`, `user`, `viewer`; default `user` |  |
| `user_id` | integer | yes | at least 1 |  |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### POST /api/admin/keys/{key_id}/delete

Delete anyone's key

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/keys/{key_id}/expiry

Change when anyone's key expires

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer | yes | 0 to 3650 | Counted from now. 0 means it never expires. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/admin/keys/{key_id}/rename

Rename anyone's key

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/admin/keys/{key_id}/restore

Undo deleting anyone's key

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/admin/keys/{key_id}/revoke

Revoke anyone's key

Stops the key at once, and every key it made, down the chain. Needs a browser session or a key with may_mint_keys (any other key gets 403 key_minting_off), which may not revoke the owner's keys.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: Manages API keys, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/admin/users/{user_id}/keys

An account's keys

One account's keys, revoked and expired ones included, newest first. Each row says which key minted it (minted_by_key, empty when a person made it). Needs a browser session or a key with may_mint_keys; any other key gets 403 key_minting_off. Follows the owner ladder: nobody lists the owner's keys this way, and only the owner lists another admin's.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: Manages API keys, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `keys` | array of [`APIKey`](#apikey) | yes |  |  |

### POST /api/admin/users/{user_id}/keys

Make a key for an account

Needs a browser session or a key the owner allowed to make keys (may_mint_keys); any other key gets 403 key_minting_off. The role is capped at the account's own; expires_in_days is required (1-365). Never for the owner. The new key records the key that made it, can never make keys or sign-in links itself, and is revoked when that key is revoked or deleted. Answers with the key and its credential, shown only now.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: Makes an API key, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer | yes | 1 to 365 | Required: 1-365. A minted key always expires. |
| `name` | string | yes | 1 to 80 characters |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` | Capped at the account's own role. |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### GET /api/keys

Your API keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep keys whose name contains this, in any case. |
| `live` | query | string | no | one of `true` | Leave out revoked and expired keys. |
| `sort` | query | string | no | one of `name`, `role`, `last_used_at`, `expires_at`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `keys` | array of [`APIKey`](#apikey) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/keys

Create an API key

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer or null | no | 0 to 3650 | Absent or null: the configured default. 0: never expires. |
| `name` | string | yes | 1 to 80 characters |  |
| `role` | string | no | one of `admin`, `user`, `viewer`; default `user` |  |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### POST /api/keys/self/mint

Make a short-lived key for an agent

Makes an agent key: acts as the same account as the calling key, an hour by default (expires_in_minutes, 1-1440, never past the calling key's expiry), with the calling key's role or a lower one. Use it to call this HTTP API directly, with Authorization: Bearer <credential>, for bulk work, large data or a route that has no MCP tool. It is revoked with the calling key, cannot make agent keys itself, and a key holds at most 5 live ones. Answers the key and its credential (shown only now), the server's base_url, the API reference's address and the address that revokes it.

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | [`mint_api_key`](mcp.md#mint_api_key) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 1 to 1440 | 1-1440 (24 hours). Default 60. Never later than the calling key's own expiry. |
| `name` | string | no | at most 80 characters | A label for the key list. Default: Agent key. |
| `role` | string | no | one of `admin`, `user`, `viewer` | Default: the calling key's role. May be lower, never higher. |

**Reply 201**: Success

[`AgentKey`](#agentkey).

### POST /api/keys/self/revoke

Revoke the calling key

Revokes the calling key at once, with the keys, login links and invite links it made. A viewer key may call it.

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | None, HTTP only: Revokes the calling key: over MCP it would end the connection's own key. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/keys/self/rotate

Rotate the calling key

Gives the calling key a new secret and answers its new credential, shown only now. The old secret stops working at once. The key's id, name, role, grants, lineage and expiry stay as they are, so the keys and links it made keep working; rotating never extends the expiry. A viewer key may call it.

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | None, HTTP only: Makes an API key's credential, which no MCP tool does. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`RotatedKey`](#rotatedkey).

### POST /api/keys/{key_id}/delete

Delete one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/keys/{key_id}/expiry

Change when one of your keys expires

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_days` | integer | yes | 0 to 3650 | Counted from now. 0 means it never expires. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/keys/{key_id}/mint-keys

Let one of your keys make keys

The owner or an instance admin, on one of your own admin-role keys. When on, the key may make keys for other accounts (never the owner's) through POST /api/admin/users/{user_id}/keys, list them, and revoke them. Each key it makes records it, and revoking or deleting this key revokes them all.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `may_mint_keys` | boolean | yes |  | true lets this key make, list and revoke other accounts' keys, each recording this key and revoked with it. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/keys/{key_id}/rename

Rename one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/keys/{key_id}/restore

Undo deleting one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`APIKey`](#apikey).

### POST /api/keys/{key_id}/revoke

Revoke one of your keys

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/keys/{key_id}/rotate

Rotate one of your keys

The owner only: gives one of the owner's own keys a new secret and answers its new credential, shown only now. The old secret stops working at once; nothing else about the key changes.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`RotatedKey`](#rotatedkey).

### POST /api/keys/{key_id}/sign-in

Let one of your keys make sign-in links

Off by default. When on, the key may ask POST /api/account/login-link for a link that signs your account in on a browser, which then can do everything you can, including what keys may not. The link works once, for at most 15 minutes.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `key_id` | path | string | yes |  | The key's id, from GET /api/keys (GET /api/admin/keys for anyone's). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `may_sign_in` | boolean | yes |  | true lets the key make a login link for your account: one that works once, for at most 15 minutes. |

**Reply 200**: Success

[`APIKey`](#apikey).

## Files

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/account/storage`](#get-apiaccountstorage) | Your storage | browser session or API key, anyone signed in |
| GET | [`/api/admin/files`](#get-apiadminfiles) | List everyone's files | browser session or API key, admins |
| POST | [`/api/admin/files/{file_id}/delete`](#post-apiadminfilesfile_iddelete) | Delete anyone's file | browser session only, admins |
| GET | [`/api/admin/files/{file_id}/download`](#get-apiadminfilesfile_iddownload) | Download anyone's file | browser session only, admins |
| POST | [`/api/admin/files/{file_id}/rename`](#post-apiadminfilesfile_idrename) | Rename any file | browser session only, admins |
| POST | [`/api/admin/files/{file_id}/restore`](#post-apiadminfilesfile_idrestore) | Put back a deleted file | browser session only, admins |
| GET | [`/api/admin/storage`](#get-apiadminstorage) | Storage for everyone | browser session or API key, admins |
| POST | [`/api/bulk/files/delete`](#post-apibulkfilesdelete) | Delete a file, for many at once | browser session or API key, anyone signed in |
| POST | [`/api/bulk/files/restore`](#post-apibulkfilesrestore) | Restore a deleted file, for many at once | browser session or API key, anyone signed in |
| GET | [`/api/files`](#get-apifiles) | List your files | browser session or API key, anyone signed in |
| POST | [`/api/files`](#post-apifiles) | Start an upload | browser session or API key, anyone signed in |
| GET | [`/api/files/{file_id}`](#get-apifilesfile_id) | One of your files | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/chunks/{index}`](#post-apifilesfile_idchunksindex) | Send the next piece of an upload | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/delete`](#post-apifilesfile_iddelete) | Delete a file | browser session or API key, anyone signed in |
| GET | [`/api/files/{file_id}/download`](#get-apifilesfile_iddownload) | Download one of your files | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/finish`](#post-apifilesfile_idfinish) | Finish an upload | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/rename`](#post-apifilesfile_idrename) | Rename a file | browser session or API key, anyone signed in |
| POST | [`/api/files/{file_id}/restore`](#post-apifilesfile_idrestore) | Restore a deleted file | browser session or API key, anyone signed in |

### GET /api/account/storage

Your storage

How many bytes your files use, and your quota (files.quota_bytes_per_user, always above 0).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`my_storage`](mcp.md#my_storage) |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `quota_bytes` | integer | yes |  |  |
| `used_bytes` | integer | yes |  |  |

### GET /api/admin/files

List everyone's files

Every account's files, a page at a time, with whose each one is (user_id, user_name). next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_files`](mcp.md#admin_list_files) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep files whose name or owner contains this, in any case. |
| `sort` | query | string | no | one of `name`, `user_name`, `size`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `files` | array of object | yes |  |  |
| `files[].chunks` | integer | yes |  |  |
| `files[].created_at` | string (date-time) | yes |  |  |
| `files[].id` | string | yes |  |  |
| `files[].name` | string | yes |  |  |
| `files[].received` | integer | yes |  |  |
| `files[].size` | integer | yes |  |  |
| `files[].state` | string | yes | one of `uploading`, `ready` |  |
| `files[].type` | string | yes |  |  |
| `files[].user_id` | integer | yes |  |  |
| `files[].user_name` | string | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/admin/files/{file_id}/delete

Delete anyone's file

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/admin/files/{file_id}/download

Download anyone's file

Written to the activity log when the file is someone else's.

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Reply 200**: The file, always as an attachment

Raw bytes, as `application/octet-stream`.

### POST /api/admin/files/{file_id}/rename

Rename any file

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes |  | Cleaned like an upload's name. 1-255 bytes. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  | As stored. |
| `ok` | boolean | yes |  |  |

### POST /api/admin/files/{file_id}/restore

Put back a deleted file

|  |  |
|---|---|
| Who may call | browser session only, admins |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/admin/files (admin_list_files over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`File`](#file).

### GET /api/admin/storage

Storage for everyone

How many bytes everyone's files use together, and this instance's storage limit (0 for none).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_storage`](mcp.md#admin_storage) |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `quota_bytes` | integer | yes |  | The instance's storage limit, or 0 for none. |
| `used_bytes` | integer | yes |  |  |

### POST /api/bulk/files/delete

Delete a file, for many at once

Runs POST /api/files/{file_id}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_delete_bulk`](mcp.md#files_delete_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/files/restore

Restore a deleted file, for many at once

Runs POST /api/files/{file_id}/restore once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_restore_bulk`](mcp.md#files_restore_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].file_id` | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### GET /api/files

List your files

Your uploaded files, a page at a time: id, name, type, size, state (always ready: a file still uploading is not listed) and when. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_list`](mcp.md#files_list) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep files whose name contains this, in any case. |
| `sort` | query | string | no | one of `name`, `size`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `files` | array of [`File`](#file) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/files

Start an upload

Then send each piece in order and finish. A file over files.max_file_bytes, or one that would pass files.quota_bytes_per_user, is a 409.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_start_upload`](mcp.md#files_start_upload) |
| Errors | 400, 401, 403, 404, 409, 413, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes |  |  |
| `size` | integer | yes | at least 0 |  |
| `type` | string | no |  | Shown in the list. Downloads are always application/octet-stream. |

**Reply 201**: Created

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `chunk_bytes` | integer | yes |  | Every piece but the last is exactly this long. |
| `chunks` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `received` | integer | yes |  |  |
| `size` | integer | yes |  |  |
| `state` | string | yes | one of `uploading`, `ready` |  |
| `type` | string | yes |  |  |

### GET /api/files/{file_id}

One of your files

One file: its details, and for an unfinished upload how many pieces have arrived (received), which is where to resume.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_get`](mcp.md#files_get) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `chunk_bytes` | integer | yes |  | Every piece but the last is exactly this long. |
| `chunks` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `received` | integer | yes |  |  |
| `size` | integer | yes |  |  |
| `state` | string | yes | one of `uploading`, `ready` |  |
| `type` | string | yes |  |  |

### POST /api/files/{file_id}/chunks/{index}

Send the next piece of an upload

The body is the raw bytes. Pieces go in order, from 0. A browser session sends its csrf token in the X-CSRF-Token header. A 409 carries received, the piece to send next. Counts against server.rate_limit_upload_max.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: File bytes: MCP messages are JSON, and clients cap their size. files_start_upload says where to send each piece, with the same key. |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |
| `index` | path | integer | yes | at least 0 |  |
| `X-CSRF-Token` | header | string | no |  | From GET /api/me. Browser sessions only. |

**Request body**

Raw bytes, as `application/octet-stream`.

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `received` | integer | yes |  |  |

### POST /api/files/{file_id}/delete

Delete a file

Move one of your files to the bin. It can be restored for ten minutes; after that it is gone.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_delete`](mcp.md#files_delete) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/files/{file_id}/download

Download one of your files

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_download_url`](mcp.md#files_download_url) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Reply 200**: The file, always as an attachment

Raw bytes, as `application/octet-stream`.

### POST /api/files/{file_id}/finish

Finish an upload

Seal an upload once every piece has arrived; the file is then ready to download. Asked again, it answers the same. If pieces are missing it says how many arrived (received).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_finish_upload`](mcp.md#files_finish_upload) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`File`](#file).

### POST /api/files/{file_id}/rename

Rename a file

Give one of your files a new name. expect, when given, is the name you think it has now; a rename made meanwhile is refused with the current name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_rename`](mcp.md#files_rename) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes |  | Cleaned like an upload's name. 1-255 bytes. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  | As stored. |
| `ok` | boolean | yes |  |  |

### POST /api/files/{file_id}/restore

Restore a deleted file

Bring back a file you deleted, while it is still in the bin and your storage quota has room.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`files_restore`](mcp.md#files_restore) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `file_id` | path | string | yes |  | The file's id, from GET /api/files (files_list over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`File`](#file).

## Admin

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/admin/mirrors`](#get-apiadminmirrors) | Mirrors between accounts | browser session or API key, admins |
| POST | [`/api/admin/mirrors`](#post-apiadminmirrors) | Mirror one account's data into another | browser session or API key, admins |
| POST | [`/api/admin/mirrors/{mirror_id}/delete`](#post-apiadminmirrorsmirror_iddelete) | End a mirror | browser session or API key, admins |
| POST | [`/api/admin/mirrors/{mirror_id}/sync`](#post-apiadminmirrorsmirror_idsync) | Bring a mirror up to date now | browser session or API key, admins |
| GET | [`/api/admin/theme-defaults`](#get-apiadmintheme-defaults) | Default themes | browser session or API key, admins |
| POST | [`/api/admin/theme-defaults`](#post-apiadmintheme-defaults) | Replace the default themes | browser session or API key, admins |
| GET | [`/api/admin/users`](#get-apiadminusers) | List users | browser session or API key, admins |
| POST | [`/api/admin/users`](#post-apiadminusers) | Create an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/cancel-login-link`](#post-apiadminusersuser_idcancel-login-link) | Stop an account's login link working | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/copy-from`](#post-apiadminusersuser_idcopy-from) | Copy another account's data into this one | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/delete`](#post-apiadminusersuser_iddelete) | Delete an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/disabled`](#post-apiadminusersuser_iddisabled) | Disable or enable a user | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/expiry`](#post-apiadminusersuser_idexpiry) | Set when an account expires | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/export`](#post-apiadminusersuser_idexport) | Export an account's data to move it | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/import`](#post-apiadminusersuser_idimport) | Import an account's data from another instance | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/reissue-login`](#post-apiadminusersuser_idreissue-login) | A new login link for an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/rename`](#post-apiadminusersuser_idrename) | Rename someone | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/reset-two-factor`](#post-apiadminusersuser_idreset-two-factor) | Turn off an account's two-factor | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/revoke-access`](#post-apiadminusersuser_idrevoke-access) | Revoke a user's access | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/role`](#post-apiadminusersuser_idrole) | Change an account's role | browser session or API key, admins |
| GET | [`/api/admin/users/{user_id}/sessions`](#get-apiadminusersuser_idsessions) | An account's signed-in devices | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/sessions/{session_id}/revoke`](#post-apiadminusersuser_idsessionssession_idrevoke) | Sign out one of an account's devices | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/theme`](#post-apiadminusersuser_idtheme) | Give an account a theme | browser session or API key, admins |
| GET | [`/api/admin/users/{user_id}/view-links`](#get-apiadminusersuser_idview-links) | An account's view links | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/view-links`](#post-apiadminusersuser_idview-links) | Make a view link to an account | browser session or API key, admins |
| POST | [`/api/admin/users/{user_id}/view-links/{link_id}/revoke`](#post-apiadminusersuser_idview-linkslink_idrevoke) | Stop an account's view link | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/cancel-login-link`](#post-apibulkadminuserscancel-login-link) | Stop an account's login link working, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/delete`](#post-apibulkadminusersdelete) | Delete an account, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/disabled`](#post-apibulkadminusersdisabled) | Disable or enable a user, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/reset-two-factor`](#post-apibulkadminusersreset-two-factor) | Turn off an account's two-factor, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/revoke-access`](#post-apibulkadminusersrevoke-access) | Revoke a user's access, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/role`](#post-apibulkadminusersrole) | Change an account's role, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/users/sessions/revoke`](#post-apibulkadminuserssessionsrevoke) | Sign out one of an account's devices, for many at once | browser session or API key, admins |

### GET /api/admin/mirrors

Mirrors between accounts

Every mirror, or with user_id only those that account is on, with each one's last sync, its report and any error.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_mirrors`](mcp.md#admin_list_mirrors) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | query | integer | no | at least 0 | Only the mirrors this account is on, either side. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirrors` | array of [`Mirror`](#mirror) | yes |  |  |

### POST /api/admin/mirrors

Mirror one account's data into another

Copies what from_user_id makes in the app to to_user_id, and keeps the copies current: new records, changes and deletes follow within about a minute. two_way mirrors to_user_id's back as well; when a record changed on both sides, the later change wins. Records that arrived through a mirror are never mirrored onward. The parts are copy-from's (themes and shortcuts are not mirrored); the refusals are copy-from's, plus 409 when the two accounts already have a mirror. The first sync runs now, and the reply carries its report.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_mirror`](mcp.md#admin_create_mirror) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `from_user_id` | integer | yes | at least 1 | The account whose data is mirrored. |
| `on_name_clash` | string | no | one of `suffix`, `merge`, `skip` | A record whose name the other account already has: suffix (the default) copies it with " (from <name>)" added; skip leaves it out. merge is suffix here. |
| `to_user_id` | integer | yes | at least 1 | The account that receives the copies. |
| `two_way` | boolean | no |  | Mirror to_user_id's data back to from_user_id too. When a record changed on both sides, the later change wins. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirror` | [`Mirror`](#mirror) or null | yes |  |  |

### POST /api/admin/mirrors/{mirror_id}/delete

End a mirror

The mirror stops. Its copies stay, as ordinary records of the account they are in, unless remove_copies is true.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_mirror`](mcp.md#admin_delete_mirror) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `mirror_id` | path | integer | yes | at least 1 | The mirror's id, from GET /api/admin/mirrors (admin_list_mirrors over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `remove_copies` | boolean | no |  | Delete the copies the mirror made too. Without it they stay, as ordinary records of the account they are in. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  | Copies deleted (remove_copies). |

### POST /api/admin/mirrors/{mirror_id}/sync

Bring a mirror up to date now

Runs the mirror's sync now and answers with it; the sync also runs on its own every 30 seconds or so.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_sync_mirror`](mcp.md#admin_sync_mirror) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `mirror_id` | path | integer | yes | at least 1 | The mirror's id, from GET /api/admin/mirrors (admin_list_mirrors over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mirror` | [`Mirror`](#mirror) or null | yes |  |  |

### GET /api/admin/theme-defaults

Default themes

The theme list everyone without their own list sees. themes is null while the built-in ones apply.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_get_theme_defaults`](mcp.md#admin_get_theme_defaults) |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `themes` | array of [`Theme`](#theme) or null | yes |  | null while the built-in themes apply. |

### POST /api/admin/theme-defaults

Replace the default themes

Replace the theme list everyone without their own list sees, 1 to 40 themes in the Theme schema of the API reference. null puts the built-in themes back.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_theme_defaults`](mcp.md#admin_set_theme_defaults) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | no |  | Which built-in themes this list has seen: the highest since in Theme.builtIn (static/js/theme.js) when it was saved. Built-in themes added after that join the list the browser shows. Left out: 0, the first ones. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `themes` | array of [`Theme`](#theme) or null | no |  | 1 to 40 themes. null goes back to the built-in ones. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `ok` | boolean | yes |  |  |
| `themes` | array of [`Theme`](#theme) or null | yes |  |  |

### GET /api/admin/users

List users

Accounts, a page at a time, including disabled ones, with each one's role and which is the owner. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_users`](mcp.md#admin_list_users) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep accounts whose name or username contains this, in any case. |
| `sort` | query | string | no | one of `display_name`, `role`, `disabled`, `created_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `users` | array of [`User`](#user) | yes |  |  |

### POST /api/admin/users

Create an account

Make a new account and its first login link, to hand to the person. role is admin, user or viewer (reads only). account_expires_at, when given, is when the account stops working. Answers with user_id and the link.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_user`](mcp.md#admin_create_user) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account_expires_at` | string (date-time) or null | no |  | When the account stops working (RFC 3339). Left out: never. expires_in_minutes is the login link's expiry, not this. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `display_name` | string | yes | 1 to 80 characters |  |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `kind` | string | no | one of `person`, `service`; default `person` | person, the default. service is refused (403 service_account): a service account is made by Connect on the owner's API keys screen. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |
| `user_id` | integer | yes |  |  |

### POST /api/admin/users/{user_id}/cancel-login-link

Stop an account's login link working

Void an account's live login link without making a new one: a link that went somewhere it should not have.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_cancel_login_link`](mcp.md#admin_cancel_login_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | integer | yes |  | Links removed: 0 or 1. |

### POST /api/admin/users/{user_id}/copy-from

Copy another account's data into this one

Copies what from_user_id made in the app (its themes and shortcuts, its files, and the app's own records) to user_id, as new records, in one step: all of it or none. Sessions, API keys, login and invite links, webhooks, the password, the PIN and two-factor are never copied. Themes and shortcuts are copied only to an account with none of its own. 409 when either account is the owner, an owner seat or a service account; the owner rule applies to both accounts. dry_run says what would be copied and writes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_copy_user_data`](mcp.md#admin_copy_user_data) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `dry_run` | boolean | no |  | Say what would be copied, and write nothing. |
| `from_user_id` | integer | yes | at least 1 | The account whose data is copied. user_id, in the path, receives the copy. |
| `on_name_clash` | string | no | one of `suffix`, `merge`, `skip` | A record whose name the target already has: suffix (the default) copies it with " (from <source's name>)" added; merge puts its items into the target's record of that name where the part supports it, and is suffix elsewhere; skip leaves it out. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dry_run` | boolean | yes |  |  |
| `not_copied` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | The kinds of record this app never copies, and why: records shared between people. |
| `parts` | array of [`UserDataPart`](#userdatapart) | yes |  | What each part copied, in the order the app registered them. |

### POST /api/admin/users/{user_id}/delete

Delete an account

Remove an account for good, with its sessions, login link and API keys.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_user`](mcp.md#admin_delete_user) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `removed` | [`Revoked`](#revoked) | yes |  |  |

### POST /api/admin/users/{user_id}/disabled

Disable or enable a user

Switch an account off (disabled: true) or back on (false). Disabling signs it out everywhere and voids its live login link; its API keys stop working while it is off. Reversible. The owner and your own account cannot be disabled.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_disabled`](mcp.md#admin_set_user_disabled) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `disabled` | boolean | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/expiry

Set when an account expires

expires_at is when the account stops working (RFC 3339), or null for never. Once it passes the account counts as disabled: sign-in, its sessions and its keys stop, and housekeeping disables it and revokes its access. A later expiry does not re-enable an account housekeeping already disabled. It must be in the future. The owner's account never expires, nobody sets their own, and only the owner sets an admin's.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_expiry`](mcp.md#admin_set_user_expiry) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_at` | string (date-time) or null | yes |  | When the account stops working (RFC 3339), or null for never. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/export

Export an account's data to move it

Everything the account made in the app (its themes and shortcuts, its files, and the app's own records), as one bundle for POST /api/admin/users/{user_id}/import on another instance of this app. Read from one snapshot and streamed as it is made. Sessions, API keys, login, invite and view links, webhooks, mirrors, the password, the PIN and two-factor never leave. Nothing changes here: moving is export, import, then deleting this account. The bundle holds the account's data in the clear, so whoever relays it keeps it no longer than the import takes. 409 for the owner, an owner seat or a service account; the owner rule applies.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: a transfer bundle is a binary stream |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: The bundle: a gzip'd tar of manifest.json, files/<file id> and parts/<part>.jsonl

Raw bytes, as `application/x-transfer+gzip`.

### POST /api/admin/users/{user_id}/import

Import an account's data from another instance

The body is a bundle from POST /api/admin/users/{user_id}/export on another instance of this app, sent as it came; it is exempt from server.body_limit_bytes and capped at transfer.max_bytes, as sent and as unpacked (413 too_large). Every record arrives as a new one of user_id's, with a new id, in one step: all of it or none. Themes and shortcuts arrive only in an account with none of its own. 400 bad_bundle for a bundle that is not well formed; 409 format_unsupported, app_mismatch or unknown_part for one this app cannot read; 413 instance_quota when the files would pass the instance's storage. 409 for the owner, an owner seat or a service account; the owner rule applies. dry_run=true reads it all and writes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: a transfer bundle is a binary stream |
| Errors | 400, 401, 403, 404, 409, 413, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `on_name_clash` | query | string | no |  | A record whose name the account already has: suffix (the default) imports it with " (from <exported account's name>)" added; merge puts its items into the account's record of that name where the part supports it, and is suffix elsewhere; skip leaves it out. |
| `dry_run` | query | string | no |  | true reads the whole bundle and says what would be imported, and writes nothing; false (the default) imports it. |
| `X-CSRF-Token` | header | string | no |  | From GET /api/me. Browser sessions only. |

**Request body**

Raw bytes, as `application/x-transfer+gzip`.

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dry_run` | boolean | yes |  |  |
| `not_transferred` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | The kinds of record that did not move, and why: shared between people, or not transferable yet. |
| `parts` | array of [`TransferPart`](#transferpart) | yes |  | What each part imported, in the order the app registered them. |

### POST /api/admin/users/{user_id}/reissue-login

A new login link for an account

For someone who lost their device or their link: a fresh login link for their account.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_reissue_login`](mcp.md#admin_reissue_login) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default auth.login_token_ttl_seconds for a link that works once, auth.multi_use_login_token_ttl_seconds otherwise. |
| `max_uses` | integer or null | no | 0 to 1000 | Sign-ins the link allows: 1-1000, or 0 for unlimited. Default 1. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/rename

Rename someone

Change another account's display name (1-80 characters). Only the owner, or an instance admin, renames an admin. expect, when given, is the name you think it has now; if it changed meanwhile the rename is refused with the current name.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_rename_user`](mcp.md#admin_rename_user) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `display_name` | string | yes | 1 to 80 characters | 1-80 characters. |
| `expect` | string or null | no |  | The name you think they have. Answers 409 if it is another. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/reset-two-factor

Turn off an account's two-factor

For someone who lost both their phone and their recovery codes: switches their two-factor sign-in off so a login link lets them in again. Only the owner resets an admin's; the owner's is reset from a shell.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_reset_two_factor`](mcp.md#admin_reset_two_factor) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/revoke-access

Revoke a user's access

For an account that may be compromised: ends every session and voids its live login link and every API key it holds, at once.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_access`](mcp.md#admin_revoke_access) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `revoked` | [`Revoked`](#revoked) | yes |  |  |

### POST /api/admin/users/{user_id}/role

Change an account's role

Make an account an admin, an ordinary user, or a viewer, who may read but change nothing. Only the owner takes an admin's rights away; the owner is always an admin, and nobody changes their own role. Becoming an admin ends the account's sessions and live login link. Inside an instance, only the owner makes or unmakes an instance_admin, and an instance_admin may take an admin's rights away.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_role`](mcp.md#admin_set_user_role) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `role` | string | yes |  |  |

### GET /api/admin/users/{user_id}/sessions

An account's signed-in devices

Where an account is signed in: every session, with when it started and was last seen. Addresses are shown to the owner and service accounts only. Nobody sees the owner's, and only the owner sees another admin's.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_user_sessions`](mcp.md#admin_list_user_sessions) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `sessions` | array of [`Session`](#session) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/admin/users/{user_id}/sessions/{session_id}/revoke

Sign out one of an account's devices

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_user_session`](mcp.md#admin_revoke_user_session) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `session_id` | path | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/users/{user_id}/theme

Give an account a theme

Put one theme (the Theme schema) on another account and make it the one it uses. It starts from the list the account sees now (its own, else the defaults, else the built-in ones), replaces the theme with the same id or adds it at the end (at most 40), and saves that as the account's own list. Only the owner does this to an admin, and nobody to the owner.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_theme`](mcp.md#admin_set_user_theme) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `theme` | [`Theme`](#theme) | yes |  | The theme to put on the account and make its pick, in the Theme schema. One with the same id replaces it. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `theme_id` | string | yes |  | The theme the account now uses. |

### GET /api/admin/users/{user_id}/view-links

An account's view links

The account's view links, newest first, with what each allows and whether it still opens the account. Revoked and expired ones stay listed for 30 days.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_view_links`](mcp.md#admin_list_view_links) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `links` | array of [`ViewLink`](#viewlink) | yes |  | Newest first, revoked and expired ones included for 30 days. |

### POST /api/admin/users/{user_id}/view-links

Make a view link to an account

A link that shows the account to whoever opens it, read-only, with no sign-in: what the person sees, minus their sign-in settings. It lasts 7 days and any number of visits unless you say otherwise. The owner rule applies; an owner seat and a service account have none. The path is shown only now.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_view_link`](mcp.md#admin_create_view_link) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | no |  | Open the view as soon as the link is visited, without the visitor pressing Open view. Needs max_uses 0 (unlimited). Default false. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expires_in_minutes` | integer or null | no | 0 to 525600 | 0 never expires. Default 10080 (7 days). |
| `label` | string | no | at most 80 characters | What the link is for, shown in the list of links. At most 80 characters. |
| `max_uses` | integer or null | no | 0 to 1000 | Visits the link allows: 1-1000, or 0 (the default) for unlimited. |
| `show_banner` | boolean | no |  | Show the visitor a banner saying whose account this is, read-only, with a Stop viewing button. Default false: the view is read-only either way, with nothing saying so. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `link` | [`ViewLink`](#viewlink) | yes |  |  |
| `view_path` | string | yes |  | Path of the view link. Anyone holding it sees the account read-only: treat it like a password. Shown only now. |

### POST /api/admin/users/{user_id}/view-links/{link_id}/revoke

Stop an account's view link

The link stops working, and every view it has open ends. The owner rule applies.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_view_link`](mcp.md#admin_revoke_view_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `link_id` | path | string | yes | 1 to 64 characters | The link's id, from the list of the account's view links. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ended` | integer | yes |  | Views it had open, now ended. |
| `link` | [`ViewLink`](#viewlink) | yes |  |  |

### POST /api/bulk/admin/users/cancel-login-link

Stop an account's login link working, for many at once

Runs POST /api/admin/users/{user_id}/cancel-login-link once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_cancel_login_link_bulk`](mcp.md#admin_cancel_login_link_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/delete

Delete an account, for many at once

Runs POST /api/admin/users/{user_id}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_user_bulk`](mcp.md#admin_delete_user_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.moved` | boolean | no |  | true once the account moved to another instance and the import there answered: each kind of record then removes here what the move took along (AUTH-89). |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/disabled

Disable or enable a user, for many at once

Runs POST /api/admin/users/{user_id}/disabled once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_disabled_bulk`](mcp.md#admin_set_user_disabled_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].disabled` | boolean | no |  |  |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.disabled` | boolean | no |  |  |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/reset-two-factor

Turn off an account's two-factor, for many at once

Runs POST /api/admin/users/{user_id}/reset-two-factor once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_reset_two_factor_bulk`](mcp.md#admin_reset_two_factor_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/revoke-access

Revoke a user's access, for many at once

Runs POST /api/admin/users/{user_id}/revoke-access once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_access_bulk`](mcp.md#admin_revoke_access_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/role

Change an account's role, for many at once

Runs POST /api/admin/users/{user_id}/role once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_user_role_bulk`](mcp.md#admin_set_user_role_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].role` | string | no | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |
| `shared.role` | string | no | one of `instance_admin`, `admin`, `user`, `viewer` |  |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/users/sessions/revoke

Sign out one of an account's devices, for many at once

Runs POST /api/admin/users/{user_id}/sessions/{session_id}/revoke once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_user_session_bulk`](mcp.md#admin_revoke_user_session_bulk) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].session_id` | string | yes |  | The device's id, from GET /api/account/sessions or GET /api/admin/users/{user_id}/sessions (list_my_sessions or admin_list_user_sessions over MCP). |
| `items[].user_id` | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

## Invite links

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/admin/invite-links`](#get-apiadmininvite-links) | List invite links | browser session or API key, admins |
| POST | [`/api/admin/invite-links`](#post-apiadmininvite-links) | Create an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/delete`](#post-apiadmininvite-linkslink_iddelete) | Delete an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/limits`](#post-apiadmininvite-linkslink_idlimits) | Change an invite link's places and expiry | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/rename`](#post-apiadmininvite-linkslink_idrename) | Rename an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/restore`](#post-apiadmininvite-linkslink_idrestore) | Undo deleting an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/revoke`](#post-apiadmininvite-linkslink_idrevoke) | Switch off an invite link | browser session or API key, admins |
| POST | [`/api/admin/invite-links/{link_id}/switch-on`](#post-apiadmininvite-linkslink_idswitch-on) | Switch an invite link back on | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/delete`](#post-apibulkadmininvite-linksdelete) | Delete an invite link, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/restore`](#post-apibulkadmininvite-linksrestore) | Undo deleting an invite link, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/revoke`](#post-apibulkadmininvite-linksrevoke) | Switch off an invite link, for many at once | browser session or API key, admins |
| POST | [`/api/bulk/admin/invite-links/switch-on`](#post-apibulkadmininvite-linksswitch-on) | Switch an invite link back on, for many at once | browser session or API key, admins |
| POST | [`/api/join/claim`](#post-apijoinclaim) | Sign in as an existing account | anyone |
| POST | [`/api/join/create`](#post-apijoincreate) | Join as a new account | anyone |
| POST | [`/api/join/info`](#post-apijoininfo) | What an invite link is | anyone |
| POST | [`/api/join/match`](#post-apijoinmatch) | Accounts matching a name | anyone |

### GET /api/admin/invite-links

List invite links

Group invite links, a page at a time: label, places used and left, expiry, and whether each still works. The links themselves are never shown again after creation. next is the offset of the following page, or null on the last one.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_list_invite_links`](mcp.md#admin_list_invite_links) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep links whose label or maker contains this, in any case. |
| `sort` | query | string | no | one of `label`, `used`, `expires_at` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `invite_links` | array of [`InviteLink`](#invitelink) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/admin/invite-links

Create an invite link

One link for a group: each person who opens it joins as a new account with role (user, the default, or viewer), up to max_uses people, for days days.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_create_invite_link`](mcp.md#admin_create_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer | yes | 1 to 365 |  |
| `label` | string | yes | 1 to 80 characters |  |
| `max_uses` | integer | yes | 1 to 1000 |  |
| `role` | string | no | one of `user`, `viewer`; default `user` | The role each person who joins gets: user, or viewer (reads only). |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_by` | integer | yes |  |  |
| `created_by_name` | string | no |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `join_path` | string | yes |  | The link to hand out, shown in this response only. A credential: treat it like a password. |
| `label` | string | yes |  |  |
| `live` | boolean | yes |  |  |
| `max_uses` | integer | yes |  |  |
| `remaining` | integer | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `role` | string | yes | one of `user`, `viewer` | The role each person who joins gets. |
| `used` | integer | yes |  |  |

### POST /api/admin/invite-links/{link_id}/delete

Delete an invite link

Take an invite link off the list and stop it working. The accounts it made stay.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_invite_link`](mcp.md#admin_delete_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/invite-links/{link_id}/limits

Change an invite link's places and expiry

Set how many people the link may take in (never fewer than have joined) and, when days is given, a new expiry counted from now. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_set_invite_link_limits`](mcp.md#admin_set_invite_link_limits) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer or null | no | 1 to 365 | Counted from now. Leave out to keep the expiry. |
| `max_uses` | integer | yes | 1 to 1000 | Not fewer than have joined. |

**Reply 200**: Success

[`InviteLink`](#invitelink).

### POST /api/admin/invite-links/{link_id}/rename

Rename an invite link

Change the label people see on an invite link's join page (1-80 characters). expect, when given, is the label you think it has now.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_rename_invite_link`](mcp.md#admin_rename_invite_link) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The label you think it has. Answers 409 if it has another. |
| `label` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `label` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/admin/invite-links/{link_id}/restore

Undo deleting an invite link

Bring back an invite link deleted in the last few minutes, working as before. The link then counts as this key's: revoking the key switches it off.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_restore_invite_link`](mcp.md#admin_restore_invite_link) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`InviteLink`](#invitelink).

### POST /api/admin/invite-links/{link_id}/revoke

Switch off an invite link

Stop an invite link from letting anyone else join or sign in through it. Accounts it already made keep working. Cannot be switched back on.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_invite_link`](mcp.md#admin_revoke_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/admin/invite-links/{link_id}/switch-on

Switch an invite link back on

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_switch_on_invite_link`](mcp.md#admin_switch_on_invite_link) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `link_id` | path | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`InviteLink`](#invitelink).

### POST /api/bulk/admin/invite-links/delete

Delete an invite link, for many at once

Runs POST /api/admin/invite-links/{link_id}/delete once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_delete_invite_link_bulk`](mcp.md#admin_delete_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/invite-links/restore

Undo deleting an invite link, for many at once

Runs POST /api/admin/invite-links/{link_id}/restore once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_restore_invite_link_bulk`](mcp.md#admin_restore_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/invite-links/revoke

Switch off an invite link, for many at once

Runs POST /api/admin/invite-links/{link_id}/revoke once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_revoke_invite_link_bulk`](mcp.md#admin_revoke_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/bulk/admin/invite-links/switch-on

Switch an invite link back on, for many at once

Runs POST /api/admin/invite-links/{link_id}/switch-on once per item: items holds each one's id and fields, shared the fields they have in common (an item's own win). Each runs as that route would, in order, and one failing does not stop the rest; the reply says how each went. At most 100 items.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | [`admin_switch_on_invite_link_bulk`](mcp.md#admin_switch_on_invite_link_bulk) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of object | yes |  | One entry per thing to change: its id, and any field that differs from shared. |
| `items[].link_id` | string | yes |  | The link's id, from GET /api/admin/invite-links (admin_list_invite_links over MCP). |
| `shared` | object | no |  | Fields every item gets, unless the item sets its own. |

**Reply 200**: Success

[`BulkReply`](#bulkreply).

### POST /api/join/claim

Sign in as an existing account

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 200**: Success

[`Joined`](#joined).

### POST /api/join/create

Join as a new account

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 201**: Success

[`Joined`](#joined).

### POST /api/join/info

What an invite link is

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `label` | string | yes |  |  |
| `remaining` | integer | yes |  |  |

### POST /api/join/match

Accounts matching a name

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  |  |
| `display_name` | string | no |  |  |
| `pin` | string | no |  |  |
| `user_id` | integer | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `can_create` | boolean | yes |  |  |
| `matches` | array of object | yes |  |  |
| `matches[].display_name` | string | yes |  |  |
| `matches[].has_pin` | boolean | yes |  |  |
| `matches[].id` | integer | yes |  |  |

## Owner

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/owner/jobs`](#get-apiownerjobs) | Background jobs | browser session only, the owner |
| POST | [`/api/owner/jobs/{name}/run`](#post-apiownerjobsnamerun) | Run a job now | browser session only, the owner |
| GET | [`/api/owner/logs/days`](#get-apiownerlogsdays) | The days on record | browser session only, instance admins and the owner |
| GET | [`/api/owner/logs/days/{date}`](#get-apiownerlogsdaysdate) | One day's entries | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/days/{date}/delete`](#post-apiownerlogsdaysdatedelete) | Delete one day | browser session only, the owner |
| GET | [`/api/owner/logs/days/{date}/download`](#get-apiownerlogsdaysdatedownload) | One day's entries as a file | browser session only, instance admins and the owner |
| GET | [`/api/owner/logs/ip-names`](#get-apiownerlogsip-names) | What the owner calls addresses | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/ip-names`](#post-apiownerlogsip-names) | Name an address or a range, or rename one | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/ip-names/delete`](#post-apiownerlogsip-namesdelete) | Take a name off an address or a range | browser session only, instance admins and the owner |
| POST | [`/api/owner/logs/prune`](#post-apiownerlogsprune) | Apply the retention rules now | browser session only, the owner |
| GET | [`/api/owner/logs/stream`](#get-apiownerlogsstream) | New log entries as they happen | browser session only, instance admins and the owner |
| GET | [`/api/owner/portal`](#get-apiownerportal) | ProjectPortal's accounts | browser session only, the owner |
| POST | [`/api/owner/portal/connect`](#post-apiownerportalconnect) | Connect ProjectPortal | browser session only, the owner |
| POST | [`/api/owner/portal/disconnect`](#post-apiownerportaldisconnect) | Disconnect ProjectPortal | browser session only, the owner |
| POST | [`/api/owner/portal/owner-sign-in`](#post-apiownerportalowner-sign-in) | Let ProjectPortal sign you in | browser session only, the owner |
| GET | [`/api/owner/settings`](#get-apiownersettings) | config.yaml, as a form | browser session only, the owner |
| POST | [`/api/owner/settings`](#post-apiownersettings) | Save settings | browser session only, the owner |
| POST | [`/api/owner/users/{user_id}/password-access`](#post-apiownerusersuser_idpassword-access) | Allow or block an account's password | browser session only, instance admins and the owner |
| POST | [`/api/portal/owner-login-link`](#post-apiportalowner-login-link) | A login link for the owner, for ProjectPortal | API key only, admins |

### GET /api/owner/jobs

Background jobs

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `jobs` | array of [`Job`](#job) | yes |  |  |

### POST /api/owner/jobs/{name}/run

Run a job now

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes |  | The job's name, from GET /api/owner/jobs. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 202**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/logs/days

The days on record

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no |  | The Logs screen's search. |

**Reply 200**: Success

[`LogDays`](#logdays).

### GET /api/owner/logs/days/{date}

One day's entries

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `date` | path | string | yes |  | The day's date, from GET /api/owner/logs/days. |
| `q` | query | string | no |  | The Logs screen's search. |
| `before` | query | integer or null | no | at least 0 |  |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |

**Reply 200**: Success

[`LogDay`](#logday).

### POST /api/owner/logs/days/{date}/delete

Delete one day

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `date` | path | string | yes |  | The day's date, from GET /api/owner/logs/days. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `deleted` | boolean | yes |  |  |

### GET /api/owner/logs/days/{date}/download

One day's entries as a file

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `date` | path | string | yes |  | The day's date, from GET /api/owner/logs/days. |

**Reply 200**: Success

Text, as `application/x-ndjson`.

### GET /api/owner/logs/ip-names

What the owner calls addresses

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 403, 404, 429, 503 |

**Reply 200**: Success

[`IPNames`](#ipnames).

### POST /api/owner/logs/ip-names

Name an address or a range, or rename one

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes | 1 to 80 characters |  |
| `target` | string | yes | e.g. `10.0.0.0/24` | An address, or a range such as 10.0.0.0/24. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `target` | string | yes |  |  |

### POST /api/owner/logs/ip-names/delete

Take a name off an address or a range

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `target` | string | yes | e.g. `10.0.0.0/24` | An address, or a range such as 10.0.0.0/24. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `deleted` | boolean | yes |  |  |

### POST /api/owner/logs/prune

Apply the retention rules now

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`PruneResult`](#pruneresult).

### GET /api/owner/logs/stream

New log entries as they happen

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no |  | The Logs screen's search. |

**Reply 200**: Success

Text, as `text/event-stream`.

### GET /api/owner/portal

ProjectPortal's accounts

The service accounts ProjectPortal works through, each with its live keys and when they expire.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accounts` | array of [`PortalAccount`](#portalaccount) | yes |  | Every service account, oldest first. |

### POST /api/owner/portal/connect

Connect ProjectPortal

Makes the service account named name (ProjectPortal when left out) if there is none, and one admin key for it, lasting days (1-365), that may make keys for other accounts and never makes sign-in links for other admins. owner_sign_in true also lets it sign you, the owner, in. Answers with the key and its credential, shown only now: paste it into ProjectPortal as this app's admin key.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer | yes | 1 to 365 | How long the key lasts, in days. |
| `name` | string | no | 1 to 80 characters; default `ProjectPortal` | The service account's name. Left out: ProjectPortal. |
| `owner_sign_in` | boolean or null | no |  | true lets the account sign you, the owner, in (owner_sign_in); false stops it. Left out: unchanged. |

**Reply 201**: Success

[`NewAPIKey`](#newapikey).

### POST /api/owner/portal/disconnect

Disconnect ProjectPortal

Revokes every key of the service account user_id, and with them every key and link those keys made. The account stays, with no way in, until Connect gives it a key again.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `user_id` | integer | yes |  | The service account. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `revoked` | integer | yes |  | Its keys revoked. The keys and links they made went with them. |

### POST /api/owner/portal/owner-sign-in

Let ProjectPortal sign you in

on true lets the service account user_id make one-time, 15-minute login links for you, the owner, so Join and Open in ProjectPortal sign you in as yourself. on false stops it. Links it already made still work until used or expired; Disconnect voids them.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  | true lets it make one-time login links for you; false stops it. |
| `user_id` | integer | yes | at least 1 | The service account. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/settings

config.yaml, as a form

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

[`SettingsSnapshot`](#settingssnapshot).

### POST /api/owner/settings

Save settings

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `changes` | object | yes |  | Setting paths and their new values. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `version` | string | yes |  |  |

**Reply 200**: Success

[`SettingsResult`](#settingsresult).

### POST /api/owner/users/{user_id}/password-access

Allow or block an account's password

|  |  |
|---|---|
| Who may call | browser session only, instance admins and the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `user_id` | path | integer | yes | at least 1 | The account's id, from GET /api/admin/users (admin_list_users over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `allowed` | boolean | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |
| `password_blocked` | boolean | yes |  |  |

### POST /api/portal/owner-login-link

A login link for the owner, for ProjectPortal

Only a service account's key, and only once the owner switched on "Sign me in from ProjectPortal" for that account (403 otherwise). Answers a login link for the owner that works once, for 15 minutes, and user_id, the owner's id here. Two-factor sign-in still asks for a code.

|  |  |
|---|---|
| Who may call | API key only, admins |
| MCP tool | None, HTTP only: ProjectPortal's own call: a way in as the owner is never an agent's tool. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |
| `user_id` | integer | yes |  | The owner's account id here. |

## Webhooks

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/owner/webhooks`](#get-apiownerwebhooks) | Webhooks | browser session only, the owner |
| POST | [`/api/owner/webhooks`](#post-apiownerwebhooks) | Create a webhook | browser session only, the owner |
| GET | [`/api/owner/webhooks/events`](#get-apiownerwebhooksevents) | Events a webhook can ask for | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/delete`](#post-apiownerwebhookswebhook_iddelete) | Delete a webhook | browser session only, the owner |
| GET | [`/api/owner/webhooks/{webhook_id}/deliveries`](#get-apiownerwebhookswebhook_iddeliveries) | Recent deliveries | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/deliveries/{delivery_id}/resend`](#post-apiownerwebhookswebhook_iddeliveriesdelivery_idresend) | Send a failed delivery again | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/enabled`](#post-apiownerwebhookswebhook_idenabled) | Switch a webhook on or off | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/rename`](#post-apiownerwebhookswebhook_idrename) | Rename a webhook | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/restore`](#post-apiownerwebhookswebhook_idrestore) | Undo deleting a webhook | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/rotate-secret`](#post-apiownerwebhookswebhook_idrotate-secret) | Replace a webhook's signing secret | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/target`](#post-apiownerwebhookswebhook_idtarget) | Change a webhook's address and events | browser session only, the owner |
| POST | [`/api/owner/webhooks/{webhook_id}/test`](#post-apiownerwebhookswebhook_idtest) | Send a test event | browser session only, the owner |

### GET /api/owner/webhooks

Webhooks

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `q` | query | string | no |  | Keep webhooks whose name or address contains this, in any case. |
| `sort` | query | string | no | one of `name`, `url`, `enabled` | Field to sort the whole list by. Rows without it go last. |
| `dir` | query | string | no | one of `asc`, `desc` | Default asc. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `webhooks` | array of [`Webhook`](#webhook) | yes |  |  |

### POST /api/owner/webhooks

Create a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `events` | array of string | yes |  |  |
| `name` | string | yes | 1 to 80 characters |  |
| `url` | string | yes | 1 to 2000 characters |  |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `enabled` | boolean | yes |  |  |
| `events` | array of string | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `secret` | string | yes |  | Shown in this response only. |
| `url` | string | yes |  |  |

### GET /api/owner/webhooks/events

Events a webhook can ask for

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `events` | array of string | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/delete

Delete a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/webhooks/{webhook_id}/deliveries

Recent deliveries

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `deliveries` | array of [`WebhookDelivery`](#webhookdelivery) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/deliveries/{delivery_id}/resend

Send a failed delivery again

A new delivery with the same body. The failed one stays listed.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |
| `delivery_id` | path | string | yes |  | The delivery's id, from GET /api/owner/webhooks/{webhook_id}/deliveries. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 202**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/enabled

Switch a webhook on or off

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `enabled` | boolean | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/rename

Rename a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `expect` | string or null | no |  | The name you think it has. Answers 409 if it has another. |
| `name` | string | yes | 1 to 80 characters | 1-80 characters. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/restore

Undo deleting a webhook

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`Webhook`](#webhook).

### POST /api/owner/webhooks/{webhook_id}/rotate-secret

Replace a webhook's signing secret

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `secret` | string | yes |  | Shown only here. The old one has stopped working. |

### POST /api/owner/webhooks/{webhook_id}/target

Change a webhook's address and events

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `events` | array of string | yes |  |  |
| `expect` | object or null | no |  | What you think it has now. Answers 409 if it has something else. |
| `expect.events` | array of string | yes |  |  |
| `expect.url` | string | yes |  |  |
| `url` | string | yes | 1 to 2000 characters | Checked like a new webhook's. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/webhooks/{webhook_id}/test

Send a test event

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `webhook_id` | path | string | yes |  | The webhook's id, from GET /api/owner/webhooks. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 202**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## Monitoring

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/api.json`](#get-apiapijson) | This document | browser session or API key, anyone signed in |
| GET | [`/api/api.md`](#get-apiapimd) | The API reference as Markdown tables for people | browser session or API key, anyone signed in |
| GET | [`/api/health`](#get-apihealth) | Is the process up | anyone |
| GET | [`/api/mcp.json`](#get-apimcpjson) | The MCP tools: every tool /mcp has, its arguments, and the route it stands for | browser session or API key, anyone signed in |
| GET | [`/api/mcp.md`](#get-apimcpmd) | The MCP tools as Markdown tables for people | browser session or API key, anyone signed in |
| GET | [`/api/ready`](#get-apiready) | Can the server do real work | anyone |
| GET | [`/mcp`](#get-mcp) | Refused: this server has no stream | anyone |
| POST | [`/mcp`](#post-mcp) | Model Context Protocol, at the key's role | API key only, anyone signed in |
| DELETE | [`/mcp`](#delete-mcp) | Refused: this server keeps no sessions | anyone |
| GET | [`/metrics`](#get-metrics) | Prometheus metrics | API key only, admins |

### GET /api/api.json

This document

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The API reference itself; GET /api/mcp.json is the MCP one. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

An empty object.

### GET /api/api.md

The API reference as Markdown tables for people

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The API reference itself, for people; GET /api/api.json is the same as JSON. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

Text, as `text/markdown`.

### GET /api/health

Is the process up

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/mcp.json

The MCP tools: every tool /mcp has, its arguments, and the route it stands for

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The MCP reference itself; tools/list gives the same list. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

An empty object.

### GET /api/mcp.md

The MCP tools as Markdown tables for people

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The MCP reference itself, for people; tools/list gives the same list. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

Text, as `text/markdown`.

### GET /api/ready

Can the server do real work

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /mcp

Refused: this server has no stream

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 404, 429, 503 |

**Reply 405**: Success

### POST /mcp

Model Context Protocol, at the key's role

|  |  |
|---|---|
| Who may call | API key only, anyone signed in |
| MCP tool | None, HTTP only: The MCP endpoint itself. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

An empty object.

**Reply 200**: Success

An empty object.

### DELETE /mcp

Refused: this server keeps no sessions

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 404, 429, 503 |

**Reply 405**: Success

### GET /metrics

Prometheus metrics

|  |  |
|---|---|
| Who may call | API key only, admins |
| MCP tool | None, HTTP only: Scraped by Prometheus over HTTP. |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

Text, as `text/plain`.

## Censoring

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/censor/channels/{channel_id}`](#get-apicensorchannelschannel_id) | Show the censoring of a channel | browser session or API key, anyone signed in |
| POST | [`/api/censor/channels/{channel_id}`](#post-apicensorchannelschannel_id) | Set the censoring of a channel | browser session or API key, anyone signed in |
| GET | [`/api/censor/settings`](#get-apicensorsettings) | Show your bad words | browser session or API key, anyone signed in |
| POST | [`/api/censor/settings`](#post-apicensorsettings) | Change your bad words | browser session or API key, anyone signed in |
| POST | [`/api/censor/settings/modal`](#post-apicensorsettingsmodal) | Set your Modal token | browser session or API key, anyone signed in |
| GET | [`/api/censor/videos`](#get-apicensorvideos) | Show how far the censoring of videos is | browser session or API key, anyone signed in |
| POST | [`/api/censor/videos`](#post-apicensorvideos) | Set the censoring of many videos | browser session or API key, anyone signed in |
| GET | [`/api/censor/videos/{video_id}`](#get-apicensorvideosvideo_id) | Show what is censored in a video | browser session or API key, anyone signed in |
| POST | [`/api/censor/videos/{video_id}`](#post-apicensorvideosvideo_id) | Set the censoring of a video | browser session or API key, anyone signed in |
| POST | [`/api/censor/videos/{video_id}/mark`](#post-apicensorvideosvideo_idmark) | Say that something is no bad word | browser session or API key, anyone signed in |
| POST | [`/api/censor/videos/{video_id}/scan`](#post-apicensorvideosvideo_idscan) | Look for bad words in a video | browser session or API key, anyone signed in |
| GET | [`/api/censor/voice`](#get-apicensorvoice) | Hear a replacement | browser session or API key, anyone signed in |
| GET | [`/api/owner/censor`](#get-apiownercensor) | Show everyone's bad words | browser session only, the owner |
| POST | [`/api/owner/censor`](#post-apiownercensor) | Change everyone's bad words | browser session only, the owner |
| POST | [`/api/owner/censor/modal`](#post-apiownercensormodal) | Set the Modal token for everyone | browser session only, the owner |

### GET /api/censor/channels/{channel_id}

Show the censoring of a channel

What you said about all its videos.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_channel_censor`](mcp.md#get_channel_censor) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `channel_id` | path | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | string | yes | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |

### POST /api/censor/channels/{channel_id}

Set the censoring of a channel

For all its videos, for you. What is said about a video or a playlist comes first.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_channel_censor`](mcp.md#set_channel_censor) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `channel_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | string | yes | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | string | yes | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |

### GET /api/censor/settings

Show your bad words

Which words are censored for you and what is said instead.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_censor_settings`](mcp.md#get_censor_settings) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

[`PersonCensorSettings`](#personcensorsettings).

### POST /api/censor/settings

Change your bad words

What is left out stays. A list or map that is given replaces the one before, so send all of it. Videos that were listened to follow at once.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_censor_settings`](mcp.md#set_censor_settings) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `add` | array of object or null | no |  | Words of your own. |
| `add[].instead` | string | no | at most 60 characters | What the voice says. Empty: nothing. |
| `add[].words` | array of string | yes |  |  |
| `allow` | array of string or null | no |  | Names and sayings that are never censored. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `groups` | map of boolean or null | no |  | The groups to switch, by name. All others are as usual. |
| `instead` | map of string or null | no |  | What is said in place of a word, where that is not the usual. |
| `modal` | string or null | no | one of ``, `off` | off: your videos are never listened to on Modal. |
| `off` | array of string or null | no |  | Words that are not censored after all. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `voice` | string or null | no | one of ``, `woman`, `man` | Who says it. Empty: as usual. |

**Reply 200**: Success

[`PersonCensorSettings`](#personcensorsettings).

### POST /api/censor/settings/modal

Set your Modal token

What you ask for is then listened to on modal.com, on your account, which is quicker and misses less. Stored encrypted and never shown again.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Keys are entered in the app, by the person they belong to. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `id` | string | yes |  | It starts with ak-. Empty forgets the token. |
| `secret` | string | yes |  | It starts with as-. |

**Reply 200**: Success

[`PersonCensorSettings`](#personcensorsettings).

### GET /api/censor/videos

Show how far the censoring of videos is

For many videos at once: whether each is censored for you, and whether it was listened to already. What is censored in one is in GET /api/censor/videos/{video_id} (get_video_censor over MCP).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_videos_censor`](mcp.md#list_videos_censor) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `videos` | query | string | no |  | Up to 100 video ids, with commas between them. |
| `playlist` | query | string | no | at most 100 characters | The id or address of the playlist of yours that they are in. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `videos` | array of [`CensorState`](#censorstate) | yes |  | In the order asked for. |

### POST /api/censor/videos

Set the censoring of many videos

Like POST /api/censor/videos/{video_id} (set_video_censor over MCP), for up to 5,000 at once: all of them change, or none.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_videos_censor`](mcp.md#set_videos_censor) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `each` | array of object | no |  | Videos that each get their own, such as the before of an earlier call to undo it. |
| `each[].on` | string or null | no | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `each[].sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `each[].video_id` | string | yes |  |  |
| `on` | string or null | no | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `videos` | array of string | no |  | The videos that all get what is given here. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `before` | array of [`CensorBefore`](#censorbefore) | yes |  | What each was set to, to put it back. |

### GET /api/censor/videos/{video_id}

Show what is censored in a video

Whether bad words are censored in it for you, and where they are, by your own words. The words are found by listening to it, which has to be asked for once: see POST /api/censor/videos/{video_id}/scan.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_video_censor`](mcp.md#get_video_censor) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The id of a video on YouTube. |
| `playlist` | query | string | no | at most 100 characters | The id or address of the playlist of yours that it plays in. |

**Reply 200**: Success

[`VideoCensor`](#videocensor).

### POST /api/censor/videos/{video_id}

Set the censoring of a video

For you, on all your devices. What is left out stays as it was. With on set to on it is also listened to, if nobody asked for that before.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_video_censor`](mcp.md#set_video_censor) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The id of a video on YouTube. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | string or null | no | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |

**Reply 200**: Success

[`VideoCensor`](#videocensor).

### POST /api/censor/videos/{video_id}/mark

Say that something is no bad word

For one place in one video, and for you alone. A word that is never bad to you goes in the allow of POST /api/censor/settings.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`mark_cut`](mcp.md#mark_cut) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The id of a video on YouTube. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | integer | yes | 0 to 1000000000 | The start of the cut. |
| `clean` | boolean | yes |  | true: it is no bad word, and is played. false: it is censored again. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`VideoCensor`](#videocensor).

### POST /api/censor/videos/{video_id}/scan

Look for bad words in a video

Has the server listen to the video and write down every word with its time. It is done once for everyone here, and each person's own words are looked up in that. It comes before what is only looked for ahead of time. Asked again while it is under way, it goes on from the new place.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`scan_video`](mcp.md#scan_video) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The id of a video on YouTube. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `again` | boolean | no |  | Forget what was heard and listen to all of it again, for everyone here. |
| `at` | integer | no | 0 to 1000000000 | Where to begin, such as the place it plays at. The rest follows. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`VideoCensor`](#videocensor).

### GET /api/censor/voice

Hear a replacement

An MP3 of one of the replacements in your lists, spoken.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: It is a sound, for the player. |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `text` | query | string | no | at most 60 characters |  |
| `voice` | query | string | no | one of `woman`, `man`; default `woman` |  |

**Reply 200**: The sound

Raw bytes, as `audio/mpeg`.

### GET /api/owner/censor

Show everyone's bad words

Which words are censored for everyone who did not say otherwise, in every instance.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

[`OwnerCensorSettings`](#ownercensorsettings).

### POST /api/owner/censor

Change everyone's bad words

What is left out stays. A list or map that is given replaces the one before.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `add` | array of object or null | no |  | Words of your own. |
| `add[].instead` | string | no | at most 60 characters | What the voice says. Empty: nothing. |
| `add[].words` | array of string | yes |  |  |
| `allow` | array of string or null | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `groups` | map of boolean or null | no |  | The groups to switch, by name. All others are as usual. |
| `instead` | map of string or null | no |  | What is said in place of a word, where that is not the usual. |
| `minutes` | integer or null | no | 0 to 10000 | How many minutes of video a day it listens to for each person. After that it is done on this server. |
| `off` | array of string or null | no |  |  |
| `share` | boolean or null | no |  | Whether your Modal token is used for everyone who has none. |
| `sound` | string or null | no | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `voice` | string or null | no | one of ``, `woman`, `man` | Who says it. Empty: as usual. |

**Reply 200**: Success

[`OwnerCensorSettings`](#ownercensorsettings).

### POST /api/owner/censor/modal

Set the Modal token for everyone

Stored encrypted and never shown again.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `id` | string | yes |  | It starts with ak-. Empty forgets the token. |
| `secret` | string | yes |  | It starts with as-. |

**Reply 200**: Success

[`OwnerCensorSettings`](#ownercensorsettings).

## Find on YouTube

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/subscriptions/add`](#post-apisubscriptionsadd) | Subscribe to channels | browser session or API key, anyone signed in |
| POST | [`/api/subscriptions/remove`](#post-apisubscriptionsremove) | Unsubscribe from channels | browser session or API key, anyone signed in |
| GET | [`/api/youtube/liked`](#get-apiyoutubeliked) | List liked videos | browser session or API key, anyone signed in |
| POST | [`/api/youtube/rate`](#post-apiyoutuberate) | Like or dislike videos | browser session or API key, anyone signed in |
| GET | [`/api/youtube/search`](#get-apiyoutubesearch) | Search YouTube | browser session or API key, anyone signed in |

### POST /api/subscriptions/add

Subscribe to channels

Subscribes you to channels on YouTube. Their videos come into the library with the next sync.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`subscribe`](mcp.md#subscribe) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_ids` | array of string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/subscriptions/remove

Unsubscribe from channels

Ends subscriptions on YouTube. Undoing it subscribes again, from that day.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`unsubscribe`](mcp.md#unsubscribe) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_ids` | array of string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### GET /api/youtube/liked

List liked videos

Videos you liked on YouTube, newest like first, 50 a page, read from YouTube now.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_liked`](mcp.md#list_liked) |
| Errors | 400, 401, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `page` | query | string | no | at most 500 characters | The next of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `found` | array of [`Found`](#found) | yes |  |  |
| `next` | string or null | yes |  | Send as page for more, or null. |

### POST /api/youtube/rate

Like or dislike videos

Likes or dislikes videos on YouTube as you, or takes that back.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`rate_videos`](mcp.md#rate_videos) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `rating` | string | yes | one of `like`, `dislike`, `none` | none takes a like or dislike back. |
| `title` | string | no | at most 200 characters | The video's title, to show in your list of edits when the app does not know the video. |
| `videos` | array of string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### GET /api/youtube/search

Search YouTube

Searches all of YouTube, 25 results a page. Everyone using the app shares 100 searches a day, and each page is one. For videos from your subscriptions use GET /api/library/videos (list_videos over MCP), which is free.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`search_youtube`](mcp.md#search_youtube) |
| Errors | 400, 401, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `q` | query | string | no | at most 200 characters | What to look for. |
| `kind` | query | string | no | one of `video`, `channel`, `playlist`; default `video` |  |
| `order` | query | string | no | one of `relevance`, `date`, `viewCount`, `rating`; default `relevance` |  |
| `length` | query | string | no | one of `any`, `short`, `medium`, `long`; default `any` | For videos: short is under 4 minutes, long over 20. |
| `page` | query | string | no | at most 500 characters | The next of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `found` | array of [`Found`](#found) | yes |  |  |
| `next` | string or null | yes |  | Send as page for more, or null. |

## Instances

| Method | Path | Summary | Who may call |
|---|---|---|---|
| POST | [`/api/owner/control`](#post-apiownercontrol) | Go back to the Instances screen | browser session only, the owner |
| GET | [`/api/owner/instances`](#get-apiownerinstances) | Every instance | browser session or API key, admins |
| POST | [`/api/owner/instances`](#post-apiownerinstances) | Create an instance | browser session or API key, admins |
| POST | [`/api/owner/instances/legacy-credentials/end`](#post-apiownerinstanceslegacy-credentialsend) | Stop credentials from before instances working | browser session only, the owner |
| GET | [`/api/owner/instances/{iid}/accounts`](#get-apiownerinstancesiidaccounts) | An instance's accounts | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/admins`](#post-apiownerinstancesiidadmins) | Appoint or remove an instance admin | browser session or API key, admins |
| POST | [`/api/owner/instances/{iid}/archive`](#post-apiownerinstancesiidarchive) | Archive an instance | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/auth-overrides`](#post-apiownerinstancesiidauth-overrides) | Tighten sign-in for one instance | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/enter`](#post-apiownerinstancesiidenter) | Go into an instance as its owner | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/export`](#post-apiownerinstancesiidexport) | Download one instance | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/limits`](#post-apiownerinstancesiidlimits) | Set an instance's limits | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/rename`](#post-apiownerinstancesiidrename) | Rename an instance | browser session or API key, admins |
| POST | [`/api/owner/instances/{iid}/restore`](#post-apiownerinstancesiidrestore) | Bring an archived instance back | browser session only, the owner |
| POST | [`/api/owner/instances/{iid}/users/{user_id}/move`](#post-apiownerinstancesiidusersuser_idmove) | Move an account to another instance | browser session or API key, admins |
| GET | [`/api/owner/storage`](#get-apiownerstorage) | The disk, and each instance's share | browser session only, the owner |

### POST /api/owner/control

Go back to the Instances screen

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### GET /api/owner/instances

Every instance

Every instance, for the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 401, 403, 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `instances` | array of [`Instance`](#instance) | yes |  |  |
| `legacy_credentials` | boolean | yes |  | Links, keys and browsers from before instances still work in the instance they were moved into. |
| `legacy_instance` | string | no |  | The instance they work in. |
| `legacy_used_30d` | integer or null | no |  | How many of them were used in the last 30 days: sessions, keys and links, each counted once. Only while they still work. |

### POST /api/owner/instances

Create an instance

Makes an instance and its first instance admin, and answers that admin's one-use login link. For the owner's session in control, or a service account's admin key in control (ProjectPortal's); a key also gets portal_key, an admin key for a service account of the same name inside the new instance, lasting as long as the calling key.

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `admin_name` | string | no | at most 80 characters | Name of its first instance admin. Defaults to Instance admin. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes | 1 to 80 characters | The instance's name. Only the owner sees it. |

**Reply 201**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `admin_user_id` | integer | yes |  |  |
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `iid` | string | yes |  |  |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `portal_key` | [`NewAPIKey`](#newapikey) or null | no |  | Only when a control key made the instance: an admin key, shown only now, for a service account of the same name inside it. |
| `unlimited` | boolean | yes |  |  |

### POST /api/owner/instances/legacy-credentials/end

Stop credentials from before instances working

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/owner/instances/{iid}/accounts

An instance's accounts

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `users` | array of [`User`](#user) | yes |  |  |

### POST /api/owner/instances/{iid}/admins

Appoint or remove an instance admin

Makes an account of an instance its instance admin (on: true), or an admin again (on: false). For the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  | true makes the account an instance admin; false makes it an admin. |
| `user_id` | integer | yes | at least 1 |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/archive

Archive an instance

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/auth-overrides

Tighten sign-in for one instance

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `api_keys_off` | boolean | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `invite_links_off` | boolean | no |  |  |
| `passwords_off` | boolean | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/enter

Go into an instance as its owner

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `expires_in_seconds` | integer | yes |  | 0 when it never expires. |
| `login_path` | string | yes |  | Path of the login link. A credential: treat it like a password. |
| `max_uses` | integer | yes |  | 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/export

Download one instance

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `include_key` | boolean | no |  | Put the instance's own key in the file, so it opens without this container. Never secret.key. |

**Reply 200**: Success

Text, as `application/gzip`.

### POST /api/owner/instances/{iid}/limits

Set an instance's limits

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `max_accounts` | integer | yes | at least 0 | Accounts allowed. 0 uses the server's default. |
| `requests_per_minute` | integer | yes | at least 0 | Requests per minute. 0 uses the server's default. |
| `storage_bytes` | integer | yes | at least 0 | File bytes allowed. 0 uses the server's default. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/rename

Rename an instance

Renames an instance. For the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `name` | string | yes | 1 to 80 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/restore

Bring an archived instance back

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 409, 410, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/owner/instances/{iid}/users/{user_id}/move

Move an account to another instance

Moves one account of instance iid, with everything it made, into instance to_iid of this container, in one step: the export and import of an account's data, inside the server, with no size cap. Records get new ids, names clash by on_name_clash, files are sealed again under the target's keys. Without into_user_id the move creates the receiving account; unless keep_source, the source account is deleted once the move has committed. 404 for an instance or account that is not there; 400 when to_iid is iid; 503 instance_offline, 410 instance_purged or 409 for an archived instance; 409 owner_seat for an owner seat, 409 for a service account, 409 instance_full past the target's max_accounts, 409 for a username the target already has; 413 instance_quota past its storage. For the owner's session in control, or a service account's admin key in control (ProjectPortal's).

|  |  |
|---|---|
| Who may call | browser session or API key, admins |
| MCP tool | None, HTTP only: For ProjectPortal's control key, which calls the HTTP API; an MCP connection works inside one instance. |
| Errors | 400, 401, 403, 404, 409, 410, 413, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `iid` | path | string | yes |  | The instance's id. |
| `user_id` | path | integer | yes | at least 1 | The account to move, in instance iid. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `dry_run` | boolean | no |  | true runs the whole move and keeps nothing: nothing is created, imported or deleted. |
| `into_user_id` | integer | no |  | An account of to_iid to merge into. Left out, the move creates one with the source's display name, role, expiry and username. |
| `keep_source` | boolean | no |  | true leaves the source account where it is; by default it is deleted once the move has committed. |
| `on_name_clash` | string | no |  | A record whose name the receiving account already has: suffix (the default), merge or skip, as the import's. |
| `to_iid` | string | yes |  | The instance it moves to, another of this container's. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created` | boolean | yes |  | true when the move made the receiving account (or would have, on a dry run). |
| `dry_run` | boolean | yes |  |  |
| `not_transferred` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | The kinds of record that did not move, and why. |
| `parts` | array of [`TransferPart`](#transferpart) | yes |  | What each part imported, in the order the app registered them. |
| `source_deleted` | boolean | yes |  | false with keep_source, on a dry run, or when the delete after the move failed: then the account is in both instances until it is deleted. |
| `user_id` | integer | yes |  | The receiving account in to_iid; 0 on a dry run that would have created one. |

### GET /api/owner/storage

The disk, and each instance's share

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `disk_free_bytes` | integer | no |  | Left out where the system will not say. |
| `disk_total_bytes` | integer | no |  | Left out where the system will not say. |
| `instances` | array of object | yes |  |  |
| `instances[].bytes` | integer | yes |  | Everything in the instance's folder: database, files and log. |
| `instances[].iid` | string | yes |  |  |

## Managed playlists

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/managed`](#get-apimanaged) | List managed playlists | browser session or API key, anyone signed in |
| GET | [`/api/playlists/{playlist_id}/managed`](#get-apiplaylistsplaylist_idmanaged) | A playlist's rules | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/managed`](#post-apiplaylistsplaylist_idmanaged) | Manage a playlist, or stop | browser session only, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/managed/approve`](#post-apiplaylistsplaylist_idmanagedapprove) | Approve a refresh | browser session only, anyone signed in |
| GET | [`/api/playlists/{playlist_id}/managed/log`](#get-apiplaylistsplaylist_idmanagedlog) | What was changed | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/managed/pin`](#post-apiplaylistsplaylist_idmanagedpin) | Pin a video | browser session or API key, anyone signed in |
| GET | [`/api/playlists/{playlist_id}/managed/preview`](#get-apiplaylistsplaylist_idmanagedpreview) | Preview a refresh | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/managed/refresh`](#post-apiplaylistsplaylist_idmanagedrefresh) | Refresh a playlist now | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/managed/rules`](#post-apiplaylistsplaylist_idmanagedrules) | Change a playlist's rules | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/managed/undo`](#post-apiplaylistsplaylist_idmanagedundo) | Undo a refresh | browser session or API key, anyone signed in |

### GET /api/managed

List managed playlists

The playlists the app refreshes every day, the main one first, each with its rules, its next refresh and whether it waits for you.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_managed`](mcp.md#list_managed) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlists` | array of [`ManagedPlaylist`](#managedplaylist) | yes |  |  |

### GET /api/playlists/{playlist_id}/managed

A playlist's rules

Whether the app looks after a playlist, its rules, and where its refreshing stands.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_managed`](mcp.md#get_managed) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `managed` | [`ManagedPlaylist`](#managedplaylist) or null | yes |  | Null when the playlist was never managed. |

### POST /api/playlists/{playlist_id}/managed

Manage a playlist, or stop

Hands a playlist to the daily refresh, or takes it back. Nothing on YouTube changes until you have approved its first refresh. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  |  |
| `timezone` | string | no | at most 60 characters; default `UTC` | Your clock, as America/New_York, for a playlist's first rules. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `managed` | [`ManagedPlaylist`](#managedplaylist) or null | yes |  | Null when the playlist was never managed. |

### POST /api/playlists/{playlist_id}/managed/approve

Approve a refresh

Runs a refresh that waits for you: a playlist's first one, or one that would remove more than half. The daily refresh goes on from there. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `remove` | array of string | yes |  | The videos that may be removed, from the preview. Any other stays, even if it has become due since. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/playlists/{playlist_id}/managed/log

What was changed

Every refresh of a playlist in the last 90 days that changed something, newest first, with each video and why.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`managed_log`](mcp.md#managed_log) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `runs` | array of [`RefreshRun`](#refreshrun) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/playlists/{playlist_id}/managed/pin

Pin a video

A pinned video never leaves the playlist, and new videos go below the pinned ones at the top. It does not move the video.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`pin_video`](mcp.md#pin_video) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `on` | boolean | yes |  |  |
| `video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `managed` | [`ManagedPlaylist`](#managedplaylist) or null | yes |  | Null when the playlist was never managed. |

### GET /api/playlists/{playlist_id}/managed/preview

Preview a refresh

What a refresh would remove and add now, each with its reason, going by the last sync. Changes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`preview_refresh`](mcp.md#preview_refresh) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `add` | array of [`PlannedVideo`](#plannedvideo) | yes |  | In the order they would go in, the first on top. |
| `count` | integer | yes |  | How many videos the playlist has now. |
| `held` | integer | yes |  | Videos left alone long enough to go, but kept while your history is out of date. |
| `many` | boolean | yes |  | It would remove more than half, so it waits for you to approve it. |
| `remove` | array of [`PlannedVideo`](#plannedvideo) | yes |  |  |
| `units` | integer | yes |  | What it would cost of today's YouTube allowance. |

### POST /api/playlists/{playlist_id}/managed/refresh

Refresh a playlist now

Starts a refresh in the background instead of waiting for its time. It still keeps to the day's limits. What it changed is in GET /api/playlists/{playlist_id}/managed/log (managed_log over MCP).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`refresh_managed`](mcp.md#refresh_managed) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/playlists/{playlist_id}/managed/rules

Change a playlist's rules

Changes the rules sent and leaves the others. What each one means is in GET /api/playlists/{playlist_id}/managed (get_managed over MCP). A changed time counts from the next day the playlist has not been refreshed.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_managed_rules`](mcp.md#set_managed_rules) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `adds` | integer or null | no |  |  |
| `at` | string or null | no |  |  |
| `channels` | array of string or null | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `finished` | integer or null | no |  |  |
| `homepage` | boolean or null | no |  |  |
| `left_days` | integer or null | no |  |  |
| `longest` | integer or null | no |  |  |
| `main` | boolean | no |  | Make this the main playlist. The main one stays main until another is. |
| `per_channel` | integer or null | no |  |  |
| `picky` | boolean or null | no |  |  |
| `removals` | boolean or null | no |  |  |
| `shortest` | integer or null | no |  |  |
| `subscriptions` | boolean or null | no |  |  |
| `timezone` | string or null | no |  |  |
| `words` | array of string or null | no |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `managed` | [`ManagedPlaylist`](#managedplaylist) or null | yes |  | Null when the playlist was never managed. |

### POST /api/playlists/{playlist_id}/managed/undo

Undo a refresh

Puts back what a refresh removed, in its old place, and takes out what it added, in the background. A video taken out this way is not added again by itself.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`undo_refresh`](mcp.md#undo_refresh) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `run_id` | string | yes |  | From the log. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## MediaTracker

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/media-tracker`](#get-apimedia-tracker) | Your MediaTracker | browser session or API key, anyone signed in |
| POST | [`/api/media-tracker`](#post-apimedia-tracker) | Set up your MediaTracker | browser session or API key, anyone signed in |
| POST | [`/api/media-tracker/test`](#post-apimedia-trackertest) | Test your MediaTracker | browser session or API key, anyone signed in |
| POST | [`/api/media-tracker/{video_id}/retry`](#post-apimedia-trackervideo_idretry) | Send a title to MediaTracker again | browser session or API key, anyone signed in |
| POST | [`/api/media-tracker/{video_id}/undo`](#post-apimedia-trackervideo_idundo) | Put a title back in MediaTracker | browser session or API key, anyone signed in |

### GET /api/media-tracker

Your MediaTracker

Whether the films and TV episodes you finish are marked watched in your MediaTracker, and what became of the last ones.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_media_tracker`](mcp.md#get_media_tracker) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Why the last one did not arrive. Empty: it did. |
| `key_set` | boolean | yes |  | Whether a key is set. It is never shown. |
| `on` | boolean | yes |  | Whether what you finish is marked there. |
| `recent` | array of [`MediaTrackerRow`](#mediatrackerrow) | yes |  | The last 50, newest first. |
| `since` | string (date-time) or null | yes |  | Only what is finished after this counts. |
| `url` | string | yes |  | Its address. |

### POST /api/media-tracker

Set up your MediaTracker

What is left out stays. The key is stored encrypted and never shown again. Only what you finish from now on is marked.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Keys are entered in the app, by the person they belong to. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `key` | string or null | no |  | An API key made there, on your own account. Empty forgets it. |
| `on` | boolean or null | no |  |  |
| `url` | string or null | no | at most 500 characters | Such as https://media.example.com. Another address needs its key too. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Why the last one did not arrive. Empty: it did. |
| `key_set` | boolean | yes |  | Whether a key is set. It is never shown. |
| `on` | boolean | yes |  | Whether what you finish is marked there. |
| `recent` | array of [`MediaTrackerRow`](#mediatrackerrow) | yes |  | The last 50, newest first. |
| `since` | string (date-time) or null | yes |  | Only what is finished after this counts. |
| `url` | string | yes |  | Its address. |

### POST /api/media-tracker/test

Test your MediaTracker

Reads one title from its library. Nothing is changed there.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`test_media_tracker`](mcp.md#test_media_tracker) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Empty when it works. |

### POST /api/media-tracker/{video_id}/retry

Send a title to MediaTracker again

For one that failed, that was not in the library, or that you had put back.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`retry_media_tracker`](mcp.md#retry_media_tracker) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Why the last one did not arrive. Empty: it did. |
| `key_set` | boolean | yes |  | Whether a key is set. It is never shown. |
| `on` | boolean | yes |  | Whether what you finish is marked there. |
| `recent` | array of [`MediaTrackerRow`](#mediatrackerrow) | yes |  | The last 50, newest first. |
| `since` | string (date-time) or null | yes |  | Only what is finished after this counts. |
| `url` | string | yes |  | Its address. |

### POST /api/media-tracker/{video_id}/undo

Put a title back in MediaTracker

Makes it there what it was before you finished it here.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`undo_media_tracker`](mcp.md#undo_media_tracker) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Why the last one did not arrive. Empty: it did. |
| `key_set` | boolean | yes |  | Whether a key is set. It is never shown. |
| `on` | boolean | yes |  | Whether what you finish is marked there. |
| `recent` | array of [`MediaTrackerRow`](#mediatrackerrow) | yes |  | The last 50, newest first. |
| `since` | string (date-time) or null | yes |  | Only what is finished after this counts. |
| `url` | string | yes |  | Its address. |

## Notifications

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/notices`](#get-apinotices) | Your notifications | browser session or API key, anyone signed in |
| POST | [`/api/notices`](#post-apinotices) | Choose what you are told | browser session or API key, anyone signed in |
| POST | [`/api/notices/keys/{service}`](#post-apinoticeskeysservice) | Set your keys for a service | browser session or API key, anyone signed in |
| POST | [`/api/notices/test`](#post-apinoticestest) | Send a test notification | browser session or API key, anyone signed in |
| GET | [`/api/owner/notices`](#get-apiownernotices) | App tokens for notifications | browser session only, the owner |
| POST | [`/api/owner/notices/{service}`](#post-apiownernoticesservice) | Set an app token for notifications | browser session only, the owner |

### GET /api/notices

Your notifications

What you are told on your phone when one of your playlists starts, stops or finishes, and which services are set up for it. One playlist is switched on or off in its player settings (notices).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_notifications`](mcp.md#get_notifications) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `finished` | boolean | yes |  |  |
| `services` | array of [`NoticeService`](#noticeservice) | yes |  |  |
| `started` | boolean | yes |  |  |
| `stopped` | boolean | yes |  |  |
| `wait` | integer | yes |  | How many minutes nothing has to play before a playlist counts as stopped. |

### POST /api/notices

Choose what you are told

What is left out stays as it was.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_notifications`](mcp.md#set_notifications) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `finished` | boolean or null | no |  | Told when the last video ended. |
| `started` | boolean or null | no |  | Told once a playlist has played for 10 seconds. |
| `stopped` | boolean or null | no |  | Told when nothing has played on any device for the wait. A shorter pause is not told. |
| `wait` | integer or null | no | 1 to 120 | In minutes. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `finished` | boolean | yes |  |  |
| `services` | array of [`NoticeService`](#noticeservice) | yes |  |  |
| `started` | boolean | yes |  |  |
| `stopped` | boolean | yes |  |  |
| `wait` | integer | yes |  | How many minutes nothing has to play before a playlist counts as stopped. |

### POST /api/notices/keys/{service}

Set your keys for a service

They are stored encrypted and never shown again. What is left out stays, and an empty text forgets it. An iPB address of your own needs an app token of your own: the owner's is only ever sent to the owner's address.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Keys are entered in the app, by the person they belong to. |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `service` | path | string | yes | one of `pushover`, `ipb` | pushover, or ipb for an iPB server. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `token` | string or null | no |  | An app token of your own. Empty: the owner's. |
| `url` | string or null | no | at most 500 characters | iPB's address, such as https://ipb.example.com. Not for Pushover. |
| `user` | string or null | no |  | Your user key. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `finished` | boolean | yes |  |  |
| `services` | array of [`NoticeService`](#noticeservice) | yes |  |  |
| `started` | boolean | yes |  |  |
| `stopped` | boolean | yes |  |  |
| `wait` | integer | yes |  | How many minutes nothing has to play before a playlist counts as stopped. |

### POST /api/notices/test

Send a test notification

Sends one to your own phone now, by each service that is set up.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`send_test_notification`](mcp.md#send_test_notification) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `sent` | array of [`NoticeTried`](#noticetried) | yes |  | One for each service that is set up. |

### GET /api/owner/notices

App tokens for notifications

Which app tokens everyone, in every instance, can use for their notifications.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ipb_set` | boolean | yes |  |  |
| `ipb_url` | string | yes |  |  |
| `pushover_set` | boolean | yes |  | Whether a Pushover app token is set for everyone. It is never shown. |

### POST /api/owner/notices/{service}

Set an app token for notifications

With it, a person only enters their user key. It is stored encrypted and never shown again. What is left out stays, and an empty text forgets it. An iPB token works only on the server that made it, so iPB needs its address too.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `service` | path | string | yes | one of `pushover`, `ipb` | pushover, or ipb for an iPB server. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `token` | string or null | no |  | The app token. |
| `url` | string or null | no | at most 500 characters | iPB's address, such as https://ipb.example.com. Not for Pushover. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ipb_set` | boolean | yes |  |  |
| `ipb_url` | string | yes |  |  |
| `pushover_set` | boolean | yes |  | Whether a Pushover app token is set for everyone. It is never shown. |

## Own playlists

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/kinds`](#get-apikinds) | Show what kind a video is | browser session or API key, anyone signed in |
| POST | [`/api/kinds`](#post-apikinds) | Say what kind a video is | browser session or API key, anyone signed in |
| GET | [`/api/lists`](#get-apilists) | List your own playlists | browser session or API key, anyone signed in |
| POST | [`/api/lists`](#post-apilists) | Create a playlist of your own | browser session or API key, anyone signed in |
| GET | [`/api/lists/{name}`](#get-apilistsname) | Show one of your own playlists | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/delete`](#post-apilistsnamedelete) | Delete a playlist of your own | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/edit`](#post-apilistsnameedit) | Change a playlist of your own | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/add`](#post-apilistsnameitemsadd) | Add videos to a playlist of your own | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/move`](#post-apilistsnameitemsmove) | Reorder a playlist of your own | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/remove`](#post-apilistsnameitemsremove) | Remove videos from a playlist of your own | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/rename`](#post-apilistsnameitemsrename) | Name a direct link | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/restore`](#post-apilistsnameitemsrestore) | Put videos back in a playlist of your own | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/stays`](#post-apilistsnameitemsstays) | Say how long videos stay | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/items/timing`](#post-apilistsnameitemstiming) | Say how long and when videos play | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/link`](#post-apilistsnamelink) | Keep a playlist in sync with YouTube | browser session or API key, anyone signed in |
| GET | [`/api/lists/{name}/mix`](#get-apilistsnamemix) | Show how a playlist fills itself | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/mix`](#post-apilistsnamemix) | Change how a playlist fills itself | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/mix/make`](#post-apilistsnamemixmake) | Make a playlist's mix anew | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/open`](#post-apilistsnameopen) | Get a playlist or schedule ready to play | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/playing`](#post-apilistsnameplaying) | Say which video is playing | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/skip`](#post-apilistsnameskip) | Skip a video | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/sync`](#post-apilistsnamesync) | Sync a playlist with YouTube now | browser session or API key, anyone signed in |
| GET | [`/api/lists/{name}/together`](#get-apilistsnametogether) | Hear what your other devices play | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/together`](#post-apilistsnametogether) | Tell your other devices what this one plays | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/together/leave`](#post-apilistsnametogetherleave) | Stop following your other devices | browser session or API key, anyone signed in |
| POST | [`/api/lists/{name}/undelete`](#post-apilistsnameundelete) | Bring back a deleted playlist | browser session or API key, anyone signed in |
| GET | [`/api/play/{name}`](#get-apiplayname) | Show what an address plays | browser session or API key, anyone signed in |
| POST | [`/api/play/{name}/on`](#post-apiplaynameon) | Go on to the next part | browser session or API key, anyone signed in |
| POST | [`/api/play/{name}/played`](#post-apiplaynameplayed) | Say how much of a part was played | browser session or API key, anyone signed in |
| POST | [`/api/play/{name}/queue`](#post-apiplaynamequeue) | Queue whole playlists | browser session or API key, anyone signed in |
| POST | [`/api/play/{name}/queue/remove`](#post-apiplaynamequeueremove) | Take playlists out of the queue | browser session or API key, anyone signed in |
| GET | [`/api/schedules`](#get-apischedules) | List your schedules | browser session or API key, anyone signed in |
| POST | [`/api/schedules`](#post-apischedules) | Create a schedule | browser session or API key, anyone signed in |
| POST | [`/api/schedules/{name}/delete`](#post-apischedulesnamedelete) | Delete a schedule | browser session or API key, anyone signed in |
| POST | [`/api/schedules/{name}/edit`](#post-apischedulesnameedit) | Change a schedule | browser session or API key, anyone signed in |
| POST | [`/api/schedules/{name}/undelete`](#post-apischedulesnameundelete) | Bring back a deleted schedule | browser session or API key, anyone signed in |
| GET | [`/api/skipped`](#get-apiskipped) | List skipped videos | browser session or API key, anyone signed in |
| POST | [`/api/skipped/{video_id}/undo`](#post-apiskippedvideo_idundo) | Take back a skip | browser session or API key, anyone signed in |
| POST | [`/api/skipped/{video_id}/why`](#post-apiskippedvideo_idwhy) | Say why you skipped a video | browser session or API key, anyone signed in |
| POST | [`/api/taste`](#post-apitaste) | Say more or less like these | browser session or API key, anyone signed in |
| POST | [`/api/taste/{video}`](#post-apitastevideo) | Say more or less like this | browser session or API key, anyone signed in |
| POST | [`/api/timezone`](#post-apitimezone) | Say your time zone | browser session or API key, anyone signed in |
| GET | [`/api/unfinished`](#get-apiunfinished) | List videos to go on with | browser session or API key, anyone signed in |

### GET /api/kinds

Show what kind a video is

What the mixes take a video for, such as a vlog or a podcast, and why.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_video_kind`](mcp.md#get_video_kind) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video` | query | string | no |  | A video's id. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `channel_title` | string | yes |  |  |
| `kind` | string | yes | one of ``, `music`, `vlog`, `podcast`, `asmr`, `tv`, `movie`, `learning`, `other` | Empty when the app knows too little of the video. |
| `why` | string | yes | one of ``, `said`, `title`, `channel`, `youtube` | said: you told it. title: by its title. channel: by the channel's other videos. youtube: by YouTube's category. |

### POST /api/kinds

Say what kind a video is

Corrects what the mixes take a video, or its whole channel, for. It holds until you change it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_video_kind`](mcp.md#set_video_kind) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `kind` | string | yes | one of ``, `music`, `vlog`, `podcast`, `asmr`, `tv`, `movie`, `learning`, `other` | Empty takes back what you said. |
| `video` | string | yes |  |  |
| `whole_channel` | boolean | no |  | Say it of all videos of its channel, instead of this one. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `channel_title` | string | yes |  |  |
| `kind` | string | yes | one of ``, `music`, `vlog`, `podcast`, `asmr`, `tv`, `movie`, `learning`, `other` | Empty when the app knows too little of the video. |
| `why` | string | yes | one of ``, `said`, `title`, `channel`, `youtube` | said: you told it. title: by its title. channel: by the channel's other videos. youtube: by YouTube's category. |

### GET /api/lists

List your own playlists

The playlists that live in this app, by name. They change nothing on YouTube, but for one that is kept in sync (link); those on YouTube are in GET /api/playlists (list_playlists over MCP).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_own_playlists`](mcp.md#list_own_playlists) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `lists` | array of [`OwnPlaylist`](#ownplaylist) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### POST /api/lists

Create a playlist of your own

Makes a playlist in this app, empty or with the videos of one on YouTube. YouTube is not changed.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`create_own_playlist`](mcp.md#create_own_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `copy_of` | string | no | at most 200 characters | The id or slug of a YouTube playlist whose videos to put in it. In a daily playlist, what was added there in the last 2 days is today's, and the rest are keepers. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `kind` | string | no | one of `daily`, `watch`, `keep`; default `keep` | daily: each day's videos leave when the next day's go in, keepers stay. watch: a video leaves once it is watched. keep: nothing leaves by itself. |
| `name` | string | yes | 1 to 150 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### GET /api/lists/{name}

Show one of your own playlists

A playlist and its videos in order, a page at a time.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_own_playlist`](mcp.md#get_own_playlist) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `items` | array of [`OwnPlaylistItem`](#ownplaylistitem) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/lists/{name}/delete

Delete a playlist of your own

It can be brought back for 30 days. Its videos keep their history and places.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`delete_own_playlist`](mcp.md#delete_own_playlist) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/lists/{name}/edit

Change a playlist of your own

Changes its name, address, kind or settings. What is not sent stays.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`edit_own_playlist`](mcp.md#edit_own_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clear_watched` | boolean or null | no |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `follow` | string or null | no | at most 200 characters | A YouTube playlist whose new videos go in here too, by id or slug. Empty stops it. |
| `kind` | string or null | no | one of `daily`, `watch`, `keep` | daily: each day's videos leave when the next day's go in, keepers stay. watch: a video leaves once it is watched. keep: nothing leaves by itself. |
| `lock` | boolean or null | no |  | Whether the player locks once this playlist plays. |
| `percent` | integer or null | no | 10 to 100 | How much has to be played to count as watched. |
| `player` | object or null | no |  | The player's settings while it plays. An empty one goes back to your own settings. |
| `player.buttons` | string or null | no | one of ``, `over`, `fold`, `always` | over: on top of the video, gone a few seconds after the last touch. fold: under the video, folded into a strip meanwhile. always: under the video. Empty: as usual, which is over. |
| `player.captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `player.censor` | string or null | no | one of ``, `on`, `off` | Whether bad words are censored in everything you play, and looked for ahead of time in your playlists. A video, a playlist or a channel can say otherwise. Empty: as usual, which is off. |
| `player.design` | string or null | no | one of ``, `calm`, `bar`, `big` | How the buttons over the video look. calm: five round ones in the middle. bar: all in one bar at the foot. big: large ones with words. Empty: as usual, which is calm. |
| `player.effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `player.fullscreen` | string or null | no | one of ``, `on`, `off` | Whether playing goes to fullscreen, where the browser can. Empty: as usual, which is on. |
| `player.history` | string or null | no | one of ``, `on`, `off` | off: videos play signed out of YouTube, so its watch history does not get them. The app's own history and places are kept either way. Empty: as usual, which is on. |
| `player.notices` | string or null | no | one of ``, `on`, `off` | Whether you are told on your phone when a playlist starts, stops or finishes, once a service is set up (GET /api/notices). Empty: as usual, which is on. |
| `player.together` | string or null | no | one of ``, `on`, `off` | Whether your devices that have the same playlist open play in step. A device where it was switched on or off in the player keeps its own choice. Empty: as usual, which is on. |
| `player.volume` | string or null | no |  | How loud videos play, in percent of the device's volume, as text: 0 to 100. Empty: as usual, which is 100. A video's own volume comes first. |
| `slug` | string | no | at most 60 characters | Its new address, like sleep-mix. An icon or bookmark of the old one stops working. |
| `title` | string or null | no | 1 to 150 characters | Its new name. The address stays. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/add

Add videos to a playlist of your own

Adds YouTube videos and direct links, in the order given. In a daily playlist the first ones of a new day send the day before's away. The server never opens a direct link; the browser plays it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`add_to_own_playlist`](mcp.md#add_to_own_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `queued` | boolean | no |  | Only to be played soon, with where next or queue: in a daily playlist these do not count as the new day's videos. |
| `stays` | string | no | one of ``, `keep`, `watched`, `today` | How long this video stays: for good, until it is watched, or for today. Empty: as its playlist does. |
| `videos` | array of object | yes |  |  |
| `videos[].channel` | string | no | at most 300 characters |  |
| `videos[].link` | string | yes | 1 to 2000 characters | A YouTube video's id or link, or a direct https link to a sound or video file. |
| `videos[].title` | string | no | at most 300 characters | For what is not in the library. Worked out when left out. |
| `where` | string | no | one of ``, `top`, `next`, `queue`, `end`, `sorted` | next: right after the one playing. queue: after the one playing and what is queued behind it. sorted: where it belongs in the order the playlist is in (GET /api/videos/{video_id}/playlists says which), or as empty when it is in none. Empty: today's videos before the keepers in a daily playlist, or else the end. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | array of string | yes |  | The new items' ids. |
| `left` | array of string | yes |  | The items of an earlier day that made room for these. POST /api/lists/{name}/items/restore (restore_to_own_playlist over MCP) puts them back. |
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/move

Reorder a playlist of your own

Moves items together, in the order they have.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`move_in_own_playlist`](mcp.md#move_in_own_playlist) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `after` | string | no |  | The item they go after. Empty is the top. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/remove

Remove videos from a playlist of your own

They keep their history and places, and can be put back with restore.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`remove_from_own_playlist`](mcp.md#remove_from_own_playlist) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/rename

Name a direct link

Changes the title of a direct link in a playlist. A YouTube video keeps the title YouTube gives it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`rename_own_playlist_item`](mcp.md#rename_own_playlist_item) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `item` | string | yes |  |  |
| `title` | string | yes | 1 to 300 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/restore

Put videos back in a playlist of your own

Puts back what left the playlist, whether by hand or by itself, where it was. The last 300 are kept.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`restore_to_own_playlist`](mcp.md#restore_to_own_playlist) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/stays

Say how long videos stay

For single videos, whatever the playlist's kind.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_own_playlist_stays`](mcp.md#set_own_playlist_stays) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `stays` | string | yes | one of ``, `keep`, `watched`, `today` | How long this video stays: for good, until it is watched, or for today. Empty: as its playlist does. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/items/timing

Say how long and when videos play

For single videos in a playlist: a time limit after which the next one plays, where to begin the first time, the part of it to play, and the hours of the day it plays in. What is not sent is cleared.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_own_playlist_timing`](mcp.md#set_own_playlist_timing) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `end_at` | integer | no | 0 to 1000000 | Where it stops, in seconds, and the next one plays. Only the part from start_at to here plays, every time, and it counts as watched once that part was. 0: to its end. |
| `from_time` | string | no |  | A time of day such as 21:00, or empty. |
| `items` | array of string | yes |  | Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own. |
| `limit` | integer | no | 0 to 86400 | How many seconds it plays before the next video is on. It keeps its place, and goes on from there the next time. 0: to its end. |
| `start_at` | integer | no | 0 to 1000000 | Where it begins the first time it plays, in seconds. After that it goes on from where it was left, unless end_at is set. |
| `to_time` | string | no |  | A time of day such as 21:00, or empty. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/link

Keep a playlist in sync with YouTube

From then on, what is added, removed or moved is carried over, both ways or one way. It starts by adding what the other side does not have, and removes nothing. After that a video that leaves this playlist by itself, watched or with its day, also leaves YouTube with both and out. Direct links stay here. Changes on YouTube cost 50 units each and are in GET /api/edits, where they can be undone. Ask with preview first.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`link_own_playlist`](mcp.md#link_own_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `playlist` | string | yes | at most 200 characters | A YouTube playlist, by id or slug. Empty ends it, and both playlists stay as they are. |
| `preview` | boolean | no |  | Only answer what it would do. Changes nothing. |
| `way` | string | no | one of `both`, `in`, `out`; default `both` | both: what changes on either side is made on the other. in: what changes on YouTube is made here, and not the other way. out: what changes here is made on YouTube, and not the other way. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `here` | integer | yes |  | With preview: videos that would come in here. |
| `moves` | integer | yes |  | With preview: videos that would change places on YouTube. |
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |
| `there` | integer | yes |  | With preview: videos that would be added on YouTube. |
| `units` | integer | yes |  | What that costs of the daily YouTube allowance. |
| `units_left` | integer | yes |  | What you can still spend today. What does not fit is made on the next days. |

### GET /api/lists/{name}/mix

Show how a playlist fills itself

The mix of one of your own playlists: its steps, and what your watching taught it. A count, size or channel that is 0 or empty follows what was learned.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_own_playlist_mix`](mcp.md#get_own_playlist_mix) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `hour` | integer | yes | 0 to 23 | The hour of the person's day at which the new videos go in. |
| `keepers` | integer | yes | 0 to 10 | In a daily playlist: how many of the videos that stay come up between the new ones each day. |
| `learned` | array of [`LearnedKind`](#learnedkind) | yes |  |  |
| `learned_size` | integer | yes |  | How many videos make a day, as learned. |
| `on` | boolean | yes |  |  |
| `size` | integer | yes | 0 to 50 | How many videos in a day, or how many it holds. 0: as learned. |
| `steps` | array of [`MixStep`](#mixstep) | yes |  |  |
| `style` | string | yes | one of `mixed`, `calm`, `spread`, `shows` | mixed: step by step, the kinds of a step in turns. calm: the longest last. spread: no channel twice in a row. shows: what was begun first, then episodes, then films. |

### POST /api/lists/{name}/mix

Change how a playlist fills itself

Turns the mix of one of your own playlists on or off, or changes it. What is not sent stays. What you set stays as you set it; 0 or empty goes back to what is learned.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_own_playlist_mix`](mcp.md#set_own_playlist_mix) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `hour` | integer or null | no | 0 to 23 | The hour of the person's day at which the new videos go in. |
| `keepers` | integer or null | no | 0 to 10 | In a daily playlist: how many of the videos that stay come up between the new ones each day. |
| `on` | boolean | yes |  | Off: the app puts nothing in by itself. What is there stays. |
| `size` | integer or null | no | 0 to 50 | How many videos in a day, or how many it holds. 0: as learned. |
| `steps` | array of object or null | no |  |  |
| `steps[].channel` | string | no | at most 60 characters | The id of a channel to take first. Empty: as learned. |
| `steps[].count` | integer | no | 0 to 20 | How many of them. 0: as learned. |
| `steps[].kinds` | array of string | yes |  |  |
| `style` | string or null | no | one of `mixed`, `calm`, `spread`, `shows` | mixed: step by step, the kinds of a step in turns. calm: the longest last. spread: no channel twice in a row. shows: what was begun first, then episodes, then films. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/lists/{name}/mix/make

Make a playlist's mix anew

Takes out what the mix put in and chooses again, now. Videos you added, and those that stay, are left alone.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`make_own_playlist_mix`](mcp.md#make_own_playlist_mix) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `count` | integer | yes |  | How many videos went in. |

### POST /api/lists/{name}/open

Get a playlist or schedule ready to play

Takes out what is due to leave, and says which playlist is on and which of its items to go on with: the one played last, or the one after it when that is over. A schedule goes on in the part it was in, or in the one whose time of day it is.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The player calls this when an address is opened. |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `timezone` | string | no | at most 60 characters | Yours, such as America/New_York, so a day begins when yours does. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `part` | object | yes |  |  |
| `part.cut` | boolean | yes |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `part.ends_at` | string (date-time) or null | yes |  | When a part with a time of day of its own is next. |
| `part.id` | string | yes |  |  |
| `part.length` | integer | yes |  | How long the part plays, in seconds. 0: no limit. |
| `part.name` | string | yes |  |  |
| `part.next` | string | yes |  | The name of what plays after it. Empty: nothing. |
| `part.played` | number | yes |  | How much of that was played. |
| `part.queued` | boolean | yes |  | Whether a queued playlist is on, in place of what the address opens. |
| `part.run` | string | yes |  | Names this start of the part. Empty: the playlist plays as itself. |
| `part.schedule` | boolean | yes |  | Whether the address is a schedule's. If not, it is a playlist's. |
| `part.slug` | string | yes |  |  |
| `part.waiting` | array of object | yes |  | The queued playlists, the next one first. |
| `part.waiting[].id` | string | yes |  |  |
| `part.waiting[].name` | string | yes |  |  |
| `playlist` | [`OwnPlaylist`](#ownplaylist) or null | yes |  | The playlist that is on. None: everything was played. |

### POST /api/lists/{name}/playing

Say which video is playing

So the playlist goes on from it on every device.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The player calls this as it goes from one video to the next. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `item` | string | yes |  | Empty: the playlist is over, and begins at its top the next time. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/lists/{name}/skip

Skip a video

Collects it with the skipped videos (GET /api/skipped, list_skipped over MCP). It leaves a daily or watch playlist, and stays in one that keeps its videos.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`skip_video`](mcp.md#skip_video) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | number | no | 0 to 1000000 | How far in it was, in seconds. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `item` | string | yes |  |  |
| `why` | string | no | one of ``, `not_now`, `mood`, `seen`, `long`, `dull`, `never` | not_now: another time. mood: does not fit here. seen: known already. long: too long. dull: lost interest. never: nothing like this again. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### POST /api/lists/{name}/sync

Sync a playlist with YouTube now

Reads its YouTube playlist again and carries over what changed, without waiting for the hourly sync. One that paused goes on.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sync_own_playlist`](mcp.md#sync_own_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `anyway` | boolean | no |  | Also when many videos would be removed. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### GET /api/lists/{name}/together

Hear what your other devices play

Held until another of your devices with this playlist or schedule open does something, for 25 seconds at most.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The player holds this open to stay in step with your other devices. |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |
| `device` | query | string | no |  | A random name for this open player. |
| `label` | query | string | no | at most 40 characters | The kind of device, such as iPad. |
| `mark` | query | string | no | at most 120 characters | From the last answer. Empty: answer at once. |

**Reply 200**: Success

[`Together`](#together).

### POST /api/lists/{name}/together

Tell your other devices what this one plays

Your other devices with this playlist open do the same.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Sent by the player when you play, pause, jump or change the video. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `device` | string | yes |  | A random name for this open player. |
| `item` | string | yes |  |  |
| `label` | string | no | at most 40 characters | The kind of device, such as iPad. |
| `place` | number | yes | 0 to 1000000 |  |
| `played` | number | no | 0 to 1000000 |  |
| `playing` | boolean | yes |  |  |
| `rate` | number | no | 0.1 to 16; default `1` |  |
| `slip` | boolean | no |  | It only fell behind, and nobody asked for it. Heard from the leading device alone. |

**Reply 200**: Success

[`Together`](#together).

### POST /api/lists/{name}/together/leave

Stop following your other devices

They go on without this one.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Sent by the player when it is closed. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `device` | string | yes |  | A random name for this open player. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/lists/{name}/undelete

Bring back a deleted playlist

By its id, within 30 days.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`undelete_own_playlist`](mcp.md#undelete_own_playlist) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `playlist` | [`OwnPlaylist`](#ownplaylist) | yes |  |  |

### GET /api/play/{name}

Show what an address plays

Which playlist is on at a playlist's or schedule's address, how far that part is, and what waits behind it. Changes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_playing`](mcp.md#get_playing) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `part` | object | yes |  |  |
| `part.cut` | boolean | yes |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `part.ends_at` | string (date-time) or null | yes |  | When a part with a time of day of its own is next. |
| `part.id` | string | yes |  |  |
| `part.length` | integer | yes |  | How long the part plays, in seconds. 0: no limit. |
| `part.name` | string | yes |  |  |
| `part.next` | string | yes |  | The name of what plays after it. Empty: nothing. |
| `part.played` | number | yes |  | How much of that was played. |
| `part.queued` | boolean | yes |  | Whether a queued playlist is on, in place of what the address opens. |
| `part.run` | string | yes |  | Names this start of the part. Empty: the playlist plays as itself. |
| `part.schedule` | boolean | yes |  | Whether the address is a schedule's. If not, it is a playlist's. |
| `part.slug` | string | yes |  |  |
| `part.waiting` | array of object | yes |  | The queued playlists, the next one first. |
| `part.waiting[].id` | string | yes |  |  |
| `part.waiting[].name` | string | yes |  |  |
| `playlist` | [`OwnPlaylist`](#ownplaylist) or null | yes |  | The playlist that is on. None: everything was played. |

### POST /api/play/{name}/on

Go on to the next part

Leaves the part that is on for what comes after it: a queued playlist, the next part of a schedule, or back to what was on before. When another device did so already, run is no longer the present one, and the answer only says what is on.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The player calls this when a part is over. |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `how` | string | no | one of `next`, `over`, `back`, `start`; default `next` | next: there was more in it. over: its videos ran out. back: to what the address itself plays, leaving a queued playlist. start: a schedule from its first part. |
| `played` | number | no | 0 to 1000000 | How much of it was played so far, in seconds. |
| `run` | string | no |  | The run of what is on, from the answer that opened it. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `part` | object | yes |  |  |
| `part.cut` | boolean | yes |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `part.ends_at` | string (date-time) or null | yes |  | When a part with a time of day of its own is next. |
| `part.id` | string | yes |  |  |
| `part.length` | integer | yes |  | How long the part plays, in seconds. 0: no limit. |
| `part.name` | string | yes |  |  |
| `part.next` | string | yes |  | The name of what plays after it. Empty: nothing. |
| `part.played` | number | yes |  | How much of that was played. |
| `part.queued` | boolean | yes |  | Whether a queued playlist is on, in place of what the address opens. |
| `part.run` | string | yes |  | Names this start of the part. Empty: the playlist plays as itself. |
| `part.schedule` | boolean | yes |  | Whether the address is a schedule's. If not, it is a playlist's. |
| `part.slug` | string | yes |  |  |
| `part.waiting` | array of object | yes |  | The queued playlists, the next one first. |
| `part.waiting[].id` | string | yes |  |  |
| `part.waiting[].name` | string | yes |  |  |
| `playlist` | [`OwnPlaylist`](#ownplaylist) or null | yes |  | The playlist that is on. None: everything was played. |

### POST /api/play/{name}/played

Say how much of a part was played

So a schedule goes on where it was on every device.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The player calls this while it plays. |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `played` | number | yes | 0 to 1000000 | How much of it was played so far, in seconds. |
| `run` | string | yes |  | The run of what is on, from the answer that opened it. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/play/{name}/queue

Queue whole playlists

Each plays to its end once the video that is on is over, and then the playlist or schedule goes on where it was.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`queue_playlists`](mcp.md#queue_playlists) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `first` | boolean | no |  | Before the others that wait. |
| `lists` | array of string | yes |  | The playlists to queue, by id or address. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | array of string | yes |  | What each is called in the queue, for taking it out. |
| `part` | object | yes |  |  |
| `part.cut` | boolean | yes |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `part.ends_at` | string (date-time) or null | yes |  | When a part with a time of day of its own is next. |
| `part.id` | string | yes |  |  |
| `part.length` | integer | yes |  | How long the part plays, in seconds. 0: no limit. |
| `part.name` | string | yes |  |  |
| `part.next` | string | yes |  | The name of what plays after it. Empty: nothing. |
| `part.played` | number | yes |  | How much of that was played. |
| `part.queued` | boolean | yes |  | Whether a queued playlist is on, in place of what the address opens. |
| `part.run` | string | yes |  | Names this start of the part. Empty: the playlist plays as itself. |
| `part.schedule` | boolean | yes |  | Whether the address is a schedule's. If not, it is a playlist's. |
| `part.slug` | string | yes |  |  |
| `part.waiting` | array of object | yes |  | The queued playlists, the next one first. |
| `part.waiting[].id` | string | yes |  |  |
| `part.waiting[].name` | string | yes |  |  |

### POST /api/play/{name}/queue/remove

Take playlists out of the queue

They stay as they are; they only no longer wait.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`unqueue_playlists`](mcp.md#unqueue_playlists) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `waiting` | array of string | yes |  | The ids they have in the queue. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/schedules

List your schedules

Schedules play several playlists one after the other, each for a time or from a time of day.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_schedules`](mcp.md#list_schedules) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `schedules` | array of [`Schedule`](#schedule) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/schedules

Create a schedule

For example an hour of one playlist, an hour of another, and then a third until it runs out.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`create_schedule`](mcp.md#create_schedule) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `cut` | boolean | no |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `name` | string | yes | 1 to 150 characters |  |
| `parts` | array of object | yes |  | In the order they play. |
| `parts[].at` | string | no |  | The time of day it begins at, such as 21:00, whatever plays before it. Empty: once the part before is over. |
| `parts[].list` | string | yes | 1 to 100 characters | The playlist, by id or address. |
| `parts[].seconds` | integer | no | 0 to 86400 | How long it plays, counting only what was really played. 0: until its videos run out. |
| `repeat` | boolean | no |  | Whether it begins again after its last part. |
| `slug` | string | no | at most 60 characters | Its address, like default-mix: it plays at /play/{slug}. Empty: from its name. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `schedule` | [`Schedule`](#schedule) | yes |  |  |

### POST /api/schedules/{name}/delete

Delete a schedule

Its playlists stay. It can be brought back for 30 days.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`delete_schedule`](mcp.md#delete_schedule) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/schedules/{name}/edit

Change a schedule

Changes its name, address, parts or settings. What is not sent stays.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`edit_schedule`](mcp.md#edit_schedule) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `cut` | boolean or null | no |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `parts` | array of object or null | no |  | All of its parts, in place of the ones it has. |
| `parts[].at` | string | no |  | The time of day it begins at, such as 21:00, whatever plays before it. Empty: once the part before is over. |
| `parts[].list` | string | yes | 1 to 100 characters | The playlist, by id or address. |
| `parts[].seconds` | integer | no | 0 to 86400 | How long it plays, counting only what was really played. 0: until its videos run out. |
| `repeat` | boolean or null | no |  | Whether it begins again after its last part. |
| `slug` | string | no | at most 60 characters | Its new address. An icon or bookmark of the old one stops working. |
| `title` | string or null | no | 1 to 150 characters | Its new name. The address stays. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `schedule` | [`Schedule`](#schedule) | yes |  |  |

### POST /api/schedules/{name}/undelete

Bring back a deleted schedule

By its id, within 30 days.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`undelete_schedule`](mcp.md#undelete_schedule) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | at most 100 characters | The playlist's id or address, from GET /api/lists (list_own_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `schedule` | [`Schedule`](#schedule) | yes |  |  |

### GET /api/skipped

List skipped videos

Every video you skipped, newest first.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_skipped`](mcp.md#list_skipped) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `skipped` | array of [`Skipped`](#skipped) | yes |  |  |
| `total` | integer | yes |  |  |

### POST /api/skipped/{video_id}/undo

Take back a skip

The video is no longer counted as skipped, and goes back where it was.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`undo_skip`](mcp.md#undo_skip) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `put_back` | boolean | no | default `true` | Also put it back in the playlist it left. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/skipped/{video_id}/why

Say why you skipped a video

The mixes learn from it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`explain_skip`](mcp.md#explain_skip) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `why` | string | yes | one of ``, `not_now`, `mood`, `seen`, `long`, `dull`, `never` | not_now: another time. mood: does not fit here. seen: known already. long: too long. dull: lost interest. never: nothing like this again. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/taste

Say more or less like these

The same as for one video, for many at once.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`say_videos_taste`](mcp.md#say_videos_taste) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `list` | string | no | at most 100 characters | The playlist it is said in: the id or address of one of your own, or the id of one on YouTube. It counts most there, half as much elsewhere for videos of the same kind, such as vlogs, and little for the rest. Empty: said outside a playlist. |
| `say` | string | yes | one of `more`, `less`, `` | more: more like this. less: not interested, and it is never chosen again, in any playlist. Empty takes back what was said last. |
| `videos` | array of string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/taste/{video}

Say more or less like this

Teaches the mixes and the suggestions what you like, by one video. Nothing changes on YouTube.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`say_video_taste`](mcp.md#say_video_taste) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel` | string | no | at most 300 characters | The name of its channel. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `list` | string | no | at most 100 characters | The playlist it is said in: the id or address of one of your own, or the id of one on YouTube. It counts most there, half as much elsewhere for videos of the same kind, such as vlogs, and little for the rest. Empty: said outside a playlist. |
| `say` | string | yes | one of `more`, `less`, `` | more: more like this. less: not interested, and it is never chosen again, in any playlist. Empty takes back what was said last. |
| `title` | string | no | at most 300 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/timezone

Say your time zone

So a day of your playlists begins when yours does.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: The web app sends the browser's own time zone. |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `timezone` | string | yes | 1 to 64 characters | Such as America/New_York. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/unfinished

List videos to go on with

Videos you began in this app's player and did not finish, the last played first, also those that left their playlist. Skipped ones are left out.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_unfinished`](mcp.md#list_unfinished) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |
| `unfinished` | array of [`Unfinished`](#unfinished) | yes |  |  |

## Playlist editing

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/edits`](#get-apiedits) | List your edits | browser session or API key, anyone signed in |
| GET | [`/api/edits/{edit_id}`](#get-apieditsedit_id) | Show an edit | browser session or API key, anyone signed in |
| POST | [`/api/edits/{edit_id}/stop`](#post-apieditsedit_idstop) | Stop an edit | browser session or API key, anyone signed in |
| POST | [`/api/edits/{edit_id}/undo`](#post-apieditsedit_idundo) | Undo an edit | browser session or API key, anyone signed in |
| POST | [`/api/playlists`](#post-apiplaylists) | Create a playlist | browser session or API key, anyone signed in |
| POST | [`/api/playlists/merge`](#post-apiplaylistsmerge) | Merge playlists | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/delete`](#post-apiplaylistsplaylist_iddelete) | Delete a playlist | browser session only, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/edit`](#post-apiplaylistsplaylist_idedit) | Edit a playlist's details | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/sort`](#post-apiplaylistsplaylist_idsort) | Sort a playlist | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/split`](#post-apiplaylistsplaylist_idsplit) | Split a playlist | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/tidy`](#post-apiplaylistsplaylist_idtidy) | Clean up a playlist | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/videos/add`](#post-apiplaylistsplaylist_idvideosadd) | Add videos to a playlist | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/videos/move`](#post-apiplaylistsplaylist_idvideosmove) | Reorder a playlist's videos | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/videos/remove`](#post-apiplaylistsplaylist_idvideosremove) | Remove videos from a playlist | browser session or API key, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/videos/send`](#post-apiplaylistsplaylist_idvideossend) | Move or copy videos to another playlist | browser session or API key, anyone signed in |

### GET /api/edits

List your edits

What you asked to change on YouTube in the last 90 days, newest first: what is waiting, what was made, and what was refused.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_edits`](mcp.md#list_edits) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edits` | array of [`Edit`](#edit) | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `total` | integer | yes |  |  |

### GET /api/edits/{edit_id}

Show an edit

How far one edit is, and each of its changes.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_edit`](mcp.md#get_edit) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `edit_id` | path | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/edits/{edit_id}/stop

Stop an edit

Leaves out what an edit has not done yet. What it did stays, and can be undone.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`stop_edit`](mcp.md#stop_edit) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `edit_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/edits/{edit_id}/undo

Undo an edit

Puts back what an edit changed, as an edit of its own. A deleted playlist comes back as a new one with the same videos and another address. Undoing the making of a playlist deletes it, which needs a browser session.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`undo_edit`](mcp.md#undo_edit) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `edit_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists

Create a playlist

Makes a playlist on YouTube, with videos in it if you name some. Like every edit it is made in the background: GET /api/edits/{edit_id} (get_edit over MCP) says how far it is.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`create_playlist`](mcp.md#create_playlist) |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `description` | string | no | at most 5000 characters |  |
| `privacy` | string | no | one of `public`, `unlisted`, `private`; default `private` |  |
| `title` | string | yes | 1 to 150 characters |  |
| `videos` | array of string | no |  | Video ids to put in it, in order. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/merge

Merge playlists

Puts every video of some playlists in one, each once. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`merge_playlists`](mcp.md#merge_playlists) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `delete` | boolean | no |  | Delete the others once every video has arrived. Needs a browser session. |
| `new_title` | string | no | at most 150 characters | Make a new playlist with this title instead of naming one. |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `playlists` | array of string | yes |  | Ids or slugs of the playlists to take videos from. |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `privacy` | string | no | one of `public`, `unlisted`, `private`; default `private` | For a new playlist. |
| `to` | string | no | at most 200 characters | The id or slug of the playlist that gets them. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/delete

Delete a playlist

Deletes a playlist on YouTube. The videos themselves stay. Undoing it makes a new playlist with the same videos, which has another address. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/edit

Edit a playlist's details

Changes a playlist's title, description or privacy on YouTube. What is not sent stays.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`edit_playlist`](mcp.md#edit_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `description` | string or null | no | at most 5000 characters |  |
| `privacy` | string or null | no | one of `public`, `unlisted`, `private` |  |
| `title` | string or null | no | 1 to 150 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/sort

Sort a playlist

Puts a playlist's videos in order on YouTube, with as few moves as it takes. Pinned ones at the top stay there. YouTube allows it only in a playlist whose order is set to manual there. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`sort_playlist`](mcp.md#sort_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `by` | string | yes | one of `title`, `channel`, `published`, `added`, `duration`, `views`, `watched`, `random`, `reverse` | random is a shuffle, reverse turns the order it has now around; neither uses dir. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `dir` | string | no | one of `asc`, `desc`; default `asc` |  |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `seed` | integer | no | 0 to 2147483647 | Any number, for random: the same one gives the same order, so send the preview's again. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/split

Split a playlist

Divides a playlist's videos over new ones, which get its title with a number or the channel's name, and its privacy. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`split_playlist`](mcp.md#split_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `by` | string | yes | one of `size`, `channel` | size: parts of size videos, in order. channel: one for each channel with at least size videos. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `keep` | boolean | no | default `true` | Copy the videos: the playlist stays whole. Otherwise they move, and by size the first part stays where it is. |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `size` | integer | yes | 1 to 5000 |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/tidy

Clean up a playlist

Takes out the kinds of videos you name. Pinned ones stay. Send it with preview first, then again with the plan's name.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`tidy_playlist`](mcp.md#tidy_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `days` | integer | no | 1 to 10000; default `365` | What counts as old. |
| `percent` | integer | no | 10 to 100; default `90` | What counts as watched. |
| `plan` | string | no | at most 64 characters | The plan's name from the preview. Without it, or once the plan would be another, nothing is done. |
| `preview` | boolean | no |  | Only answer the plan. Changes nothing. |
| `what` | array of string | yes |  | duplicates: second copies. gone: deleted or private videos. watched: seen at least percent. shorts: Shorts. old: added more than days ago. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/videos/add

Add videos to a playlist

Adds videos to a playlist on YouTube, in the order given.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`add_to_playlist`](mcp.md#add_to_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `top` | boolean | no |  | Put them at the top, below the pinned ones, rather than at the end. |
| `videos` | array of string | yes |  | Video ids. One that is in the playlist already is left out. |
| `where` | string | no | one of ``, `usual`, `top`, `end`, `sorted` | usual: where the app itself puts new videos, at the top of a managed playlist below the pinned ones, or else the end. sorted: where it belongs in the order the playlist is in (GET /api/videos/{video_id}/playlists says which), or as usual when it is in none. Empty: as top says. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/videos/move

Reorder a playlist's videos

Moves entries, kept together in their order, to another place in the playlist. YouTube allows it only in a playlist whose order is set to manual there.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`move_in_playlist`](mcp.md#move_in_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `after` | string | yes | at most 200 characters | The entry they go below. Empty is the top. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `entries` | array of string | yes |  | Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/videos/remove

Remove videos from a playlist

Takes entries out of a playlist on YouTube.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`remove_from_playlist`](mcp.md#remove_from_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `entries` | array of string | yes |  | Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

### POST /api/playlists/{playlist_id}/videos/send

Move or copy videos to another playlist

Puts entries in another playlist, or a new one. Each leaves this one only once it is in the other, and none does with keep.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`send_to_playlist`](mcp.md#send_to_playlist) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `entries` | array of string | yes |  | Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id. |
| `keep` | boolean | no |  | Copy them: they stay here too. |
| `new_title` | string | no | at most 150 characters | Make a new playlist with this title instead of naming one. |
| `to` | string | no | at most 200 characters | The other playlist's id or slug. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `edit` | [`Edit`](#edit) or null | yes |  | Null when nothing had to change, or for a preview. |
| `plan` | [`EditPlan`](#editplan) or null | no |  | For a preview. |

## Real titles

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/owner/titles`](#get-apiownertitles) | Settings for real titles | browser session only, the owner |
| POST | [`/api/owner/titles`](#post-apiownertitles) | Change the settings for real titles | browser session only, the owner |
| POST | [`/api/owner/titles/keys/{name}`](#post-apiownertitleskeysname) | Set a key for real titles | browser session only, the owner |
| POST | [`/api/owner/titles/keys/{name}/models`](#post-apiownertitleskeysnamemodels) | List an AI service's models | browser session only, the owner |
| POST | [`/api/owner/titles/keys/{name}/test`](#post-apiownertitleskeysnametest) | Test a key for real titles | browser session only, the owner |
| GET | [`/api/title-settings`](#get-apititle-settings) | Your settings for real titles | browser session or API key, anyone signed in |
| POST | [`/api/title-settings`](#post-apititle-settings) | Change your settings for real titles | browser session or API key, anyone signed in |
| POST | [`/api/title-settings/keys/{name}`](#post-apititle-settingskeysname) | Set your own key for real titles | browser session or API key, anyone signed in |
| POST | [`/api/title-settings/keys/{name}/models`](#post-apititle-settingskeysnamemodels) | List an AI service's models again | browser session or API key, anyone signed in |
| POST | [`/api/title-settings/keys/{name}/test`](#post-apititle-settingskeysnametest) | Test your own key for real titles | browser session or API key, anyone signed in |
| POST | [`/api/title-settings/playlists/{playlist}`](#post-apititle-settingsplaylistsplaylist) | Set real titles for a playlist | browser session or API key, anyone signed in |
| GET | [`/api/titles`](#get-apititles) | List real titles | browser session or API key, anyone signed in |
| GET | [`/api/titles/{video_id}`](#get-apititlesvideo_id) | Show a video's real title | browser session or API key, anyone signed in |
| POST | [`/api/titles/{video_id}`](#post-apititlesvideo_id) | Say what a video's title is | browser session or API key, anyone signed in |
| POST | [`/api/titles/{video_id}/find`](#post-apititlesvideo_idfind) | Look a video's title up again | browser session or API key, anyone signed in |

### GET /api/owner/titles

Settings for real titles

The AI services, film databases and other settings for finding real titles, for every instance. A person has them until they set their own. Keys are never shown.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 404, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `search_url` | string | yes |  |  |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  |  |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today. |

### POST /api/owner/titles

Change the settings for real titles

What is left out stays.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai_when` | string or null | no | one of `all`, `finished`, `off` |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `format` | string or null | no | one of `year`, `plain` |  |
| `instructions` | string or null | no | at most 4000 characters | Your own words for the AI. |
| `per_day` | integer or null | no | 0 to 5000 | The most AI lookups in a day. |
| `search_url` | string or null | no | at most 500 characters | The address of a WebScraper, for the AI to search the web with. |
| `service` | string or null | no | one of ``, `claude`, `openai`, `gemini`, `muse` |  |
| `steps` | integer or null | no | 2 to 20 | The most times the AI is asked for one video. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `search_url` | string | yes |  |  |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  |  |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today. |

### POST /api/owner/titles/keys/{name}

Set a key for real titles

It is stored encrypted and never shown again. With a key for an AI service its models are listed at once.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | one of `claude`, `openai`, `gemini`, `muse`, `tmdb`, `omdb`, `youtube`, `search` | claude, openai, gemini or muse; tmdb or omdb; youtube, for comments; search, for WebScraper. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `effort` | string or null | no | one of ``, `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | How hard it thinks. Empty: as the model usually does. |
| `key` | string or null | no |  | Empty forgets it. |
| `length` | integer or null | no | 0 to 64000 | The longest answer, in tokens, thinking included: 1000-64000. 0: by how hard it thinks. |
| `model` | string or null | no |  | The model to ask. Empty: the newest of the usual family. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `search_url` | string | yes |  |  |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  |  |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today. |

### POST /api/owner/titles/keys/{name}/models

List an AI service's models

Asks the service now. It happens every day by itself, and costs nothing.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | one of `claude`, `openai`, `gemini`, `muse` |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `search_url` | string | yes |  |  |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  |  |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today. |

### POST /api/owner/titles/keys/{name}/test

Test a key for real titles

Makes one small request with it. An AI service is asked one short question, with the model and settings that are set.

|  |  |
|---|---|
| Who may call | browser session only, the owner |
| Errors | 400, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | one of `claude`, `openai`, `gemini`, `muse`, `tmdb`, `omdb`, `youtube`, `search` |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Empty when it works. |

### GET /api/title-settings

Your settings for real titles

Your words for the AI, your own settings and keys, what you have from the owner, and which playlists show real titles for every video or for none. Keys are never shown.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_title_settings`](mcp.md#get_title_settings) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai` | boolean | yes |  | Whether an AI helps with what the free checks cannot tell. |
| `asks` | string | yes | one of ``, `claude`, `openai`, `gemini`, `muse` | The AI service that is asked for you. Empty: none. |
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `own` | array of string | yes |  | The settings you have set yourself. The rest are the owner's, and change with them. |
| `own_ai_key` | boolean | yes |  | Whether the AI is asked with your own key. Only then do your steps, daily limit and model settings count: with the owner's key, the owner's do. |
| `owners` | [`TitleSettings`](#titlesettings) | yes |  | As the owner has them. |
| `playlists` | array of [`PlaylistTitles`](#playlisttitles) | yes |  | Those that differ from the usual, films and TV. |
| `search_url` | string | yes |  | The address of your own WebScraper. |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  | As they are for you: your own, and the owner's for the rest. |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today with your own key. |

### POST /api/title-settings

Change your settings for real titles

What is left out stays. A setting you never set, or name in inherit, is the owner's. Your words are read with the owner's, when the AI looks up a video you have.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_title_settings`](mcp.md#set_title_settings) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai_when` | string or null | no | one of `all`, `finished`, `off` |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `format` | string or null | no | one of `year`, `plain` |  |
| `inherit` | array of string | no |  | Settings to take from the owner again. |
| `instructions` | string or null | no | at most 4000 characters | Your own words for the AI. |
| `per_day` | integer or null | no | 0 to 5000 | The most AI lookups in a day. |
| `service` | string or null | no | one of ``, `claude`, `openai`, `gemini`, `muse` |  |
| `steps` | integer or null | no | 2 to 20 | The most times the AI is asked for one video. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai` | boolean | yes |  | Whether an AI helps with what the free checks cannot tell. |
| `asks` | string | yes | one of ``, `claude`, `openai`, `gemini`, `muse` | The AI service that is asked for you. Empty: none. |
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `own` | array of string | yes |  | The settings you have set yourself. The rest are the owner's, and change with them. |
| `own_ai_key` | boolean | yes |  | Whether the AI is asked with your own key. Only then do your steps, daily limit and model settings count: with the owner's key, the owner's do. |
| `owners` | [`TitleSettings`](#titlesettings) | yes |  | As the owner has them. |
| `playlists` | array of [`PlaylistTitles`](#playlisttitles) | yes |  | Those that differ from the usual, films and TV. |
| `search_url` | string | yes |  | The address of your own WebScraper. |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  | As they are for you: your own, and the owner's for the rest. |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today with your own key. |

### POST /api/title-settings/keys/{name}

Set your own key for real titles

Used in place of the owner's, for videos you have. It is stored encrypted and never shown again. With a key for an AI service its models are listed at once.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Keys are entered in the app, by the person they belong to. |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | one of `claude`, `openai`, `gemini`, `muse`, `tmdb`, `omdb`, `youtube`, `search` | claude, openai, gemini or muse; tmdb or omdb; youtube, for comments; search, for WebScraper. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `effort` | string or null | no | one of ``, `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | How hard it thinks. Empty: as the model usually does. |
| `key` | string or null | no |  | Empty forgets it, and the owner's is used again. |
| `length` | integer or null | no | 0 to 64000 | The longest answer, in tokens, thinking included: 1000-64000. 0: by how hard it thinks. |
| `model` | string or null | no |  | The model to ask. Empty: the newest of the usual family. |
| `url` | string or null | no | at most 500 characters | For search: the address of your WebScraper. Another address forgets its key. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai` | boolean | yes |  | Whether an AI helps with what the free checks cannot tell. |
| `asks` | string | yes | one of ``, `claude`, `openai`, `gemini`, `muse` | The AI service that is asked for you. Empty: none. |
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `own` | array of string | yes |  | The settings you have set yourself. The rest are the owner's, and change with them. |
| `own_ai_key` | boolean | yes |  | Whether the AI is asked with your own key. Only then do your steps, daily limit and model settings count: with the owner's key, the owner's do. |
| `owners` | [`TitleSettings`](#titlesettings) | yes |  | As the owner has them. |
| `playlists` | array of [`PlaylistTitles`](#playlisttitles) | yes |  | Those that differ from the usual, films and TV. |
| `search_url` | string | yes |  | The address of your own WebScraper. |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  | As they are for you: your own, and the owner's for the rest. |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today with your own key. |

### POST /api/title-settings/keys/{name}/models

List an AI service's models again

Asks the service now, with your own key. It happens every day by itself, and costs nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`refresh_title_models`](mcp.md#refresh_title_models) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | one of `claude`, `openai`, `gemini`, `muse` |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai` | boolean | yes |  | Whether an AI helps with what the free checks cannot tell. |
| `asks` | string | yes | one of ``, `claude`, `openai`, `gemini`, `muse` | The AI service that is asked for you. Empty: none. |
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `own` | array of string | yes |  | The settings you have set yourself. The rest are the owner's, and change with them. |
| `own_ai_key` | boolean | yes |  | Whether the AI is asked with your own key. Only then do your steps, daily limit and model settings count: with the owner's key, the owner's do. |
| `owners` | [`TitleSettings`](#titlesettings) | yes |  | As the owner has them. |
| `playlists` | array of [`PlaylistTitles`](#playlisttitles) | yes |  | Those that differ from the usual, films and TV. |
| `search_url` | string | yes |  | The address of your own WebScraper. |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  | As they are for you: your own, and the owner's for the rest. |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today with your own key. |

### POST /api/title-settings/keys/{name}/test

Test your own key for real titles

Makes one small request with it. An AI service is asked one short question, with the model and settings that are set.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`test_title_key`](mcp.md#test_title_key) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `name` | path | string | yes | one of `claude`, `openai`, `gemini`, `muse`, `tmdb`, `omdb`, `youtube`, `search` |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Empty when it works. |

### POST /api/title-settings/playlists/{playlist}

Set real titles for a playlist

Whether a playlist shows real titles for its films and TV, for every video, or not at all.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_playlist_titles`](mcp.md#set_playlist_titles) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist` | path | string | yes | at most 100 characters | The id or address of one of your own playlists or of one on YouTube. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `mode` | string | yes | one of ``, `all`, `off` | Empty: films and TV. all: every video in it is looked up. off: YouTube's titles, but for one you typed. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai` | boolean | yes |  | Whether an AI helps with what the free checks cannot tell. |
| `asks` | string | yes | one of ``, `claude`, `openai`, `gemini`, `muse` | The AI service that is asked for you. Empty: none. |
| `instructions` | string | yes | at most 4000 characters | Your own words for the AI. |
| `keys` | array of [`TitleKey`](#titlekey) | yes |  |  |
| `own` | array of string | yes |  | The settings you have set yourself. The rest are the owner's, and change with them. |
| `own_ai_key` | boolean | yes |  | Whether the AI is asked with your own key. Only then do your steps, daily limit and model settings count: with the owner's key, the owner's do. |
| `owners` | [`TitleSettings`](#titlesettings) | yes |  | As the owner has them. |
| `playlists` | array of [`PlaylistTitles`](#playlisttitles) | yes |  | Those that differ from the usual, films and TV. |
| `search_url` | string | yes |  | The address of your own WebScraper. |
| `settings` | [`TitleSettings`](#titlesettings) | yes |  | As they are for you: your own, and the owner's for the rest. |
| `tokens_read` | integer | yes |  |  |
| `tokens_written` | integer | yes |  |  |
| `used_today` | integer | yes |  | AI lookups made today with your own key. |

### GET /api/titles

List real titles

The films and TV in your playlists by what the app found about their real titles: those to review, those shown under a real title, or those it found nothing for.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_titles`](mcp.md#list_titles) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | 1 to 1000; default `200` | Rows to return. Default 200. |
| `offset` | query | integer | no | at least 0 | Rows to skip: the next value of the previous page. |
| `show` | query | string | no | one of `review`, `changed`, `missing`; default `review` | review: found but not sure, for you to say. changed: shown under a real title, newest first. missing: nothing found. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `changed` | integer | yes |  |  |
| `missing` | integer | yes |  |  |
| `next` | integer or null | yes |  | Offset of the next page, or null on the last one. |
| `review` | integer | yes |  | How many wait for you to look at them. |
| `titles` | array of [`TitleRow`](#titlerow) | yes |  |  |
| `total` | integer | yes |  |  |
| `waiting` | integer | yes |  | How many were not looked up yet. |

### GET /api/titles/{video_id}

Show a video's real title

What the app found for one video, and why it thinks so.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_title`](mcp.md#get_title) |
| Errors | 400, 401, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Reply 200**: Success

[`TitleRow`](#titlerow).

### POST /api/titles/{video_id}

Say what a video's title is

Only for you, and nothing changes on YouTube. A typed title is looked up, so that it gets its official name, year and links; when no database has it, it stays as you typed it. The app never overwrites it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_title`](mcp.md#set_title) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `exact` | boolean | no |  | Keep the title just as it is typed, without looking it up. |
| `title` | string | no | at most 200 characters | For typed: the title, with the year or S1 E2 if you know it, or an IMDb link. |
| `use` | string | yes | one of `typed`, `found`, `youtube`, `app` | typed: the title sent. found: what the app found, though it was not sure. youtube: YouTube's title. app: leave it to the app again. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `choices` | array of [`TitleChoice`](#titlechoice) | yes |  | Set when several films have the typed name. Nothing was changed: send one's imdb_id as the title. |
| `title` | [`TitleRow`](#titlerow) | yes |  |  |

### POST /api/titles/{video_id}/find

Look a video's title up again

Takes every step again, with the AI if one is set up and today's lookups are not used up. It can take a minute. A title of your own stays in use.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`find_title`](mcp.md#find_title) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

[`TitleRow`](#titlerow).

## Today

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/suggestions`](#get-apisuggestions) | Today's suggestions | browser session or API key, anyone signed in |
| POST | [`/api/suggestions/answer`](#post-apisuggestionsanswer) | Answer a suggestion | browser session or API key, anyone signed in |
| POST | [`/api/suggestions/forget`](#post-apisuggestionsforget) | Take back a no | browser session or API key, anyone signed in |
| POST | [`/api/suggestions/homepage`](#post-apisuggestionshomepage) | Report the YouTube homepage | browser session or API key, anyone signed in |
| GET | [`/api/suggestions/trends`](#get-apisuggestionstrends) | What you tend to add | browser session or API key, anyone signed in |

### GET /api/suggestions

Today's suggestions

Videos you could add to a managed playlist or one of your own, from your YouTube homepage and your subscriptions, ranked by what you watch, and what the last refreshes changed. Answer each with POST /api/suggestions/answer (answer_suggestion over MCP).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_suggestions`](mcp.md#list_suggestions) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `history_fresh` | boolean | yes |  | The extension sent your history in the last two days. |
| `homepage` | array of [`Suggestion`](#suggestion) | yes |  | From your YouTube homepage, best first, without what you have watched, answered or have in a managed playlist. |
| `homepage_at` | string (date-time) or null | yes |  | When the extension last sent your homepage. Null if it never has. |
| `playlists` | array of [`SuggestionTarget`](#suggestiontarget) | yes |  |  |
| `runs` | array of [`RefreshRun`](#refreshrun) | yes |  | The latest changes to your managed playlists, newest first. |
| `uploads` | array of [`Suggestion`](#suggestion) | yes |  | New uploads from your subscriptions that no refresh has taken, best first. |

### POST /api/suggestions/answer

Answer a suggestion

Yes adds a suggested video right away: to a managed playlist on YouTube, below the pinned ones, or with list to one of your own playlists in the app. No hides it for good. Both teach the ranking what you like (GET /api/suggestions/trends).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`answer_suggestion`](mcp.md#answer_suggestion) |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | boolean | no |  | With yes: it was added to a playlist some other way, so only remember the answer. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `list` | string | no | at most 100 characters | Instead of playlist_id: one of the app's own playlists, by its id or address, from GET /api/lists (list_own_playlists over MCP). |
| `passed` | array of string | no |  | Suggestions the person saw above this one and left unanswered. They stay on offer, and count a little toward what is not added. Leave it out unless a person looked at them. |
| `playlist_id` | string | no | at most 64 characters | A managed playlist's id. Empty is your main one. |
| `video_id` | string | yes |  |  |
| `where` | string | no | one of ``, `top`, `end` | Where in the playlist it goes. Empty: where the app itself puts new videos. |
| `yes` | boolean | yes |  | Yes adds it to the playlist right away. No never offers it again. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | array of string | no |  | With list: the new item's id. |
| `left` | array of string | no |  | With list: the items of an earlier day that made room for it, as with POST /api/lists/{name}/items/add (add_to_own_playlist over MCP). |
| `ok` | boolean | yes |  |  |

### POST /api/suggestions/forget

Take back a no

Forgets your answer to a suggestion, so it can be offered again. A video you said yes to stays in its playlist.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`forget_answer`](mcp.md#forget_answer) |
| Errors | 400, 401, 403, 404, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/suggestions/homepage

Report the YouTube homepage

What the browser extension read from your YouTube homepage. It is kept for you alone, and one you do not answer is forgotten a week after it was last there.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Sent by the browser extension, from a page only it can read. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `videos` | array of object | yes |  | At most 200, in the order of the page. |
| `videos[].channel` | string | no | at most 300 characters | The channel's name. |
| `videos[].channel_id` | string | no |  |  |
| `videos[].duration` | integer | no | 0 to 10000000 | Seconds. 0 when the page does not say. |
| `videos[].title` | string | no | at most 300 characters |  |
| `videos[].video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `new` | integer | yes |  | How many were not seen there before. |
| `ok` | boolean | yes |  |  |

### GET /api/suggestions/trends

What you tend to add

Leanings learned from the videos you added to your managed playlists and those you did not. They are trends, not rules: use them to inform a judgment, never to rule a video in or out. In the app they only move suggestions up or down a little, and they fade with time.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_trends`](mcp.md#list_trends) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | integer | yes |  | Videos learned from that you added: a yes, or put in by hand. |
| `not_added` | integer | yes |  | Videos learned from that you did not add. |
| `trends` | array of [`Trend`](#trend) | yes |  | The clearest first, at most 20. Empty until there is enough to go by. |

## Watch progress

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/extension.zip`](#get-apiextensionzip) | The browser extension | browser session or API key, anyone signed in |
| POST | [`/api/places`](#post-apiplaces) | Report what the player played | browser session or API key, anyone signed in |
| GET | [`/api/places/{video_id}`](#get-apiplacesvideo_id) | Where you are in a video | browser session or API key, anyone signed in |
| GET | [`/api/player`](#get-apiplayer) | Show your player settings | browser session or API key, anyone signed in |
| POST | [`/api/player`](#post-apiplayer) | Change your player settings | browser session or API key, anyone signed in |
| GET | [`/api/stable-volume.user.js`](#get-apistable-volumeuserjs) | The sound script for Safari | anyone |
| POST | [`/api/volumes`](#post-apivolumes) | Set the sound and captions of many videos | browser session or API key, anyone signed in |
| POST | [`/api/volumes/{video_id}`](#post-apivolumesvideo_id) | Set the sound and captions of a video | browser session or API key, anyone signed in |
| GET | [`/api/watched`](#get-apiwatched) | Watch time in all | browser session or API key, anyone signed in |
| POST | [`/api/watched`](#post-apiwatched) | Report what was watched | browser session or API key, anyone signed in |
| POST | [`/api/watched/clear`](#post-apiwatchedclear) | Delete the watch history and progress | browser session or API key, anyone signed in |
| POST | [`/api/watched/history`](#post-apiwatchedhistory) | Report the YouTube history page | browser session or API key, anyone signed in |
| POST | [`/api/watched/takeout`](#post-apiwatchedtakeout) | Import a Takeout watch history | browser session or API key, anyone signed in |

### GET /api/extension.zip

The browser extension

The extension that records watch progress, for Chrome, Edge and other Chromium browsers.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: A browser extension, for a person to install. |
| Errors | 401, 404, 429, 503 |

**Reply 200**: Success

Text, as `application/zip`.

### POST /api/places

Report what the player played

What the app's own player sends while it plays. Each report holds its whole playing so far, so sending one twice counts once. It fills in the watch progress and the history too.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Sent by the app's player while it plays. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `reports` | array of object | yes |  | At most 50. |
| `reports[].channel` | string | no | at most 300 characters | The channel's name. |
| `reports[].day` | string | no |  | The day it was watched, where the person was, as 2026-12-31. |
| `reports[].device` | string | no | at most 40 characters |  |
| `reports[].duration` | number | yes | 0 to 10000000 | The video's length. 0 for a live stream. |
| `reports[].over` | boolean | no |  | Whether that playlist is over with this video. |
| `reports[].playlist` | string | no | at most 200 characters | What it plays in: the id of one of your own playlists or schedules, or the id or address of one of your YouTube playlists. Empty: on its own. Notifications of a playlist that starts or stops come from it. |
| `reports[].run` | string | yes |  | A random name for this playing. Sending the same one again replaces what it said before. |
| `reports[].seconds` | number | yes | 0 to 10000000 | Seconds of the video played in this playing, repeats included. |
| `reports[].stopped` | boolean | no |  | Whether it is paused, over or left, so open screens show it now and not only when it is. |
| `reports[].stretches` | array of object | yes |  |  |
| `reports[].stretches[].at` | number | yes | 0 to 100000000000 | When it began, in Unix seconds. |
| `reports[].stretches[].end` | number | yes | 0 to 10000000 |  |
| `reports[].stretches[].meant` | boolean | no |  | Whether a button chose this place, so it is no slip of the finger. |
| `reports[].stretches[].n` | integer | yes | 0 to 100000 | Its number in this playing. |
| `reports[].stretches[].start` | number | yes | 0 to 10000000 |  |
| `reports[].stretches[].until` | number | yes | 0 to 100000000000 | When it last played, in Unix seconds. |
| `reports[].title` | string | no | at most 300 characters |  |
| `reports[].video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/places/{video_id}

Where you are in a video

Where to open a video, and the places it was left at. An accidental jump does not move the spot: it stays until the new place has played for 20 seconds.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_place`](mcp.md#get_place) |
| Errors | 400, 401, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `captions` | string | yes | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `duration` | number | yes |  | 0 when it is not known. |
| `effect` | string | yes | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `finished` | boolean | yes |  |  |
| `guessed` | boolean | yes |  | Whether spot comes from your YouTube history page, because the video was never played here. |
| `spot` | number | yes |  | Where to open the video, in seconds. 0 when it was finished or never played. |
| `trail` | array of object | yes |  | The last places it was left at, newest first. |
| `trail[].at` | number | yes |  | Seconds into the video. |
| `trail[].device` | string | yes |  | The kind of device, such as iPad. |
| `trail[].left_at` | string (date-time) | yes |  |  |
| `video_id` | string | yes |  |  |
| `volume` | integer | yes |  | How loud to play it, in percent of the device's volume. 100 when volume_set is false. |
| `volume_set` | boolean | yes |  | Whether that volume is this video's own. If not, the playlist that plays or the person's player settings can say another. |

### GET /api/player

Show your player settings

How the player behaves for you, on all your devices. A playlist of your own can have other settings, and a video its own volume, captions and sound: those come first.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`get_player_settings`](mcp.md#get_player_settings) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `player` | [`PlayerSettings`](#playersettings) | yes |  |  |

### POST /api/player

Change your player settings

For everything you play, on all your devices. What is left out stays as it was. Captions that are off are kept off in every video, also where YouTube turns them on by itself. One playlist's own settings are changed with POST /api/lists/{name}/edit (edit_own_playlist over MCP).

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_player_settings`](mcp.md#set_player_settings) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `buttons` | string or null | no | one of ``, `over`, `fold`, `always` | over: on top of the video, gone a few seconds after the last touch. fold: under the video, folded into a strip meanwhile. always: under the video. Empty: as usual, which is over. |
| `captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `censor` | string or null | no | one of ``, `on`, `off` | Whether bad words are censored in everything you play, and looked for ahead of time in your playlists. A video, a playlist or a channel can say otherwise. Empty: as usual, which is off. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `design` | string or null | no | one of ``, `calm`, `bar`, `big` | How the buttons over the video look. calm: five round ones in the middle. bar: all in one bar at the foot. big: large ones with words. Empty: as usual, which is calm. |
| `effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `fullscreen` | string or null | no | one of ``, `on`, `off` | Whether playing goes to fullscreen, where the browser can. Empty: as usual, which is on. |
| `history` | string or null | no | one of ``, `on`, `off` | off: videos play signed out of YouTube, so its watch history does not get them. The app's own history and places are kept either way. Empty: as usual, which is on. |
| `notices` | string or null | no | one of ``, `on`, `off` | Whether you are told on your phone when a playlist starts, stops or finishes, once a service is set up (GET /api/notices). Empty: as usual, which is on. |
| `together` | string or null | no | one of ``, `on`, `off` | Whether your devices that have the same playlist open play in step. A device where it was switched on or off in the player keeps its own choice. Empty: as usual, which is on. |
| `volume` | string or null | no |  | How loud videos play, in percent of the device's volume, as text: 0 to 100. Empty: as usual, which is 100. A video's own volume comes first. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `player` | [`PlayerSettings`](#playersettings) | yes |  |  |

### GET /api/stable-volume.user.js

The sound script for Safari

The part of the extension that switches Stable volume and Voice boost, as a userscript for Safari on iPad. It needs no sign-in, since the app that installs it has none, and holds nothing of anyone's.

|  |  |
|---|---|
| Who may call | anyone |
| Errors | 404, 429, 503 |

**Reply 200**: Success

Text, as `text/javascript`.

### POST /api/volumes

Set the sound and captions of many videos

Like POST /api/volumes/{video_id} (set_video_volume over MCP), for up to 5,000 videos at once: all of them change, or none. What is left out stays as it was.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_videos_sound`](mcp.md#set_videos_sound) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `each` | array of object | no |  | Videos that each get their own, such as the before of an earlier call to undo it. |
| `each[].captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `each[].effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `each[].video_id` | string | yes |  |  |
| `each[].volume` | integer or null | no | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |
| `effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `videos` | array of string | no |  | The videos that all get the volume, effect and captions given here. |
| `volume` | integer or null | no | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `before` | array of [`SoundBefore`](#soundbefore) | yes |  | What each video was set to. Send it back as each to undo this. |

### POST /api/volumes/{video_id}

Set the sound and captions of a video

Kept for this video, on all your devices. It lowers the video below the device's own volume, which no web page can change. An iPhone does not let a page change a YouTube video's volume, so there the player says to turn it down. What is left out stays as it was.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`set_video_volume`](mcp.md#set_video_volume) |
| Errors | 400, 401, 403, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  | The video's id. |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `captions` | string or null | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `effect` | string or null | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `volume` | integer or null | no | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/watched

Watch time in all

How many videos you have watched some of and for how long, since the browser extension was connected. Each video's own progress is in list_videos and get_playlist.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`watch_time`](mcp.md#watch_time) |
| Errors | 401, 429, 503 |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `estimated` | integer | yes |  | How many more are known only from your YouTube history page. |
| `history_complete_to` | string | yes |  | The history has every day before this one, as 2026-12-31. Empty when that is not known. |
| `history_days` | integer | yes |  | How many days are in the watch history. |
| `last_at` | string (date-time) or null | yes |  | When the extension last reported. |
| `seconds` | integer | yes |  | Seconds of video played in all, repeats included. |
| `videos` | integer | yes |  | How many videos the extension has seen you play. |

### POST /api/watched

Report what was watched

What the browser extension sends while a video plays. Each report holds its whole playing so far, so sending one twice counts once.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Sent by the browser extension while a video plays. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `reports` | array of object | yes |  | At most 50. |
| `reports[].at` | integer | no | 0 to 100000000000 | When the playing began, in Unix seconds. With day, it puts the playing in the history. |
| `reports[].day` | string | no |  | The day it was watched, where the person was, as 2026-12-31. |
| `reports[].duration` | number | yes | 0 to 10000000 | The video's length. 0 for a live stream. |
| `reports[].parts` | array of array of any | yes |  | The parts played, as [start, end] in seconds. |
| `reports[].run` | string | yes |  | A random name for this playing. Sending the same one again replaces what it said before. |
| `reports[].seconds` | number | yes | 0 to 10000000 | Seconds of the video played in this playing, repeats included. |
| `reports[].title` | string | no | at most 300 characters |  |
| `reports[].video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/watched/clear

Delete the watch history and progress

Deletes your whole history in this app and the progress of every video you have watched, with your place in it. It cannot be undone. Nothing on YouTube changes, so a connected browser extension brings back what is still on your YouTube history page.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`clear_watch_time`](mcp.md#clear_watch_time) |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/watched/history

Report the YouTube history page

What the browser extension read from your YouTube history page. Each day is joined with what is known of it, and nothing is removed. How far each video got is kept as an estimate, beside what was measured and never instead of it.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: Sent by the browser extension, from a page only it can read. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `complete_to` | string | no |  | Sent once the whole history before this day has been sent, as 2026-12-31. Reading can stop here next time. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `videos` | array of object | yes |  | At most 500, in the order of the page: newest first. One without a day only counts as progress. |
| `videos[].channel` | string | no | at most 300 characters | The channel's name. |
| `videos[].channel_id` | string | no |  |  |
| `videos[].day` | string | no |  | The day it was watched, where the person was, as 2026-12-31. |
| `videos[].duration` | integer | no | 0 to 10000000 | Seconds. 0 when the page does not say. |
| `videos[].kind` | string | no | one of ``, `video`, `short` |  |
| `videos[].percent` | integer | no | 0 to 100 | How far into the video they were when they stopped. 0 when the page does not say. |
| `videos[].title` | string | no | at most 300 characters |  |
| `videos[].video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `changed` | integer | yes |  | How many videos got further than was known. |
| `days` | integer | yes |  | How many days of the history changed. |
| `ok` | boolean | yes |  |  |

### POST /api/watched/takeout

Import a Takeout watch history

The watch history from a Google Takeout file, in pieces, with the time of every playing. Each day is joined with what is known of it, nothing is removed, and sending the same file twice changes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: A whole watch history, read from a file by the History screen. |
| Errors | 400, 401, 403, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `complete_to` | string | no |  | Sent once the whole history before this day has been sent, as 2026-12-31. Reading can stop here next time. |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `playings` | array of object | yes |  | At most 1,000, in any order. Keep a day in one request when it fits. |
| `playings[].at` | integer | yes | 1 to 100000000000 | When it was watched, in Unix seconds. |
| `playings[].channel` | string | no | at most 300 characters | The channel's name. |
| `playings[].channel_id` | string | no |  |  |
| `playings[].day` | string | yes |  | The day it was watched, where the person was, as 2026-12-31. |
| `playings[].title` | string | no | at most 300 characters |  |
| `playings[].video_id` | string | yes |  |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer | yes |  | How many days of the history changed. |
| `ok` | boolean | yes |  |  |

## Your channel

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/channel/comments`](#get-apichannelcomments) | List comments on your channel | browser session or API key, anyone signed in |
| POST | [`/api/channel/comments/moderate`](#post-apichannelcommentsmoderate) | Publish, reject or delete a comment | browser session only, anyone signed in |
| POST | [`/api/channel/comments/reply`](#post-apichannelcommentsreply) | Reply to a comment | browser session only, anyone signed in |
| GET | [`/api/channel/uploads`](#get-apichanneluploads) | List your uploads | browser session or API key, anyone signed in |
| POST | [`/api/channel/uploads`](#post-apichanneluploads) | Start uploading a video | browser session only, anyone signed in |
| POST | [`/api/channel/uploads/{video_id}/edit`](#post-apichanneluploadsvideo_idedit) | Edit an upload | browser session only, anyone signed in |
| POST | [`/api/channel/uploads/{video_id}/thumbnail`](#post-apichanneluploadsvideo_idthumbnail) | Set an upload's thumbnail | browser session only, anyone signed in |
| POST | [`/api/playlists/{playlist_id}/cover`](#post-apiplaylistsplaylist_idcover) | Set a playlist's cover | browser session only, anyone signed in |

### GET /api/channel/comments

List comments on your channel

Comments on all your videos, newest first, 50 a page, read from YouTube now. You have to have allowed comments when connecting.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_comments`](mcp.md#list_comments) |
| Errors | 400, 401, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `held` | query | boolean | no |  | Only those held for you to look at. |
| `q` | query | string | no | at most 200 characters | Only those with these words. |
| `page` | query | string | no | at most 500 characters | The next of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | string or null | yes |  | Send as page for more, or null. |
| `threads` | array of [`CommentThread`](#commentthread) | yes |  |  |

### POST /api/channel/comments/moderate

Publish, reject or delete a comment

Lets a held comment through, hides one, or deletes one you wrote. YouTube cannot take back a reject or a delete. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `comment_id` | string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `do` | string | yes | one of `publish`, `reject`, `delete` | publish one that was held; reject hides one for good, with its replies; delete one of your own. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/channel/comments/reply

Reply to a comment

Answers a comment on YouTube, in public, as your channel. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `comment_id` | string | yes |  |  |
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `text` | string | yes | 1 to 10000 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### GET /api/channel/uploads

List your uploads

The videos on your own channel, newest first, 50 a page, read from YouTube now.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | [`list_uploads`](mcp.md#list_uploads) |
| Errors | 400, 401, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `page` | query | string | no | at most 500 characters | The next of the previous page. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `next` | string or null | yes |  | Send as page for more, or null. |
| `uploads` | array of [`Upload`](#upload) | yes |  |  |

### POST /api/channel/uploads

Start uploading a video

Opens an upload to your channel. The file goes from the browser straight to Google. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 409, 429, 503 |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `description` | string | no | at most 5000 characters |  |
| `made_for_kids` | boolean | yes |  | Whether it is made for children, which YouTube needs to know. |
| `notify` | boolean | no |  | Tell your subscribers, for a public video. |
| `privacy` | string | no | one of `public`, `unlisted`, `private`; default `private` |  |
| `size` | integer | yes | 1 to 274877906944 | The file's size in bytes. |
| `tags` | array of string | no |  |  |
| `title` | string | yes | 1 to 100 characters |  |
| `type` | string | yes | at most 100 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `url` | string | yes |  | Google's address for this one upload. PUT the file there, with its content type. |

### POST /api/channel/uploads/{video_id}/edit

Edit an upload

Changes the title, description, tags or privacy of a video on your channel. What is not sent stays. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `description` | string or null | no | at most 5000 characters |  |
| `privacy` | string or null | no | one of `public`, `unlisted`, `private` |  |
| `tags` | array of string or null | no |  |  |
| `title` | string or null | no | 1 to 100 characters |  |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/channel/uploads/{video_id}/thumbnail

Set an upload's thumbnail

Sets the picture of a video on your channel. YouTube allows it once the channel's phone number is verified. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `video_id` | path | string | yes |  |  |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `image` | string | yes | 8 to 1000000 characters | A JPEG or PNG file in base64. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

### POST /api/playlists/{playlist_id}/cover

Set a playlist's cover

Sets a playlist's own picture on YouTube, a square one. Needs a browser session.

|  |  |
|---|---|
| Who may call | browser session only, anyone signed in |
| Errors | 400, 401, 403, 404, 409, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `playlist_id` | path | string | yes |  | The playlist's id or slug, from GET /api/playlists (list_playlists over MCP). |

**Request body**

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `csrf_token` | string | no |  | From GET /api/me. Browser sessions only. |
| `image` | string | yes | 8 to 1000000 characters | A JPEG or PNG file in base64. |

**Reply 200**: Success

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

## Your data

| Method | Path | Summary | Who may call |
|---|---|---|---|
| GET | [`/api/account/export`](#get-apiaccountexport) | Export your data | browser session or API key, anyone signed in |
| POST | [`/api/account/import`](#post-apiaccountimport) | Import your data from an export | browser session or API key, anyone signed in |

### GET /api/account/export

Export your data

Everything you keep in the app, as one file: your watch history, how far you got in each video, your playlists and subscriptions as last synced, your themes, shortcuts and files. POST /api/account/import reads it back, here or on another copy of this app. Your sign-ins, keys and links are never in it. It holds your data in the clear, so keep it somewhere safe.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: the export is a binary stream |
| Errors | 401, 429, 503 |

**Reply 200**: The bundle: a gzip'd tar of manifest.json, files/<file id> and parts/<part>.jsonl

Raw bytes, as `application/x-transfer+gzip`.

### POST /api/account/import

Import your data from an export

The body is a file from GET /api/account/export, sent as it is; it is capped at transfer.max_bytes. Your history and watch progress are joined with what you have, and nothing is removed, so the same file read twice changes nothing. Playlists, subscriptions, themes and shortcuts arrive only when you have none of your own; files arrive as new ones. All of it or none. 400 bad_bundle for a file that is not one; 409 for one another app made. dry_run=true writes nothing.

|  |  |
|---|---|
| Who may call | browser session or API key, anyone signed in |
| MCP tool | None, HTTP only: the import is a binary stream |
| Errors | 400, 401, 403, 409, 413, 429, 503 |

**Parameters**

| Name | In | Type | Required | Limits | Description |
|---|---|---|---|---|---|
| `dry_run` | query | string | no |  | true reads the whole file and says what would be imported, and writes nothing; false (the default) imports it. |
| `X-CSRF-Token` | header | string | no |  | From GET /api/me. Browser sessions only. |

**Request body**

Raw bytes, as `application/x-transfer+gzip`.

**Reply 200**: Success

[`ImportOwnReply`](#importownreply).

## Schemas

The shapes the routes above refer to by name.

### APIKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `agent_key` | boolean | yes |  | A short-lived key another key made for itself (POST /api/keys/self/mint), usually an agent on MCP. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | no |  | The admin who made this key for its owner. Absent if the owner made it. |
| `created_by_name` | string | no |  |  |
| `display_name` | string | no |  | The key's owner. On the admin list only. |
| `expired` | boolean | yes |  |  |
| `expires_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_used_at` | string (date-time) | no |  |  |
| `live` | boolean | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. Only the owner, or an instance admin on their own key, switches it on. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `minted_by_key` | string | yes |  | The key that made this one, or empty. Revoking that key revokes this one. |
| `name` | string | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `revoked_at` | string (date-time) | no |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |
| `user_id` | integer | yes |  |  |

### AgentKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `agent_key` | boolean | yes |  | A short-lived key another key made for itself (POST /api/keys/self/mint), usually an agent on MCP. |
| `api_doc_url` | string | no |  | The API reference as Markdown; read it with the same Authorization header. |
| `base_url` | string | yes |  | This server's address. Every route in the API reference is under it. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | no |  | The admin who made this key for its owner. Absent if the owner made it. |
| `created_by_name` | string | no |  |  |
| `credential` | string | yes |  | Shown in this response only, and never recoverable. |
| `display_name` | string | no |  | The key's owner. On the admin list only. |
| `expired` | boolean | yes |  |  |
| `expires_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_used_at` | string (date-time) | no |  |  |
| `live` | boolean | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. Only the owner, or an instance admin on their own key, switches it on. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `minted_by_key` | string | yes |  | The key that made this one, or empty. Revoking that key revokes this one. |
| `name` | string | yes |  |  |
| `revoke_url` | string | yes |  | POST here with the new key, body {}, to revoke it when the job is done. |
| `revoked` | boolean | yes |  |  |
| `revoked_at` | string (date-time) | no |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |
| `usage` | string | yes |  |  |
| `user_id` | integer | yes |  |  |

### BulkReply

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `done` | integer | yes |  | How many items worked. |
| `failed` | integer | yes |  | How many did not. |
| `results` | array of [`BulkResult`](#bulkresult) | yes |  | One per item, in the order they were sent. |

### BulkResult

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | no |  | When it failed: the route's words for why. |
| `index` | integer | yes |  | The item's place in items, from 0. |
| `ok` | boolean | yes |  |  |
| `reply` | object | no |  | When it worked: the route's own reply, if it has one. |
| `request_id` | string | no |  | On a 5xx: the reference that finds this failure in the log. |
| `status` | integer | no |  | When it failed: the status the route would have answered. |

### CensorBefore

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | string | yes | one of ``, `on`, `off` | Empty: as the playlist, the channel or your player settings say. |
| `sound` | string | yes | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `video_id` | string | yes |  |  |

### CensorGroup

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `on` | boolean | yes |  |  |
| `usual` | boolean | yes |  | Whether it is on when you do not say otherwise. |

### CensorState

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `on` | boolean | yes |  | Whether this video is censored for you. |
| `percent` | integer | yes |  | How much of it was listened to. |
| `status` | string | yes | one of `none`, `waiting`, `listening`, `done`, `failed` | none: nobody asked for it yet. waiting: others are before it. |
| `video_id` | string | yes |  |  |
| `why` | string | yes |  | Why it failed: age, private, gone, live, long, blocked, download or error. |

### CensorWord

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `group` | string | yes |  |  |
| `usual` | string | yes |  | What is said instead when you do not say otherwise. |
| `words` | string | yes |  |  |

### ChannelCount

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel` | string | yes |  |  |
| `channel_id` | string | yes |  |  |
| `plays` | integer | yes |  |  |
| `seconds` | integer | yes |  |  |
| `videos` | integer | yes |  |  |

### Comment

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | string | yes |  |  |
| `author` | string | yes |  |  |
| `id` | string | yes |  |  |
| `likes` | integer | yes |  |  |
| `mine` | boolean | yes |  |  |
| `picture` | string | yes |  |  |
| `text` | string | yes |  |  |

### CommentThread

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `can_reply` | boolean | yes |  |  |
| `comment` | [`Comment`](#comment) | yes |  |  |
| `replies` | array of [`Comment`](#comment) | yes |  | Some of them, oldest first: YouTube sends only the first few. |
| `reply_count` | integer | yes |  |  |
| `video_id` | string | yes |  |  |

### ConnectedChannel

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `comments` | boolean | yes |  | Whether you let the app read and answer comments on your channel. |
| `connected_at` | string (date-time) or null | yes |  |  |
| `status` | string | yes | one of `ok`, `revoked` | revoked: Google stopped accepting the sign-in, so it has to be connected again. |
| `sync_error` | string | yes |  |  |
| `synced_at` | string (date-time) or null | yes |  |  |
| `syncing` | boolean | yes |  |  |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |

### Cut

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clean` | boolean | yes |  | You said this is no bad word, so it is played. |
| `end` | integer | yes |  |  |
| `group` | string | yes |  |  |
| `instead` | string | yes |  | What the voice says there. Empty: nothing, it is silent. |
| `said` | string | yes |  | What was heard. Empty where YouTube's captions hide a word that was not made out. |
| `start` | integer | yes |  |  |

### Edit

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `about` | string | yes |  |  |
| `at` | string (date-time) | yes |  |  |
| `can_undo` | boolean | yes |  |  |
| `changes` | array of object | yes |  | The first 200, in order. |
| `changes[].do` | string | yes | one of `create`, `update`, `delete`, `add`, `remove`, `move`, `subscribe`, `unsubscribe`, `rate` |  |
| `changes[].error` | string | yes |  | Why it was refused or skipped. |
| `changes[].playlist` | string | yes |  | The title of the playlist it is in. |
| `changes[].state` | string | yes | one of ``, `sent`, `made`, `same`, `refused`, `skipped` | Empty: still to do. same: nothing had to change. skipped: it was stopped, or an earlier change it depends on was not made. |
| `changes[].title` | string | yes |  | The video, playlist or channel it is about. |
| `changes[].video_id` | string | yes |  |  |
| `changes[].why` | string | yes |  | For tidying: duplicates, gone, watched, shorts or old. |
| `error` | string | yes |  | What it waits for, or why it stopped. |
| `id` | string | yes |  |  |
| `kind` | string | yes | one of `create`, `edit`, `delete`, `add`, `remove`, `move`, `send`, `copy`, `tidy`, `sort`, `split`, `merge`, `subscribe`, `unsubscribe`, `rate`, `undo`, `sync` |  |
| `left` | integer | yes |  |  |
| `made` | integer | yes |  |  |
| `refused` | integer | yes |  |  |
| `retry_at` | string (date-time) or null | yes |  |  |
| `state` | string | yes | one of `waiting`, `done`, `stopped` | waiting: being made, or going on at retry_at. |
| `stopping` | boolean | yes |  |  |
| `total` | integer | yes |  |  |
| `undo_of` | string | yes |  |  |
| `undone_by` | string | yes |  | The edit that undoes this one. Empty when nobody asked for that. |

### EditPlan

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `changes` | array of object | yes |  | The first 200, in order. |
| `changes[].do` | string | yes | one of `create`, `update`, `delete`, `add`, `remove`, `move`, `subscribe`, `unsubscribe`, `rate` |  |
| `changes[].error` | string | yes |  | Why it was refused or skipped. |
| `changes[].playlist` | string | yes |  | The title of the playlist it is in. |
| `changes[].state` | string | yes | one of ``, `sent`, `made`, `same`, `refused`, `skipped` | Empty: still to do. same: nothing had to change. skipped: it was stopped, or an earlier change it depends on was not made. |
| `changes[].title` | string | yes |  | The video, playlist or channel it is about. |
| `changes[].video_id` | string | yes |  |  |
| `changes[].why` | string | yes |  | For tidying: duplicates, gone, watched, shorts or old. |
| `name` | string | yes |  | Send this back as plan to carry it out. |
| `total` | integer | yes |  |  |
| `units` | integer | yes |  | What it costs of the daily YouTube allowance. |
| `units_left` | integer | yes |  | What you can still spend today. What does not fit is made on the next days. |

### Error

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | no | one of `not_authenticated`, `not_admin`, `view_only`, `session_only`, `owner_required`, `owner_protected`, `key_minting_off`, `service_account`, `not_found`, `invalid`, `conflict`, `rate_limited`, `forbidden`, `bad_bundle`, `format_unsupported`, `app_mismatch`, `unknown_part`, `too_large`, `maintenance` | On a 4xx: why, for a program to branch on (error is for a person). The list is closed. |
| `error` | string | yes |  |  |
| `field` | string | no |  | On a 400 about one field: its name. |
| `request_id` | string | no |  | On a 5xx: the reference that finds this failure in the log. |

### File

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `chunks` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `received` | integer | yes |  |  |
| `size` | integer | yes |  |  |
| `state` | string | yes | one of `uploading`, `ready` |  |
| `type` | string | yes |  |  |

### Found

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `channel_title` | string | yes |  |  |
| `duration` | integer or null | no |  | Seconds, for a video. |
| `id` | string | yes |  |  |
| `kind` | string | yes | one of `video`, `channel`, `playlist` |  |
| `live` | boolean | no |  | On now, or still to start. |
| `published_at` | string | yes |  |  |
| `subscribed` | boolean | no |  | Whether you subscribe to the channel it is, or is from. |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |
| `views` | integer or null | no |  |  |

### HistoryEntry

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `day` | string | yes |  | As 2026-12-31, where you were. |
| `plays` | array of string (date-time) | yes |  | Each time you started it that day, earliest first. Empty when only the day is known: the times come from a Google Takeout file, or from playing it in a browser with the extension. |
| `video` | [`Video`](#video) | yes |  |  |

### HistoryVideo

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer | yes |  | How many days you watched it on. |
| `first` | string | yes |  | When you first played it: a time, or a day as 2026-12-31 when only the day is known. |
| `last` | string | yes |  | When you last played it, the same way. |
| `measured` | boolean | yes |  |  |
| `plays` | integer | yes |  | How many times you played it. A day with no known times counts once. |
| `video` | [`Video`](#video) | yes |  |  |
| `watch_seconds` | integer | yes |  | Time spent on it over all playings: measured by the browser extension when measured is true, otherwise each playing counted to its estimate, or whole. |

### HistoryVideoDetail

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer | yes |  | How many days you watched it on. |
| `first` | string | yes |  | When you first played it: a time, or a day as 2026-12-31 when only the day is known. |
| `last` | string | yes |  | When you last played it, the same way. |
| `measured` | boolean | yes |  |  |
| `months` | array of [`MonthCount`](#monthcount) | yes |  | Playings per month, every month from the first to the last. |
| `playings` | array of [`Playing`](#playing) | yes |  | Every playing in the history, newest first. |
| `plays` | integer | yes |  | How many times you played it. A day with no known times counts once. |
| `video` | [`Video`](#video) | yes |  |  |
| `watch_seconds` | integer | yes |  | Time spent on it over all playings: measured by the browser extension when measured is true, otherwise each playing counted to its estimate, or whole. |

### IPNames

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `names` | array of object | yes |  |  |
| `names[].created_at` | string (date-time) | yes |  |  |
| `names[].name` | string | yes |  |  |
| `names[].target` | string | yes |  |  |

### ImportOwnReply

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `dry_run` | boolean | yes |  |  |
| `exported_by` | string | yes |  | The name of the account the file was exported from. |
| `not_transferred` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  | What a file never carries, and why. |
| `parts` | array of [`TransferPart`](#transferpart) | yes |  | What each part imported. For history, imported counts days that gained something and skipped days that had it all; for watched, videos. |

### Instance

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accounts` | integer or null | yes |  | Accounts in the instance, its owner seat left out. null when it is not active. |
| `archived_at` | string (date-time) or null | yes |  |  |
| `auth_overrides` | object | yes |  |  |
| `auth_overrides.api_keys_off` | boolean | no |  |  |
| `auth_overrides.invite_links_off` | boolean | no |  |  |
| `auth_overrides.passwords_off` | boolean | no |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `iid` | string | yes |  |  |
| `limits` | object | yes |  |  |
| `limits.max_accounts` | integer | yes | at least 0 | Accounts allowed. 0 uses the server's default. |
| `limits.requests_per_minute` | integer | yes | at least 0 | Requests per minute. 0 uses the server's default. |
| `limits.storage_bytes` | integer | yes | at least 0 | File bytes allowed. 0 uses the server's default. |
| `name` | string | yes |  |  |
| `status` | string | yes |  |  |

### InviteLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_by` | integer | yes |  |  |
| `created_by_name` | string | no |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `label` | string | yes |  |  |
| `live` | boolean | yes |  |  |
| `max_uses` | integer | yes |  |  |
| `remaining` | integer | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `role` | string | yes | one of `user`, `viewer` | The role each person who joins gets. |
| `used` | integer | yes |  |  |

### Job

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `interrupted` | boolean | yes |  |  |
| `interval_seconds` | integer | yes |  |  |
| `last_error` | string | no |  |  |
| `last_finished` | string (date-time) | no |  |  |
| `last_note` | string | no |  |  |
| `last_ok` | boolean or null | no |  |  |
| `last_started` | string (date-time) | no |  |  |
| `name` | string | yes |  |  |
| `next_due` | string (date-time) | yes |  |  |
| `running` | boolean | yes |  |  |
| `runs` | integer | yes |  |  |

### Joined

One of these:

1. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `ok` | boolean | yes |  |  |

2. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `challenge` | string | yes |  |  |
| `two_factor` | boolean | yes |  |  |

### LearnedKind

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `again` | integer | yes |  | How many in a hundred are watched again on another day. |
| `channels` | array of [`MixChannel`](#mixchannel) | yes |  |  |
| `finishes` | integer | yes |  |  |
| `kind` | string | yes | one of `music`, `vlog`, `podcast`, `asmr`, `tv`, `movie`, `learning`, `other` |  |
| `plays` | integer | yes |  |  |
| `share` | integer | yes |  | Its part of what is watched, in percent. |

### LogDay

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `date` | string | yes |  |  |
| `entries` | array of object | yes |  |  |
| `next` | integer or null | yes |  |  |

### LogDays

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | array of object | yes |  |  |
| `dropped` | integer | yes |  |  |
| `settings` | object or null | yes |  | config.yaml's logs settings, for the owner only; null for an instance admin. |
| `total_bytes` | integer | yes |  |  |

### LoginLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `last_used_at` | string (date-time) or null | yes |  |  |
| `max_uses` | integer | yes |  | Sign-ins it allows. 0 when unlimited. |
| `unlimited` | boolean | yes |  |  |
| `uses` | integer | yes |  | Sign-ins so far. |

### Maintenance

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes | one of `maintenance` |  |
| `error` | string | yes |  |  |
| `maintenance` | string | yes | one of `read_only`, `full` |  |

### ManagedPlaylist

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `approved` | boolean | yes |  | Its first refresh was approved. Until then nothing is changed. |
| `busy` | boolean | yes |  | A refresh or an undo is about to run or is running. |
| `error` | string | yes |  | What stopped the last refresh. Empty when nothing did. |
| `history_fresh` | boolean | yes |  | The browser extension sent your history in the last two days. While false, started videos are not removed for being left alone. |
| `main` | boolean | yes |  | Where a video you say yes to goes when no playlist is named. |
| `on` | boolean | yes |  |  |
| `pinned` | array of string | yes |  | Video ids that never leave. New videos go below those at the top. |
| `playlist_id` | string | yes |  |  |
| `refresh_at` | string (date-time) or null | yes |  |  |
| `refreshed_at` | string (date-time) or null | yes |  |  |
| `rules` | object | yes |  |  |
| `rules.adds` | integer | yes |  | At most this many a day, 0-50. |
| `rules.at` | string | yes |  | When the daily refresh runs, as 06:00. |
| `rules.channels` | array of string | yes |  | Only these channel ids. Empty is every subscription. |
| `rules.finished` | integer | yes |  | Percent watched that counts as finished, 10-100. |
| `rules.homepage` | boolean | yes |  | Offer this playlist on the Today screen, for the videos suggested there. |
| `rules.left_days` | integer | yes |  | Also remove a video that was started and then left alone this many days. 0 keeps it. |
| `rules.longest` | integer | yes |  | At most this many seconds long. 0 is any length. |
| `rules.per_channel` | integer | yes |  | At most this many a day from one channel, 1-50. |
| `rules.picky` | boolean | yes |  | Only from channels whose new videos you tend to play. Off fills the day's number with the next best. |
| `rules.removals` | boolean | yes |  | Remove watched videos. Off suits a collection. |
| `rules.shortest` | integer | yes |  | At least this many seconds long. 0 is any length. |
| `rules.subscriptions` | boolean | yes |  | Add new uploads from subscriptions. |
| `rules.timezone` | string | yes |  | Whose clock that is, as America/New_York. |
| `rules.words` | array of string | yes |  | Only titles with one of these words. Empty is any title. |
| `sorted_by_youtube` | boolean | yes |  | YouTube sorts this playlist itself, so new videos cannot be put on top. |
| `title` | string | yes |  |  |
| `waiting` | string | yes | one of ``, `first`, `many` | Why the next refresh waits for you to approve it: first is its first one, many would remove more than half. |

### Me

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `account_role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `announcement` | string | yes |  | server.announcement. Empty when there is none. |
| `api_doc_url` | string | yes |  | Where to read the API reference as a page for people: config/api.md in app.repo, or /docs/api when there is no repo. |
| `api_key_id` | string | no |  | API keys only. |
| `api_key_name` | string | no |  | API keys only. |
| `api_keys_enabled` | boolean | yes |  |  |
| `auth` | string | yes |  |  |
| `authenticated` | boolean | yes |  |  |
| `capabilities` | array of string | yes |  | The optional parts of that contract this app has on now: viewer_role, account_expiry, key_minting, invite_links, key_sign_in, service_accounts, key_grants, error_codes, key_rotation, admin_sessions, owner_sign_in, user_theme, instances, instance_admin_sign_in, user_data_copy, view_links, user_data_mirror, account_transfer, account_move. |
| `contract` | integer | yes |  | Which version of the portal contract this app speaks: the Portal contract section of the webserver skills' SKILL.md. |
| `csrf_token` | string | no |  | Browser sessions only. |
| `description` | string | yes |  | app.description. Empty when there is none. |
| `display_name` | string | yes |  |  |
| `files_enabled` | boolean | yes |  | files.enabled: whether the Files screen and routes are on. |
| `has_password` | boolean | yes |  |  |
| `has_pin` | boolean | yes |  |  |
| `id` | integer | yes |  |  |
| `instance` | object or null | no |  | The instance this credential belongs to. Absent in control. |
| `instance.id` | string | yes |  |  |
| `instance.name` | string | no |  | The owner's name for it: for the owner only. |
| `invite_links_enabled` | boolean | yes |  | Whether invite links are on. |
| `is_owner` | boolean | yes |  |  |
| `key` | [`MeKey`](#mekey) | no |  | API keys only: what this key may do. |
| `kind` | string | yes | one of `person`, `service`, `owner` | person, or service for an account that only has API keys and is never signed into (ProjectPortal's own). |
| `login_link` | [`LoginLink`](#loginlink) or null | yes |  | Your own live login link, or null. |
| `logs_enabled` | boolean | yes |  |  |
| `logs_ui_clicks` | boolean | yes |  |  |
| `maintenance` | string | yes | one of `none`, `read_only`, `full` |  |
| `may_mint_keys` | boolean | no |  | API keys only: whether this key may make keys for other accounts. |
| `mcp_doc_url` | string | yes |  | Where to read the MCP tools as a page for people: config/mcp.md in app.repo, or /docs/mcp when there is no repo. |
| `mcp_enabled` | boolean | yes |  | server.mcp: whether POST /mcp answers. |
| `mcp_url` | string | yes |  | Where to read the MCP reference: config/mcp.json in app.repo, or /api/mcp.json when there is no repo. Only with server.mcp on. |
| `openapi_url` | string | yes |  | Where to read this API's reference: config/api.json in app.repo, or /api/api.json when there is no repo. |
| `owner` | boolean | yes |  | Whether this is the owner's account: the same as is_owner, under portal contract v3's name. |
| `password_blocked` | boolean | yes |  |  |
| `passwords_enabled` | boolean | yes |  |  |
| `repo` | string | yes |  | app.repo without a trailing / or .git: where the source lives. Empty when it is not set. |
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` | The effective role: never higher than an API key's own. A viewer may read, and change nothing. |
| `scope` | string | yes |  | c for the owner's control session, else the id of the instance this credential belongs to. |
| `shortcuts` | map of string | yes |  | The keyboard shortcuts you changed, by action. Mod is Cmd on a Mac and Ctrl elsewhere. |
| `show_about` | boolean | yes |  | app.show_about: whether the menu has About. |
| `skill` | string | no |  | The webserver skill this app was scaffolded from (go-webserver or python-webserver), from its .skill-origin.yaml. Absent when that is not known. |
| `skill_commit` | string | no |  | The skill's commit this app was scaffolded from or last upgraded to, from its .skill-origin.yaml. Absent when that is not known. |
| `theme_id` | string | yes |  | The theme you use. Empty: the first. |
| `themes` | array of [`Theme`](#theme) or null | yes |  | Your themes (see the Theme schema): your own list, else the app's defaults, else null for the built-in ones. |
| `themes_builtins` | integer | yes |  | Which built-in themes that list has seen (see builtins on POST /api/account/themes). |
| `themes_custom` | boolean | yes |  | Whether you have your own list rather than following the defaults. |
| `two_factor` | boolean | yes |  |  |
| `two_factor_enabled` | boolean | yes |  |  |
| `username` | string | yes |  |  |
| `version` | string | yes |  | The running build. dev when none was stamped. |
| `viewing` | object or null | no |  | Only for a browser opened through a view link: this account is being shown read-only to whoever holds the link. |
| `viewing.label` | string | yes |  |  |
| `viewing.link_id` | string | yes |  |  |
| `viewing.show_banner` | boolean | yes |  |  |
| `webhooks_enabled` | boolean | yes |  | webhooks.enabled: whether webhooks are sent. |

### MeKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `expires_at` | string (date-time) | no |  | When the key stops working. Absent when it never does. |
| `id` | string | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `name` | string | yes |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` | The key's own role. The role it acts with is the lower of this and the account's. |

### MediaTrackerRow

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `finished_at` | string (date-time) | yes |  |  |
| `state` | string | yes | one of `waiting`, `held`, `sent`, `missing`, `already`, `failed`, `undone` | waiting: for its real title, or to be sent. held: an episode, and that MediaTracker does not know episodes yet; it is asked again. sent: marked watched. missing: not in the library. already: it was watched there before. undone: put back. |
| `title` | string | yes |  | Its real title, or YouTube's while that is not known. |
| `video_id` | string | yes |  |  |
| `why` | string | yes |  | Why it did not arrive. |

### Member

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `id` | integer | yes |  |  |

### Mirror

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | yes |  |  |
| `from_user_id` | integer | yes |  |  |
| `id` | integer | yes |  |  |
| `last_error` | string | yes |  |  |
| `last_report` | array of [`MirrorPart`](#mirrorpart) | yes |  |  |
| `last_sync_at` | string (date-time) or null | yes |  |  |
| `not_mirrored` | array of [`UserDataNotCopied`](#userdatanotcopied) | yes |  |  |
| `on_name_clash` | string | yes |  |  |
| `to_user_id` | integer | yes |  |  |
| `two_way` | boolean | yes |  |  |

### MirrorPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `conflicts` | integer | yes |  | Two-way: records changed on both sides; the later change won. |
| `copied` | integer | yes |  | New records copied to the other side. |
| `deleted` | integer | yes |  | Copies deleted because their record was. |
| `name` | string | yes |  |  |
| `skipped` | integer | yes |  | Records left out: a name clash under skip, or one the part could not copy now. |
| `updated` | integer | yes |  | Copies brought up to date. |

### MixChannel

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `id` | string | yes |  |  |
| `plays` | integer | yes |  |  |
| `title` | string | yes |  |  |

### MixReason

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `code` | string | yes | one of `new`, `older`, `episode`, `unfinished`, `homepage`, `again` | new: a new upload. older: an older one of a channel you watch. episode: the next one of a show. unfinished: begun and left. homepage: from your YouTube homepage. again: watched before. |
| `episode` | integer | no |  |  |
| `finishes` | integer | no |  |  |
| `kind` | string | yes |  |  |
| `percent` | integer | no |  |  |
| `plays` | integer | no |  | Videos of its channel played in the last 90 days. |
| `season` | integer | no |  |  |
| `trend` | string | no |  | more or less: like videos you tend to add, or to leave out. |

### MixStep

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel` | string | yes | at most 60 characters | The id of a channel to take first. Empty: as learned. |
| `count` | integer | yes | 0 to 20 | How many of them. 0: as learned. |
| `kinds` | array of string | yes |  |  |
| `learned` | integer | yes |  | How many it comes to now. |

### MonthCount

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `month` | string | yes |  | As 2026-12. |
| `plays` | integer | yes |  |  |
| `seconds` | integer | no |  | Estimated time spent, as watch_seconds counts it. |

### NewAPIKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `agent_key` | boolean | yes |  | A short-lived key another key made for itself (POST /api/keys/self/mint), usually an agent on MCP. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | no |  | The admin who made this key for its owner. Absent if the owner made it. |
| `created_by_name` | string | no |  |  |
| `credential` | string | yes |  | Shown in this response only, and never recoverable. |
| `display_name` | string | no |  | The key's owner. On the admin list only. |
| `expired` | boolean | yes |  |  |
| `expires_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_used_at` | string (date-time) | no |  |  |
| `live` | boolean | yes |  |  |
| `may_mint_keys` | boolean | yes |  | Whether this key may make keys for other accounts. Only the owner, or an instance admin on their own key, switches it on. |
| `may_sign_in` | boolean | yes |  | Whether this key may make a login link for its own account. |
| `minted_by_key` | string | yes |  | The key that made this one, or empty. Revoking that key revokes this one. |
| `name` | string | yes |  |  |
| `revoked` | boolean | yes |  |  |
| `revoked_at` | string (date-time) | no |  |  |
| `role` | string | yes | one of `admin`, `user`, `viewer` |  |
| `user_id` | integer | yes |  |  |

### NoticeService

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Why the last one did not arrive. Empty: it did. |
| `ready` | boolean | yes |  | Whether everything is there to send. |
| `service` | string | yes | one of `pushover`, `ipb` |  |
| `shared` | boolean | yes |  | Whether the owner has set an app token for everyone, so your user key is enough. |
| `token_set` | boolean | yes |  | Whether an app token of your own is set. |
| `url` | string | yes |  | An iPB address of your own. Empty: the owner's. |
| `user_set` | boolean | yes |  | Whether your user key is set. It is never shown. |

### NoticeTried

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | string | yes |  | Empty when it was taken. |
| `service` | string | yes | one of `pushover`, `ipb` |  |

### OwnPlaylist

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clear_watched` | boolean | yes |  | In a daily playlist: today's videos also leave once watched. |
| `count` | integer | yes |  |  |
| `current` | string | yes |  | The item playing, or played last. Empty: the first. |
| `follow` | string | yes |  | The id of the YouTube playlist whose new videos go in here too. |
| `id` | string | yes |  |  |
| `kind` | string | yes | one of `daily`, `watch`, `keep` | daily: each day's videos leave when the next day's go in, keepers stay. watch: a video leaves once it is watched. keep: nothing leaves by itself. |
| `link` | [`OwnPlaylistLink`](#ownplaylistlink) or null | yes |  | What it is in sync with. Null for nothing. |
| `lock` | boolean | yes |  | The player locks once this playlist plays. |
| `mix` | boolean | yes |  | The app fills it by itself. |
| `name` | string | yes |  |  |
| `percent` | integer | yes |  | How much has to be played to count as watched. |
| `player` | [`PlayerSettings`](#playersettings) | yes |  | The player's settings while it plays. Empty ones: as in GET /api/player (get_player_settings over MCP). |
| `seconds` | integer | yes |  | How long it is, counting videos whose length is known. |
| `slug` | string | yes |  | Its address: it plays at /play/{slug}. |
| `today` | integer | yes |  | How many leave when the next day's videos go in. |
| `updated_at` | string (date-time) or null | yes |  |  |

### OwnPlaylistItem

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added_at` | string (date-time) | yes |  |  |
| `end_at` | integer | yes | 0 to 1000000 | Where it stops, in seconds, and the next one plays. Only the part from start_at to here plays, every time, and it counts as watched once that part was. 0: to its end. |
| `from_time` | string | yes |  | The playlist passes over it before this time of day. Later than to_time: overnight. |
| `item` | string | yes |  | Its own id in the playlist. |
| `leaves` | string | yes | one of `keep`, `watched`, `today` | What stays comes to, with the playlist's kind. |
| `limit` | integer | yes | 0 to 86400 | How many seconds it plays before the next video is on. It keeps its place, and goes on from there the next time. 0: to its end. |
| `queued` | boolean | yes |  | Put in by hand to play soon. |
| `start_at` | integer | yes | 0 to 1000000 | Where it begins the first time it plays, in seconds. After that it goes on from where it was left, unless end_at is set. |
| `stays` | string | yes | one of ``, `keep`, `watched`, `today` | How long this video stays: for good, until it is watched, or for today. Empty: as its playlist does. |
| `to_time` | string | yes |  | The playlist passes over it from this time of day on. |
| `url` | string | yes |  | For a direct link to a sound or video file. Empty for YouTube. |
| `video` | [`Video`](#video) | yes |  |  |
| `why` | [`MixReason`](#mixreason) or null | yes |  | Null when no mix put it in. |

### OwnPlaylistLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `checked_at` | string (date-time) or null | yes |  | When the two were compared last. |
| `paused` | string | yes | one of ``, `missing`, `managed`, `mixed`, `many_here`, `many_there`, `sorted`, `stopped`, `refused`, `full` | Why nothing is synced now. missing: YouTube no longer lists it. managed: the app refreshes it every day. mixed: a mix fills this one. many_here, many_there: more than 20 videos and over half would be removed here or on YouTube; POST /api/lists/{name}/sync with anyway goes on. sorted: YouTube sorts it itself, so it has no order of its own. stopped: its edit was stopped. refused: YouTube refused a change. full: a playlist holds at most 5000 videos. |
| `playlist` | string | yes |  | The YouTube playlist's id. |
| `removing` | integer | yes |  | With many_here or many_there: how many would be removed. |
| `title` | string | yes |  |  |
| `waiting` | boolean | yes |  | Changes are on their way to YouTube; GET /api/edits has them. |
| `way` | string | yes | one of `both`, `in`, `out` | both: what changes on either side is made on the other. in: what changes on YouTube is made here, and not the other way. out: what changes here is made on YouTube, and not the other way. |

### OwnerCensorSettings

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `add` | array of object | yes |  |  |
| `add[].instead` | string | no | at most 60 characters | What the voice says. Empty: nothing. |
| `add[].words` | array of string | yes |  |  |
| `allow` | array of string | yes |  | Names and sayings that are never censored, such as Moby Dick. |
| `available` | boolean | yes |  | Whether this server can listen to videos now. |
| `groups` | array of [`CensorGroup`](#censorgroup) | yes |  |  |
| `instead` | map of string | yes |  | What is said in place of a word, where you changed it. |
| `minutes` | integer | yes |  |  |
| `modal_error` | string | yes |  | Why it last did not work. Empty: it did. |
| `modal_set` | boolean | yes |  | Whether a Modal token is set here. It is never shown. |
| `off` | array of string | yes |  | Words that are not censored after all. |
| `share` | boolean | yes |  |  |
| `sound` | string | yes | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `usual_sound` | string | yes | one of `voice`, `silence`, `bleep` |  |
| `usual_voice` | string | yes | one of `woman`, `man` |  |
| `voice` | string | yes | one of ``, `woman`, `man` | Who says it. Empty: as usual. |
| `words` | array of [`CensorWord`](#censorword) | yes |  | Every word there is, censored or not. |

### PersonCensorSettings

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `add` | array of object | yes |  |  |
| `add[].instead` | string | no | at most 60 characters | What the voice says. Empty: nothing. |
| `add[].words` | array of string | yes |  |  |
| `allow` | array of string | yes |  | Names and sayings that are never censored, such as Moby Dick. |
| `available` | boolean | yes |  | Whether this server can listen to videos now. |
| `groups` | array of [`CensorGroup`](#censorgroup) | yes |  |  |
| `instead` | map of string | yes |  | What is said in place of a word, where you changed it. |
| `minutes` | integer | yes |  | How many minutes of video a day the owner's token listens to for you. |
| `minutes_used` | integer | yes |  |  |
| `modal` | string | yes | one of ``, `off` | off: your videos are never listened to on Modal. |
| `modal_error` | string | yes |  | Why it last did not work. Empty: it did. |
| `modal_set` | boolean | yes |  | Whether a Modal token is set here. It is never shown. |
| `modal_shared` | boolean | yes |  | Whether the owner shares a Modal token, which is used when you have none. |
| `off` | array of string | yes |  | Words that are not censored after all. |
| `sound` | string | yes | one of ``, `voice`, `silence`, `bleep` | voice: a spoken word in its place, such as darn. Empty: as usual. |
| `usual_sound` | string | yes | one of `voice`, `silence`, `bleep` |  |
| `usual_voice` | string | yes | one of `woman`, `man` |  |
| `voice` | string | yes | one of ``, `woman`, `man` | Who says it. Empty: as usual. |
| `words` | array of [`CensorWord`](#censorword) | yes |  | Every word there is, censored or not. |

### PlaceForVideo

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `count` | integer | yes |  |  |
| `entries` | array of string | yes |  | The video's entries in it, as the routes that move and remove take them. Empty: it is not in it. |
| `id` | string | yes |  |  |
| `last` | string | yes |  | The entry at its end, to move others below. Empty when it holds nothing. |
| `on` | string | yes | one of `app`, `youtube` | app: one of the app's own playlists, for the routes under /api/lists. youtube: one on YouTube, for those under /api/playlists. |
| `sorted_by` | [`SortedBy`](#sortedby) or null | yes |  | Worked out from its videos, at least 5 of them, nine in ten of which have to be in order. Null: in no order. |
| `title` | string | yes |  |  |

### PlannedVideo

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_title` | string | yes |  |  |
| `duration` | integer or null | yes |  |  |
| `id` | string | yes |  |  |
| `reason` | object | yes |  |  |
| `reason.code` | string | yes | one of `finished`, `left`, `channel`, `new`, `homepage`, `hand` |  |
| `reason.days` | integer | no |  |  |
| `reason.finishes` | integer | no |  |  |
| `reason.percent` | integer | no |  |  |
| `reason.plays` | integer | no |  |  |
| `reason.trend` | string | no | one of ``, `more`, `less` |  |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |

### PlayerSettings

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `buttons` | string | no | one of ``, `over`, `fold`, `always` | over: on top of the video, gone a few seconds after the last touch. fold: under the video, folded into a strip meanwhile. always: under the video. Empty: as usual, which is over. |
| `captions` | string | no | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `censor` | string | no | one of ``, `on`, `off` | Whether bad words are censored in everything you play, and looked for ahead of time in your playlists. A video, a playlist or a channel can say otherwise. Empty: as usual, which is off. |
| `design` | string | no | one of ``, `calm`, `bar`, `big` | How the buttons over the video look. calm: five round ones in the middle. bar: all in one bar at the foot. big: large ones with words. Empty: as usual, which is calm. |
| `effect` | string | no | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `fullscreen` | string | no | one of ``, `on`, `off` | Whether playing goes to fullscreen, where the browser can. Empty: as usual, which is on. |
| `history` | string | no | one of ``, `on`, `off` | off: videos play signed out of YouTube, so its watch history does not get them. The app's own history and places are kept either way. Empty: as usual, which is on. |
| `notices` | string | no | one of ``, `on`, `off` | Whether you are told on your phone when a playlist starts, stops or finishes, once a service is set up (GET /api/notices). Empty: as usual, which is on. |
| `together` | string | no | one of ``, `on`, `off` | Whether your devices that have the same playlist open play in step. A device where it was switched on or off in the player keeps its own choice. Empty: as usual, which is on. |
| `volume` | string | no |  | How loud videos play, in percent of the device's volume, as text: 0 to 100. Empty: as usual, which is 100. A video's own volume comes first. |

### Playing

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | string (date-time) or null | yes |  | When it started; null when only the day is known. |
| `day` | string | yes |  |  |

### Playlist

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `count` | integer | yes |  |  |
| `description` | string | yes |  |  |
| `id` | string | yes |  |  |
| `managed` | boolean | yes |  | Whether the app refreshes it every day: see GET /api/managed (list_managed over MCP). |
| `privacy` | string | yes |  |  |
| `refresh_at` | string (date-time) or null | yes |  | When it is next refreshed. Null when it is not managed, or waits for you to approve something. |
| `slug` | string | yes |  | Its name in a web address: its page is /youtube-playlists/{slug}. Made from the title, so renaming the playlist changes it. |
| `synced_at` | string (date-time) or null | yes |  |  |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |

### PlaylistTitles

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `mode` | string | yes | one of ``, `all`, `off` | Empty: films and TV. all: every video in it is looked up. off: YouTube's titles, but for one you typed. |
| `playlist` | string | yes |  | The playlist's id. |

### PortalAccount

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `display_name` | string | yes |  |  |
| `id` | integer | yes |  |  |
| `keys` | array of [`APIKey`](#apikey) | yes |  | Its live keys, newest first. |
| `signs_in_owner` | boolean | yes |  | Whether it may sign you, the owner, in (owner_sign_in). |

### PruneResult

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `bytes_after` | integer | yes |  |  |
| `bytes_before` | integer | yes |  |  |
| `compressed` | integer | yes |  |  |
| `deleted` | integer | yes |  |  |

### RealTitle

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `apple_tv` | string | yes |  | Its page on Apple TV, or empty when it is not known to be there. |
| `by` | string | yes | one of `text`, `comments`, `ai`, `you` | text: from the video's own title and description. comments: from its comments. ai: an AI named it and a database agreed. you: you typed it. |
| `episode_name` | string | yes |  |  |
| `imdb` | string | yes |  | Its IMDb page, or empty. |
| `kind` | string | yes |  | movie, show or episode. Empty for a title typed by hand that no database has. |
| `name` | string | yes |  | The film's or the show's name. |
| `number` | integer | yes |  |  |
| `parents_guide` | string | yes |  | Its parents guide on IMDb, or empty. |
| `season` | integer | yes |  |  |
| `wikipedia` | string | yes |  | Its Wikipedia page, or a search for it. |
| `year` | integer | yes |  | 0 when it is not known. |
| `youtube_title` | string | yes |  | What the uploader called the video. |

### RefreshRun

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | string (date-time) | yes |  |  |
| `changes` | array of object | yes |  |  |
| `changes[].do` | string | yes | one of `add`, `remove` |  |
| `changes[].error` | string | yes |  | Why YouTube refused this change. Empty when it was made. |
| `changes[].lost` | boolean | yes |  | An undo could not put it back: the video is no longer on YouTube. |
| `changes[].reason` | object | yes |  |  |
| `changes[].reason.code` | string | yes | one of `finished`, `left`, `channel`, `new`, `homepage`, `hand` |  |
| `changes[].reason.days` | integer | no |  |  |
| `changes[].reason.finishes` | integer | no |  |  |
| `changes[].reason.percent` | integer | no |  |  |
| `changes[].reason.plays` | integer | no |  |  |
| `changes[].reason.trend` | string | no | one of ``, `more`, `less` |  |
| `changes[].title` | string | yes |  |  |
| `changes[].undone` | boolean | yes |  |  |
| `changes[].video_id` | string | yes |  |  |
| `id` | string | yes |  |  |
| `kind` | string | yes | one of `refresh`, `hand` |  |
| `left` | integer | yes |  | Changes left for another day, over the day's limits. |
| `playlist_id` | string | yes |  |  |
| `playlist_title` | string | yes |  |  |
| `undoing` | boolean | yes |  |  |
| `undone_at` | string (date-time) or null | yes |  |  |

### Revoked

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `api_keys` | integer | yes |  |  |
| `login_links` | integer | yes |  |  |
| `passwords` | integer | yes |  |  |
| `sessions` | integer | yes |  |  |

### RotatedKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `credential` | string | yes |  | The key's new credential, shown in this response only. The old one stopped working. |

### Schedule

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `cut` | boolean | yes |  | Whether the next part cuts off the video that plays. If not, it finishes first. |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `parts` | array of object | yes |  |  |
| `parts[].at` | string | yes |  | The time of day it begins at, such as 21:00, whatever plays before it. Empty: once the part before is over. |
| `parts[].list` | string | yes |  |  |
| `parts[].name` | string | yes |  | The playlist's name. Empty: it was deleted, and is passed over. |
| `parts[].seconds` | integer | yes | 0 to 86400 | How long it plays, counting only what was really played. 0: until its videos run out. |
| `repeat` | boolean | yes |  | Whether it begins again after its last part. |
| `slug` | string | yes |  |  |
| `updated_at` | string (date-time) or null | yes |  |  |

### Session

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `current` | boolean | yes |  |  |
| `expires_at` | string (date-time) | yes |  |  |
| `id` | string | yes |  |  |
| `ip` | string | no |  |  |
| `ip_name` | string | no |  | What the owner calls this address on the Logs screen. The owner's own list only. |
| `label` | string | no |  | The name you gave this device. |
| `last_seen_at` | string (date-time) | no |  |  |
| `user_agent` | string | no |  |  |

### SettingsResult

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `applied` | array of string or null | yes |  |  |
| `changes` | array of object or null | yes |  |  |
| `restart` | array of string or null | yes |  |  |
| `scripts` | array of string or null | yes |  |  |
| `unchanged` | array of string or null | yes |  |  |
| `version` | string | yes |  |  |

### SettingsSnapshot

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `error` | object or null | yes |  |  |
| `error.at` | string (date-time) | yes |  |  |
| `error.message` | string | yes |  |  |
| `error.origin` | string | yes |  |  |
| `file` | string | yes |  |  |
| `in_container` | boolean | yes |  |  |
| `secret_file` | string | yes |  |  |
| `sections` | array of object | yes |  |  |
| `sections[].help` | string | yes |  |  |
| `sections[].keys` | array of object | yes |  |  |
| `sections[].keys[].apply` | string | yes |  |  |
| `sections[].keys[].default` | any | yes |  |  |
| `sections[].keys[].file_only` | boolean | yes |  | A path: change it in config.yaml, never here. |
| `sections[].keys[].help` | string | yes |  |  |
| `sections[].keys[].in_file` | boolean | yes |  |  |
| `sections[].keys[].key` | string | yes |  |  |
| `sections[].keys[].locked` | boolean | yes |  |  |
| `sections[].keys[].name` | string | yes |  |  |
| `sections[].keys[].pending_restart` | boolean | yes |  |  |
| `sections[].keys[].running` | any | yes |  |  |
| `sections[].keys[].type` | string | yes |  |  |
| `sections[].keys[].value` | any | yes |  |  |
| `sections[].name` | string | yes |  |  |
| `stale` | boolean | yes |  |  |
| `version` | string | yes |  | Send it back when saving: a changed file is refused with a 409. |
| `writable` | boolean | yes |  |  |

### SignIn

One of these:

1. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ok` | boolean | yes |  |  |

2. An object:

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `challenge` | string | yes |  |  |
| `two_factor` | boolean | yes |  |  |

### Skipped

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | string (date-time) | yes |  |  |
| `left` | boolean | yes |  | Whether it went out of that playlist. |
| `list_id` | string | yes |  |  |
| `list_name` | string | yes |  |  |
| `place` | number | yes |  | How far in you were, in seconds. |
| `times` | integer | yes |  | How often you skipped it. |
| `url` | string | yes |  |  |
| `video` | [`Video`](#video) | yes |  |  |
| `why` | string | yes | one of ``, `not_now`, `mood`, `seen`, `long`, `dull`, `never` | not_now: another time. mood: does not fit here. seen: known already. long: too long. dull: lost interest. never: nothing like this again. |

### SortedBy

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `by` | string | yes | one of `published`, `title`, `duration`, `channel`, `added` |  |
| `dir` | string | yes | one of `asc`, `desc` |  |

### SoundBefore

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `captions` | string | yes | one of ``, `on`, `off` | Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. |
| `effect` | string | yes | one of ``, `stable`, `voice`, `off` | Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them. |
| `video_id` | string | yes |  |  |
| `volume` | integer | yes | -1 to 100 | In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings. |

### Streak

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `days` | integer | yes |  |  |
| `end` | string | yes |  |  |
| `start` | string | yes |  |  |

### Subscription

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `handle` | string | yes |  |  |
| `known` | integer | yes |  | How many of its videos are in the library so far. |
| `last_played` | string | yes |  | The last day you watched one, as 2026-12-31. Empty when your history has none. |
| `newest` | string | yes |  | When its newest video came out. |
| `plays` | integer | yes |  | How many of its videos your watch history has in the last 90 days, each day once. |
| `since` | string | yes |  |  |
| `subscribers` | integer or null | yes |  |  |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |
| `video_count` | integer or null | yes |  |  |

### Suggestion

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_title` | string | yes |  |  |
| `duration` | integer or null | yes |  |  |
| `id` | string | yes |  |  |
| `published_at` | string | yes |  | Empty when it is not known. |
| `real` | [`RealTitle`](#realtitle) or null | no |  | Set when title is the real title of a film or TV episode, and not what the uploader called it. |
| `reason` | object | yes |  |  |
| `reason.code` | string | yes | one of `finished`, `left`, `channel`, `new`, `homepage`, `hand` |  |
| `reason.days` | integer | no |  |  |
| `reason.finishes` | integer | no |  |  |
| `reason.percent` | integer | no |  |  |
| `reason.plays` | integer | no |  |  |
| `reason.trend` | string | no | one of ``, `more`, `less` |  |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |

### SuggestionTarget

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `homepage` | boolean | yes |  | It is offered on the Today screen. |
| `main` | boolean | yes |  |  |
| `playlist_id` | string | yes |  |  |
| `title` | string | yes |  |  |
| `waiting` | string | yes |  |  |

### Theme

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `accent` | string | yes |  | The main color: what you can press. |
| `background` | string | no |  | The page. Left out: the mode's own. |
| `button` | object or null | no |  | How the theme's buttons look. A choice left out is the default (rounded, normal, raised, normal). |
| `button.case` | string | no | one of `normal`, `upper` |  |
| `button.depth` | string | no | one of `flat`, `raised`, `glossy` |  |
| `button.shape` | string | no | one of `square`, `soft`, `rounded`, `pill` |  |
| `button.weight` | string | no | one of `normal`, `medium`, `bold` |  |
| `dark` | object or null | no |  | A light theme's colors for dark mode, kept while it is light. Switching the theme to dark swaps them in. A light theme's light (or a dark theme's dark) is dropped. |
| `dark.accent` | string | yes |  | The main color: what you can press. |
| `dark.background` | string | no |  | The page. Left out: the mode's own. |
| `dark.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `dark.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `dark.surface` | string | no |  | Cards. Left out: the mode's own. |
| `id` | string | yes |  | Lower-case letters, digits, - and _, up to 32. |
| `light` | object or null | no |  | A dark theme's colors for light mode, kept while it is dark. Switching the theme to light swaps them in. |
| `light.accent` | string | yes |  | The main color: what you can press. |
| `light.background` | string | no |  | The page. Left out: the mode's own. |
| `light.overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `light.second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `light.surface` | string | no |  | Cards. Left out: the mode's own. |
| `mode` | string | yes | one of `light`, `dark` |  |
| `name` | string | yes |  | 1 to 60 characters. |
| `overrides` | map of string | no |  | Worked-out colors replaced by name: text, accent, accentFg, accentText, second, secondFg, secondText, link, navLink, background, surface, nested, chrome, bar (the bar across the top), barText, info, infoBorder, border, rowOdd and rowEven (alternating table rows), and for each button variant V (Secondary, Success, Danger, Warning, Info, Light, Dark) btnV, btnVFg and btnVText. Leaving one out puts the readable color back. |
| `second` | string | yes |  | Says where you are: active nav item, headings, info. |
| `surface` | string | no |  | Cards. Left out: the mode's own. |

### TitleChoice

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `imdb_id` | string | yes |  |  |
| `kind` | string | yes |  |  |
| `name` | string | yes |  |  |
| `year` | integer | yes |  |  |

### TitleKey

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `asks_model` | string | yes |  | The model that is asked now. |
| `effort` | string or null | yes | one of ``, `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | How hard it thinks. Empty: as the model usually does. Null: as the owner has it. |
| `error` | string | yes |  | Why your key last did not work. Empty: it did. |
| `is_set` | boolean | yes |  | Whether you have set a key here. It is never shown. |
| `length` | integer or null | yes |  | The longest answer, in tokens. 0: by how hard it thinks. Null: as the owner has it. |
| `model` | string or null | yes |  | For an AI service, the model that is set. Empty: the newest of the usual family. Null: as the owner has it. |
| `models` | array of [`TitleModel`](#titlemodel) | yes |  | The models the service says it has, newest first, without those that cannot look up a title. |
| `models_at` | string (date-time) or null | yes |  | When the service was last asked for them. It is asked every day. |
| `models_error` | string | yes |  |  |
| `name` | string | yes | one of `claude`, `openai`, `gemini`, `muse`, `tmdb`, `omdb`, `youtube`, `search` |  |
| `newest_model` | string | yes |  | The model an empty model stands for. |
| `shared` | boolean | yes |  | Whether the owner's key is used, as you have none of your own. |

### TitleModel

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `efforts` | array of string | yes |  | How hard it can be told to think. |
| `id` | string | yes |  |  |
| `label` | string | yes |  |  |

### TitleRow

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `at` | string (date-time) or null | yes |  | When it was last looked up. |
| `found` | [`RealTitle`](#realtitle) or null | yes |  | What the app found, shown or not. |
| `reason` | string | yes |  | The AI's own explanation, or empty. |
| `status` | string | yes | one of `sure`, `unsure`, `none`, `yours` | sure: shown by itself. unsure: found, but not certain enough to show. none: nothing was found yet. yours: you said it yourself. |
| `title` | string | yes |  | found as one line, such as 1953 - Dangerous Crossing. |
| `video` | [`Video`](#video) | yes |  | As it is shown to you now. |
| `why` | array of string | yes |  | What agreed: name, near_name, year, cast, director, length, link, episode, or ai when only an AI says so. |

### TitleSettings

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `ai_when` | string | yes | one of `all`, `finished`, `off` | all: for every video the free checks cannot tell. finished: only for videos watched to the end. off: never. |
| `format` | string | yes | one of `year`, `plain` | year: 1953 - Dangerous Crossing. plain: Dangerous Crossing. |
| `per_day` | integer | yes |  |  |
| `service` | string | yes | one of ``, `claude`, `openai`, `gemini`, `muse` | The AI service to ask. Empty: the first with a key. |
| `steps` | integer | yes |  |  |

### Together

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `item` | string | yes |  | The item that is on. Empty: nothing has played yet. |
| `lead` | boolean | yes |  | Whether this device is the one the others follow. |
| `mark` | string | yes |  | Send it with the next wait, which is answered once this is no longer true. |
| `others` | array of string | yes |  | The other devices. |
| `place` | number | yes |  | Where it is at this moment, in seconds. |
| `played` | number | yes |  | How much of its time limit is used up, in seconds. |
| `playing` | boolean | yes |  |  |
| `rate` | number | yes |  |  |
| `version` | integer | yes |  | Goes up each time a device does something. |

### TransferPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clashes` | array of string | yes |  | The bundle's names the account already had, at most 50; the counts cover the rest. |
| `imported` | integer | yes |  | Records imported as new ones. |
| `merged` | integer | yes |  | Records whose items went into the account's record of the same name (on_name_clash merge). |
| `name` | string | yes |  | The part: a kind of record, as the app registered it. |
| `skipped` | integer | yes |  | Records not imported: a name clash under skip, what the account already had of its own, or a file whose bytes the bundle does not hold. |

### Trend

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `added` | integer | yes |  | Videos like this you added. |
| `kind` | string | yes | one of `channel`, `word`, `length` | What it is about: the channel, a word in the title, or the video's length. |
| `label` | string | yes |  | The channel's name; otherwise the same as value. |
| `lean` | number | yes |  | -1 to 1: above 0 is added more often than your usual, below 0 less often. |
| `not_added` | integer | yes |  | Videos like this you said no to, took out unwatched or passed over. |
| `value` | string | yes |  | The channel's id, the word, or under_5, 5_to_20, 20_to_60 or over_60 (minutes). |

### Unfinished

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `last_at` | string (date-time) | yes |  |  |
| `spot` | number | yes |  | Where it goes on, in seconds. |
| `url` | string | yes |  |  |
| `video` | [`Video`](#video) | yes |  |  |

### Upload

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `comments` | integer or null | yes |  |  |
| `description` | string | yes |  |  |
| `duration` | integer or null | yes |  |  |
| `id` | string | yes |  |  |
| `likes` | integer or null | yes |  |  |
| `privacy` | string | yes |  |  |
| `publish_at` | string | yes |  | When a private video goes public by itself. Empty when it does not. |
| `published_at` | string | yes |  |  |
| `tags` | array of string | yes |  |  |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |
| `views` | integer or null | yes |  |  |

### User

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `disabled` | boolean | yes |  | Switched off, or its expiry has passed. |
| `display_name` | string | yes |  |  |
| `expired` | boolean | yes |  | Whether expires_at has passed. |
| `expires_at` | string (date-time) or null | yes |  | When the account stops working, or null for never. |
| `has_password` | boolean | yes |  |  |
| `id` | integer | yes |  |  |
| `kind` | string | yes | one of `person`, `service`, `owner` | person; service for an account with API keys only (ProjectPortal's own); owner for the owner's own account in an instance. |
| `login_link` | [`LoginLink`](#loginlink) or null | yes |  | The account's live login link, or null. |
| `owner` | boolean | yes |  |  |
| `password_blocked` | boolean | yes |  |  |
| `role` | string | yes | one of `instance_admin`, `admin`, `user`, `viewer` |  |
| `two_factor` | boolean | yes |  |  |
| `username` | string | yes |  | Empty until a password is set. |

### UserDataNotCopied

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `name` | string | yes |  |  |
| `reason` | string | yes |  |  |

### UserDataPart

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `clashes` | array of string | yes |  | The source's names the target already had, at most 50; the counts cover the rest. |
| `copied` | integer | yes |  | Records copied as new ones. |
| `merged` | integer | yes |  | Records whose items went into the target's record of the same name (on_name_clash merge). |
| `name` | string | yes |  | The part: a kind of record, as the app registered it. |
| `skipped` | integer | yes |  | Records not copied: a name clash under skip, or what the target already had of its own. |

### Video

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `channel_id` | string | yes |  |  |
| `channel_title` | string | yes |  |  |
| `duration` | integer or null | yes |  | Seconds, or null until the details are in. |
| `gone` | boolean | yes |  | It went private or was deleted. |
| `id` | string | yes |  |  |
| `kind` | string | yes | one of `video`, `short`, `live`, `upcoming` |  |
| `language` | string | yes |  |  |
| `likes` | integer or null | yes |  |  |
| `published_at` | string | yes |  |  |
| `real` | [`RealTitle`](#realtitle) or null | no |  | Set when title is the real title of a film or TV episode, and not what the uploader called it. |
| `thumbnail` | string | yes |  |  |
| `title` | string | yes |  |  |
| `url` | string | no |  | In your history, the address of a direct link. Empty for a video on YouTube, and for a link that no playlist remembers. |
| `views` | integer or null | yes |  |  |
| `watched` | [`Watched`](#watched) or null | yes |  | Null until the browser extension has seen you play it. |

### VideoCensor

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `available` | boolean | yes |  | Whether this server can listen to videos now. |
| `because` | string | yes | one of `video`, `playlist`, `channel`, `all`, `usual` | What says so. |
| `channel_id` | string | yes |  | Whose video it is. Empty while that is not known here. |
| `covered` | array of array of integer | yes |  | The stretches that were listened to, each as its start and end in milliseconds. |
| `cuts` | array of [`Cut`](#cut) | yes |  |  |
| `on` | boolean | yes |  | Whether this video is censored for you. |
| `seconds` | integer | yes |  | How long the video is, or 0 while that is not known. |
| `set_channel` | string | yes | one of ``, `on`, `off` | What you said about all videos of that channel. |
| `set_on` | string | yes | one of ``, `on`, `off` | What you said about this video alone. |
| `set_sound` | string | yes | one of ``, `voice`, `silence`, `bleep` | The sound you chose for this video alone. |
| `sound` | string | yes | one of `voice`, `silence`, `bleep` |  |
| `status` | string | yes | one of `none`, `waiting`, `listening`, `done`, `failed` | none: nobody asked for it yet. waiting: others are before it. |
| `voice` | string | yes | one of `woman`, `man` |  |
| `why` | string | yes |  | Why it failed: age, private, gone, live, long, blocked, download or error. |

### ViewLink

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `auto_open` | boolean | yes |  | Whether the view opens without the visitor pressing Open view. |
| `created_at` | string (date-time) | yes |  |  |
| `created_by` | integer | yes |  | Who made it: the account itself, or an admin. |
| `expires_at` | string (date-time) or null | yes |  | null when it never expires. |
| `id` | string | yes |  |  |
| `label` | string | yes |  |  |
| `last_used_at` | string (date-time) or null | yes |  |  |
| `live` | boolean | yes |  | Whether it still opens the account: not revoked, expired or used up. |
| `max_uses` | integer | yes |  | Visits it allows. 0 when unlimited. |
| `revoked_at` | string (date-time) or null | yes |  |  |
| `show_banner` | boolean | yes |  | Whether the visitor sees a banner saying this is a read-only view. |
| `user_id` | integer | yes |  |  |
| `uses` | integer | yes |  | Visits so far. |

### Watched

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `estimate` | integer or null | yes |  | How far into the video you were when you stopped, 0 to 100, from your YouTube history page. Null when it was not there. |
| `last_at` | string (date-time) | yes |  |  |
| `percent` | integer or null | yes |  | How much of the video has been played at least once, 0 to 100. Null for a live stream, or when there is only an estimate. |
| `seconds` | integer | yes |  | Seconds of the video played, counting a part again each time it is played again. |

### Webhook

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `created_at` | string (date-time) | yes |  |  |
| `enabled` | boolean | yes |  |  |
| `events` | array of string | yes |  |  |
| `id` | string | yes |  |  |
| `name` | string | yes |  |  |
| `url` | string | yes |  |  |

### WebhookDelivery

| Field | Type | Required | Limits | Description |
|---|---|---|---|---|
| `attempts` | integer | yes |  |  |
| `created_at` | string (date-time) | yes |  |  |
| `event` | string | yes |  |  |
| `finished_at` | string (date-time) | no |  |  |
| `id` | string | yes |  |  |
| `last_error` | string | no |  |  |
| `last_status` | integer | no |  |  |
| `next_attempt_at` | string (date-time) | yes |  |  |
| `status` | string | yes |  |  |
