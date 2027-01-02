# YouTube Playlist Manager

A private, self-hosted web app for browsing your YouTube subscriptions, videos, playlists and watch history in one place. Each person signs in and connects their own YouTube channel. A companion browser extension records how much of each video you watch, which YouTube does not share with apps.

You can also edit your playlists, subscriptions, likes and own channel on YouTube from the app. It can refresh playlists every day as well: watched videos leave, and the best new uploads go in. That happens only to the playlists you hand over to it, and only after you approve the first refresh.

## Features

- **Player:** plays YouTube videos and direct links to audio or video in one queue, on computers, iPhone and iPad. It remembers every place you left a video at. Devices of one account that play the same playlist stay in step. **In step** in the player switches that off for one device, and the **Player** screen and **Edit playlist** for all of them.
- **Player settings:** a volume, captions kept off (or on), YouTube's sound setting, buttons that lie over the video and fade, in three designs, fullscreen as soon as it plays, and YouTube's own watch history on or off. Set them for everything on the **Player** screen, or for one playlist under **Edit playlist**. With the buttons over the video they cover YouTube's player, which YouTube's terms do not allow; the other two layouts leave it uncovered.
- **Volume, captions and sound for each video:** any volume in percent of the device's own, captions on or off, and YouTube's Stable volume or Voice boost (clearer dialogue) where the extension runs and YouTube offers them. Set them in the player or under **Sound** in a video's menu, or tick several videos and set them all at once. A video's own come first, then the playlist's, then yours from the **Player** screen. An iPhone does not let a page change the volume of a YouTube video, so there the player tells you to turn it down.
- **Bad words:** the player can censor them, with a spoken word such as "darn" in their place, a bleep or silence. The video is not changed: the server listens to its sound once and notes when each word is said, and the player mutes it there. Switch it on in a video's menu under **Bad words**, for a playlist, for a channel on **Subscriptions**, or for everything on the **Player** screen. A video that was not listened to yet starts after a short wait, and plays while the rest is done. In every list, a line under a video says whether it is censored, being scanned or waiting, or could not be scanned. The words and replacements come from [config/censor.yaml](config/censor.yaml); the owner can change them for everyone, and each person for themselves. Mumbled, shouted or sung words are sometimes missed. YouTube videos only, no live streams, and none that need a sign-in.
- **Playlists of its own:** kept in the app, not on YouTube. They can fill themselves every day from what you watch, and each has an address you can put on a Home Screen.
- **Addresses that play:** `/play/<name>/play` starts a playlist where you left it, or at the next video if you finished that one, and at the top again after the last. `/play-next` at the end does the same, and both work under `/playlists/` and `/youtube-playlists/` too. The address stays in the address bar, so it can be bookmarked or added to the Home Screen. The first click on the video then goes to fullscreen, and turns the sound on if the browser held it back. An iPhone or iPad needs a tap to start.
- **Add to playlist, anywhere:** the + on **Today** and **Library**, and every video's menu, add it to one of your playlists here or on YouTube: at the top, at the bottom, or where the app itself would put it. In a playlist, drag videos by their handle, by finger too, or send them to the top or the bottom from their menu.
- **More like this, Not interested:** in a video's menu, or for all that are ticked. It counts most in the playlist you say it in, half as much elsewhere for videos of the same kind (vlogs, podcasts and so on), and a little for the rest. A video you are not interested in is never chosen again, in any playlist.
- **In sync with YouTube:** **Sync with YouTube** on a playlist's page keeps it the same as one of your YouTube playlists: both ways, only from YouTube, or only to YouTube. It starts by adding what is missing and removes nothing. After that, added, removed and moved videos are carried over: from YouTube with the hourly sync or **Sync now**, and to YouTube after about 2 minutes, for 50 of the day's 10,000 units each. Those changes are on the **Edits** screen, where they can be undone. Removing more than 20 videos and over half of a playlist waits for your yes.
- **Real titles:** a film or TV episode is shown under its real title, with small links to IMDb, its parents guide, Apple TV and Wikipedia, and YouTube's title kept beside it. The app finds it by itself with free checks and, if the owner sets one up, an AI. Say a title yourself in a video's menu, look it up again, or go back to YouTube's; nothing changes on YouTube. The **Titles** screen lists what to review, what changed and what was not found. **Real titles** in a playlist's settings turns it off, or on for every video. Under **MediaTracker** on the **Account** screen, what you finish is marked watched there, and the owner's **Real titles** screen holds the keys and how each AI is asked; its models are listed by the service itself, every day. Everybody has those until they set their own under **AI keys and settings** on the **Titles** screen.
- **Notifications:** your phone is told when a playlist starts, stops or finishes, by [Pushover](https://pushover.net) or an iPB server. Enter your user key on the **Account** screen; the owner can set an app token for everyone, or each person uses their own. A pause is not told: a playlist counts as stopped after 10 minutes without playing on any device, or the time you choose. **Edit playlist** switches it off for one playlist.
- **Schedules and queues:** a schedule plays several playlists at one address, each for a time or from a time of day. Whole playlists can be queued behind the one that plays.
- **Library:** search and filter the videos from every channel you subscribe to.
- **Subscriptions and playlists:** synced from YouTube every hour, or on request. New uploads are found through YouTube's free channel feeds.
- **Playlist editing:** create, rename, delete and re-cover playlists; add, remove, reorder, move and copy videos, one or many at a time.
- **Clean-up:** remove duplicates, watched, deleted and old videos or Shorts; sort, shuffle, split and merge. You see the changes and what they cost before they are made.
- **Edits:** every change to playlists, subscriptions and likes is listed and can be undone. Large ones continue over several days when YouTube's daily limit is reached.
- **Find on YouTube:** search all of YouTube, see the videos you liked, like, subscribe, and unsubscribe from many channels at once.
- **My channel:** upload videos, edit their details and thumbnails, and answer comments. Comments need a separate permission from Google.
- **Managed playlists:** each has its own rules, daily time and pinned videos. Every refresh can be previewed, is logged with the reason for each change, and can be undone.
- **Today:** answer yes or no to videos from your YouTube homepage, and add new uploads the refresh left out. Both lists are ranked by what you watch, with a small nudge from trends in what you add and leave out.
- **History:** what you watched, day by day. Import the past from Google Takeout; the extension adds what is new.
- **Watch progress:** how much of each video and playlist you have watched.
- **Quota limits:** the owner can split Google's daily API units between people.
- **Accounts without signup:** people join through login links or invite links. Passwords and two-factor sign-in are optional.
- **API and MCP:** scripts and agents can use the app with an API key.

YouTube does not share Watch Later with apps, so it cannot be synced.

## Quick start

You need Python 3. The Docker image uses Python 3.14.

1. Run this once. It creates `.venv`, writes `config/config.yaml` and `config/secret.key`, then stops.

   ```bash
   scripts/run.sh
   ```

2. For local use over plain `http://`, set `server.secure_cookies: false` in `config/config.yaml`. Otherwise the browser drops the session cookie and signing in does nothing.

3. Start the server. The first start prints the owner's login link.

   ```bash
   scripts/run.sh
   ```

The app is at `http://127.0.0.1:24993` by default. To get another login link:

```bash
scripts/login.sh
```

On Windows, use `scripts\run.bat` and `scripts\login.bat`.

## Connect YouTube

The owner does this once for the whole server:

1. In [Google Cloud](https://console.cloud.google.com/), create a project and enable the **YouTube Data API v3**.
2. Set up the OAuth consent screen. If it stays in testing mode, add each person as a test user.
3. Create an OAuth client of type **Web application**. For its authorized redirect URI, use the one shown on the app's **YouTube setup** screen: the app's address followed by `/connections`.
4. Upload the downloaded `client_secret_....json` file on the **YouTube setup** screen.

Each person can then open **Connections** and press **Connect YouTube**. The first sync starts right away.

Google allows the whole server 10,000 API units a day, resetting at midnight Pacific time. A large first import may take several days; it continues where it left off.

## Browser extension

The extension works in Chrome, Edge and other Chromium browsers, version 116 or later.

1. On the **Connections** screen, download the extension and unzip it.
2. Open `chrome://extensions`, switch on **Developer mode**, press **Load unpacked** and choose the unzipped folder.
3. Press **Make a connection code** on the **Connections** screen, then paste the code into the extension's popup.

It records the videos played in that browser. Every half hour it also copies your YouTube history page, which covers your other devices. It also copies the list of videos on your YouTube homepage, for the **Today** screen. In the popup you can pause everything, or switch off either copy.

From version 1.5.0 it also switches Stable volume and Voice boost in the app's player, for the videos you set. With YouTube's watch history off, that needs version 1.6.0. Safari on iPad can do the same with a userscript: the **Connections** screen has the steps.

From version 1.7.0, a right click on a video or a Short on youtube.com opens a menu that adds it to a playlist, in the app or on YouTube: at the top, at the bottom, or where it fits the order the playlist is in. It also moves or removes a video that is in one already, makes a new playlist, and likes it. Hold Shift for the browser's own menu, or switch this one off in the popup.

Chrome does not update an unpacked extension by itself. For a new version, download it again, replace the folder's contents and press reload on `chrome://extensions`.

## Run with Docker

```bash
docker/run.sh
```

The first run builds the image, writes the config files and stops so you can review them. Run it again to start the container, and again after any change to the `docker:` settings.

| Script | What it does |
|---|---|
| `docker/login.sh` | Print a login link |
| `docker/logs.sh` | Follow the log |
| `docker/restart.sh` | Restart without rebuilding |
| `docker/update.sh` | Pull the latest code, rebuild and replace the container |
| `docker/restore.sh` | Restore a backup |
| `docker/rotate-key.sh` | Move to a new secret key |

The container's port is published on `127.0.0.1` only. To reach it from elsewhere, put an HTTPS reverse proxy or tunnel in front and set `server.public_url` to that address. The default proxy settings are for Cloudflare Tunnel; see `trust_proxy` in the config file for others.

### Listening for bad words

`docker/run.sh` also starts a second container, `<container>-worker`, which downloads the sound of a video, listens to it with [Whisper](https://github.com/SYSTRAN/faster-whisper) and deletes it again. It has no access to the database or the keys, and uses at most 4 CPUs and 6 GB of memory. Its speech models, about 700 MB, are downloaded with the first video. Without it the app works as before and says that it cannot listen. Downloading from YouTube is against its terms, and YouTube blocks it at times.

The owner or any person can enter a token from [Modal](https://modal.com) under **Bad words**. Their videos are then listened to there by a larger model, which is quicker and misses less, and which Modal charges them for.

## Configuration

All settings are in `config/config.yaml`; environment variables are not used. [config/config.example.yaml](config/config.example.yaml) lists every setting with its default and an explanation. Many can also be changed on the owner's Settings screen, and most take effect without a restart.

All text shown in the app is in [config/language.yaml](config/language.yaml).

## Data and backups

Outside Docker, data is kept in `~/.config/youtube-playlist-manager/`. With Docker, it is in `./data`. Change these with `server.app_dir` and `docker.data_dir`.

Accounts, YouTube sign-ins, subscriptions, playlists, their rules and changes, homepage suggestions and watch history are encrypted with `config/secret.key`. Public details of videos and channels are in a separate, unencrypted catalog.

A backup is made every day and the last 7 are kept, in the `backups` folder beside the data. To make one by hand:

```bash
scripts/run.sh manage backup
```

Backups do not include `secret.key`. **Keep a copy of it somewhere else: without it, neither the data nor the backups can be read.**

## API

- [HTTP API reference](config/api.md)
- [MCP tools](config/mcp.md), served at `POST /mcp`

Make a key on the Account screen and send it as `Authorization: Bearer <key>`.

## Development

| Path | Contents |
|---|---|
| `app/youtube/` | Google sign-in, the YouTube Data API, channel feeds and the quota ledger |
| `app/library/` | Video catalog, syncing, history, watch progress and homepage suggestions |
| `app/edits/` | Changes people ask for: planning, the queue, carrying them out and undoing them |
| `app/playlists/` | Managed playlists: rules, ranking, planning, applying and undoing refreshes |
| `app/routes/` | HTTP routes and MCP tools |
| `app/models/` | Accounts, sessions, keys and other stored records |
| `app/core/` | Config, database, encryption, jobs and other server internals |
| `static/` | The frontend: plain HTML, CSS and JavaScript with no build step |
| `extension/` | The browser extension |

Run `scripts/run.sh` again after changing Python code. Changes in `static/` only need a page reload.

Run the tests (the route tests are skipped unless `httpx2` is installed):

```bash
.venv/bin/python -m unittest discover app/tests
```

After adding or changing a route or MCP tool, regenerate the API reference and commit the result:

```bash
scripts/api_docs.sh
```
