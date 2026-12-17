# TikSave API

REST API for TikTok data and media as normalized JSON: 38 endpoints covering video, photo, and MP3 extraction, search, creator profiles and analytics, live rooms, short drama catalogs, transcripts, and follower lists.

[![API status](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.tiksave.web.id%2Fapi%2Fhealth&query=%24.status&label=api%20status)](https://api.tiksave.web.id/api/health)
[![OpenAPI](https://img.shields.io/badge/OpenAPI-3.0.3-6ba539)](https://api.tiksave.web.id/api/openapi.json)
[![npm](https://img.shields.io/npm/v/tiksave-api?label=npm&color=cb3837)](https://www.npmjs.com/package/tiksave-api)
[![JSR](https://jsr.io/badges/@tiksave/api)](https://jsr.io/@tiksave/api)
[![PyPI](https://img.shields.io/pypi/v/tiksave-api?label=PyPI&color=3775a9)](https://pypi.org/project/tiksave-api/)
[![Go Reference](https://pkg.go.dev/badge/github.com/miftahganz/Api-Tiksave/sdks/go.svg)](https://pkg.go.dev/github.com/miftahganz/Api-Tiksave/sdks/go)
[![License: MIT](https://img.shields.io/badge/license-MIT-zinc)](./LICENSE)

- Live gateway: https://api.tiksave.web.id
- API.market plans (all 38 endpoints): https://api.market/store/mxltic/tiktok-data-api
- Interactive docs (Scalar, signs requests in the browser): https://api.tiksave.web.id/openapi
- OpenAPI spec: https://api.tiksave.web.id/api/openapi.json
- Health and live metrics: https://api.tiksave.web.id/api/health

## What it handles

Inputs: TikTok share links (including `vt.tiktok.com` short links), video IDs, usernames, music IDs, hashtag names, search keywords, live room IDs, and drama IDs.

Media extraction covers watermark-free video playback with HTTP `Range` seeking, MP3 audio downloads with embedded ID3 metadata and cover art, and photo carousel downloads bundled as a single ZIP archive. Download responses list every quality variant with resolution, codec, format, and byte size in `data.qualities`, so clients can pick a smaller file. Media links in responses are short token URLs under `/api/m/{token}`, not raw CDN links, and they expire after two hours (`media_expires_at` in the response); request a fresh link by calling the same endpoint again.

Errors are consistent: English messages with a stable `error_code` you can branch on, for example `USER_NOT_FOUND`, `FOLLOWING_PRIVATE`, `VIDEO_REGION_RESTRICTED`, and `MEDIA_LINK_EXPIRED`, with matching HTTP status codes.

## Client SDKs

Zero-dependency client SDKs cover all 38 endpoints with typed helpers, in two modes. Without a key they run the free handshake path: device registration, session handshake, and HMAC-SHA256 signing handled for you, 22 core endpoints at 50 requests per day per IP (search and downloads share a 30 per day sub-quota), and premium endpoints return HTTP 403 with `error_code` `PREMIUM_ENDPOINT`. With an API.market key (`apiKey` in JS, `api_key` in Python, `NewMarketplaceClient` in Go) the same helpers call the marketplace gateway and all 38 endpoints are available under plan quotas. Errors expose `error_code`, `retry_after`, `quota_reset_at`, and `marketplace_url` as typed fields, and free-path quota headers are readable after each request. Version 0.1.3; see [CHANGELOG.md](./CHANGELOG.md).

| Platform | Package | Install | Docs |
| --- | --- | --- | --- |
| JavaScript / TypeScript | [`tiksave-api`](https://www.npmjs.com/package/tiksave-api) | `npm install tiksave-api` | [sdks/js](./sdks/js/README.md) |
| JSR (Deno / Bun / Edge) | [`@tiksave/api`](https://jsr.io/@tiksave/api) | `npx jsr add @tiksave/api` | [sdks/js](./sdks/js/README.md) |
| Python (3.9+) | [`tiksave-api`](https://pypi.org/project/tiksave-api/) | `pip install tiksave-api` | [sdks/python](./sdks/python/README.md) |
| Go (1.21+) | [`sdks/go`](https://pkg.go.dev/github.com/miftahganz/Api-Tiksave/sdks/go) | `go get github.com/miftahganz/Api-Tiksave/sdks/go` | [sdks/go](./sdks/go/README.md) |

```ts
// JS / TypeScript, free path
import { TikSaveClient } from 'tiksave-api';

const client = new TikSaveClient();
const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
const posts = await client.userPosts('mrbeast', { count: 10 });

// With an API.market key, premium helpers work too
const paid = new TikSaveClient({ apiKey: process.env.TIKSAVE_API_KEY });
const analytics = await paid.creatorAnalytics('mrbeast', { sampleSize: 30 });
const transcript = await paid.videoTranscript('7706755650570751262', { format: 'srt' });
```

```python
# Python, free path
import os

from tiksave import TikSaveClient

client = TikSaveClient()
video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
posts = client.user_posts("mrbeast", count=10)

# With an API.market key, premium helpers work too
paid = TikSaveClient(api_key=os.environ["TIKSAVE_API_KEY"])
analytics = paid.creator_analytics("mrbeast", sample_size=30)
transcript = paid.video_transcript("7706755650570751262", format="srt")
```

```go
// Go, free path
client := tiksave.NewClient("")
posts, err := client.UserPosts(context.Background(), "mrbeast", 10, "0")

// With an API.market key, premium helpers work too
paid := tiksave.NewMarketplaceClient(os.Getenv("TIKSAVE_API_KEY"))
analytics, err := paid.CreatorAnalytics(context.Background(), "mrbeast", 30)
transcript, err := paid.VideoTranscript(context.Background(), "7706755650570751262", "en", "srt")
```

## Quickstart

Protected `/api/*` routes need a short-lived session ticket plus HMAC-SHA256 request signing. The handshake is public and returns a session token and secret valid for 30 minutes.

```bash
# 1. Request a session ticket
curl -s -X POST https://api.tiksave.web.id/api/auth/handshake \
  -H "Content-Type: application/json" \
  -d '{"clientId":"tiksave_web","deviceId":"web_client"}'

# 2. Check gateway status (no signing needed)
curl -s https://api.tiksave.web.id/api/health
```

### Signing a request

Every protected call sends four headers:

| Header | Value |
| --- | --- |
| `x-tiksave-session` | Session token from the handshake |
| `x-tiksave-timestamp` | Unix epoch milliseconds |
| `x-tiksave-nonce` | Unique random value per request, for example a UUID |
| `x-tiksave-signature` | HMAC-SHA256 hex digest, keyed with the session secret |

The signed message is six lines joined by `\n`:

```text
METHOD
PATH
CANONICAL_QUERY
SHA256_HEX_OF_BODY
TIMESTAMP
NONCE
```

Example in Python, searching videos by keyword:

```python
import hashlib, hmac, json, time, urllib.request, uuid

BASE = "https://api.tiksave.web.id"

def post(path, body, headers=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)

ticket = post("/api/auth/handshake", {"clientId": "tiksave_web", "deviceId": "web_client"})["data"]

path = "/api/search/video"
body = {"keyword": "kucing", "count": 5, "cursor": 0, "region": "ID"}
raw = json.dumps(body, separators=(",", ":")).encode()
ts, nonce = str(int(time.time() * 1000)), str(uuid.uuid4())
message = "\n".join(["POST", path, "", hashlib.sha256(raw).hexdigest(), ts, nonce])
signature = hmac.new(ticket["session_secret"].encode(), message.encode(), hashlib.sha256).hexdigest()

result = post(path, body, {
    "x-tiksave-session": ticket["session_token"],
    "x-tiksave-timestamp": ts,
    "x-tiksave-nonce": nonce,
    "x-tiksave-signature": signature,
})
print(result["code"])
```

Prefer not to sign by hand? The interactive docs at [api.tiksave.web.id/openapi](https://api.tiksave.web.id/openapi) sign requests automatically in the browser.

## Endpoints

38 data endpoints in the current OpenAPI spec, grouped by job, plus session, health, and media-token routes. Endpoints marked **Premium** need an API.market key; the other 22 are the free core set.

### Media and downloads

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/download` | Extract video, photo slides, and music metadata, with quality variants and byte sizes |
| `POST` | `/api/video/transcript` | Video transcript with timestamps, exportable as SRT or VTT **Premium** |
| `GET` | `/api/download/audio` | Download MP3 with embedded ID3v2 tags and cover art |
| `GET` | `/api/download/photos` | Download photo carousel as ZIP archive |
| `GET` | `/api/m/{token}` | Stream media token URL with HTTP Range support |

### Search and discovery

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/search/video` | Search TikTok video posts |
| `POST` | `/api/search/photo` | Search TikTok photo and carousel posts |
| `POST` | `/api/search/general` | Search TikTok top and general feed |
| `POST` | `/api/search/user` | Search creator accounts |
| `POST` | `/api/search/suggest` | Keyword autocomplete suggestions |
| `POST` | `/api/explore` | Browse category explore feed |
| `POST` | `/api/recommend` | Fetch regional For You feed |
| `POST` | `/api/related` | List related videos for an item |

### Creators and social

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/user/detail` | Fetch creator profile, bio, secUid, and stats |
| `POST` | `/api/user/posts` | List creator published posts |
| `POST` | `/api/user/reposts` | List creator reposted videos |
| `POST` | `/api/user/favorites` | List creator public favorite videos |
| `POST` | `/api/user/story` | List creator active stories |
| `POST` | `/api/user/playlists` | List creator public playlists (mixes) |
| `POST` | `/api/user/followers` | List followers, one page of 30 per request **Premium** |
| `POST` | `/api/user/following` | List following, one page of 30 per request **Premium** |
| `POST` | `/api/user/suggested` | List suggested accounts for a creator **Premium** |
| `POST` | `/api/playlist/posts` | List videos inside a creator playlist or mix |
| `POST` | `/api/comments` | List top-level comments for a post |
| `POST` | `/api/comment/replies` | List replies for a comment |

### Creator analytics (**Premium**)

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/analytics/creator` | Engagement rate, consistency, best posting time, and trend computed from recent posts **Premium** |

### Live (**Premium**)

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/live/search` | Search live rooms by keyword |
| `POST` | `/api/live/feed` | Live discovery feed |
| `POST` | `/api/live/detail` | Live room detail |
| `POST` | `/api/live/check-alive` | Check whether a room is still live |
| `POST` | `/api/live/ranklist` | Top viewers of a live room |
| `POST` | `/api/live/gifts` | Live gift catalog |

### Short drama (**Premium**)

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/drama/categories` | Drama category list, localized |
| `POST` | `/api/drama/list` | Themed drama list for a region |
| `POST` | `/api/drama/detail` | Drama detail and episode count |
| `POST` | `/api/drama/episodes` | Episode list for a drama |
| `POST` | `/api/drama/recommendations` | Recommended dramas |

### Music and hashtags

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/music/detail` | Fetch sound and music metadata |
| `POST` | `/api/music/posts` | List posts using a sound or music ID |
| `POST` | `/api/hashtag/detail` | Fetch hashtag and challenge metadata |
| `POST` | `/api/hashtag/posts` | List posts under a hashtag or challenge_id |

### Session and health

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/device/register` | Issue a signed `device_id` and `device_token` for per-device quotas |
| `POST` | `/api/auth/handshake` | Issue HMAC session ticket |
| `GET` | `/api/health` | Service status and average latency |

Request and response schemas for every operation live in the [OpenAPI spec](https://api.tiksave.web.id/api/openapi.json).

## Free path, premium endpoints, and rate limits

Two ways in:

- **Free handshake path** (what the SDKs use): the 22 core endpoints, 50 requests per day per IP, with search and download endpoints sharing a tighter sub-quota of 30 per day per IP. Quotas use a fixed 24-hour window starting at your first request in the window.
- **API.market plans**: all 38 endpoints, including the 16 premium ones (live, drama, transcript, creator analytics, followers/following/suggested), with plan quotas instead of the free limits. Get a key at https://api.market/store/mxltic/tiktok-data-api. The landing page and Scalar docs can demo premium endpoints within a small per-IP daily demo limit.

| Scope | Limit |
| --- | --- |
| Free path total | 50 requests / day per IP (`FREE_QUOTA_EXCEEDED`) |
| Free path search + downloads | 30 requests / day per IP (`FREE_HEAVY_QUOTA_EXCEEDED`) |
| Registered device (`device_token`) | 45 requests / minute per device (90 / min IP cap) |
| Unregistered session | 30 requests / minute per IP |
| Device registration | 10 requests / minute per IP |
| Media proxy (`/api/m/*`) | 180 requests / minute per IP |

Responses include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` headers for the per-minute limit, plus `X-Free-Quota-Limit`, `X-Free-Quota-Remaining`, and `X-Free-Quota-Reset` (Unix seconds) on free-path data requests. Requests exceeding a limit receive HTTP `429` with a `Retry-After` header; daily-quota errors also carry `quota_reset_at`. Premium endpoints on the free path receive HTTP `403` with `error_code` `PREMIUM_ENDPOINT`.

## Known limits

- Upstream failures return a clear English error with a stable `error_code` and a matching HTTP status, for example `UPSTREAM_EMPTY` or `UPSTREAM_TIMEOUT` with `503`. Retry transient errors with backoff instead of hammering; a fresh handshake is cheap if the ticket expired.
- Media links expire after two hours. On `MEDIA_LINK_EXPIRED`, call the original endpoint again with the same item ID to get a fresh link.
- Transcripts depend on caption tracks TikTok generated for the video. Not every video has one; the response says `has_transcript: false` instead of failing. Automatic captions can be inaccurate.
- Creator analytics is computed from a sample of recent posts, not official TikTok analytics. The response states the sample it used.
- Premium endpoints called through the free handshake path return `403 PREMIUM_ENDPOINT`; that is a plan boundary, not a transient error, so do not retry it. Daily free quotas return `429 FREE_QUOTA_EXCEEDED` or `FREE_HEAVY_QUOTA_EXCEEDED` with `retry_after` and `quota_reset_at`.
- Session tickets expire after 30 minutes. Re-run the handshake instead of reusing an old signature.
- There is no dedicated search-by-sound endpoint yet. Search videos first, take the music ID from a result, then call `/api/music/posts`.

## Stack

- Rust and Axum for the HTTP server, request routing, and range-enabled media streaming
- Astro and Tailwind CSS for the static web console and documentation pages
- OpenAPI 3.0 and Scalar for interactive endpoint testing

## Pages and policies

- [About](https://api.tiksave.web.id/about)
- [Terms of Service](https://api.tiksave.web.id/tos)
- [Privacy Policy](https://api.tiksave.web.id/privacy)

## Repository

Documentation home for the public API: [github.com/miftahganz/Api-Tiksave](https://github.com/miftahganz/Api-Tiksave).
