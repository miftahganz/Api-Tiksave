# TikSave API

REST API for extracting TikTok video streams, photo carousels, MP3 audio, creator profiles, comments, playlists, and search results as normalized JSON.

[![API status](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.tiksave.web.id%2Fapi%2Fhealth&query=%24.status&label=api%20status)](https://api.tiksave.web.id/api/health)
[![OpenAPI](https://img.shields.io/badge/OpenAPI-3.0.3-6ba539)](https://api.tiksave.web.id/api/openapi.json)
[![npm](https://img.shields.io/npm/v/tiksave-api?label=npm&color=cb3837)](https://www.npmjs.com/package/tiksave-api)
[![JSR](https://jsr.io/badges/@tiksave/api)](https://jsr.io/@tiksave/api)
[![PyPI](https://img.shields.io/pypi/v/tiksave-api?label=PyPI&color=3775a9)](https://pypi.org/project/tiksave-api/)
[![Go Reference](https://pkg.go.dev/badge/github.com/miftahganz/Api-Tiksave/sdks/go.svg)](https://pkg.go.dev/github.com/miftahganz/Api-Tiksave/sdks/go)
[![License: MIT](https://img.shields.io/badge/license-MIT-zinc)](./LICENSE)

- Live gateway: https://api.tiksave.web.id
- Interactive docs (Scalar, signs requests in the browser): https://api.tiksave.web.id/openapi
- OpenAPI spec: https://api.tiksave.web.id/api/openapi.json
- Health and live metrics: https://api.tiksave.web.id/api/health

## What it handles

Inputs: TikTok share links (including `vt.tiktok.com` short links), video IDs, usernames, music IDs, hashtag names, and search keywords.

Media extraction covers watermark-free video playback with HTTP `Range` seeking, MP3 audio downloads with embedded ID3 metadata and cover art, and photo carousel downloads bundled as a single ZIP archive. Media links in responses are short token URLs under `/api/m/{token}`, not raw CDN links.

## Client SDKs

Zero-dependency client SDKs handle device registration (`/api/device/register`), session handshake, token refresh, and HMAC-SHA256 request signing automatically.

| Platform | Package | Install | Docs |
| --- | --- | --- | --- |
| JavaScript / TypeScript | [`tiksave-api`](https://www.npmjs.com/package/tiksave-api) | `npm install tiksave-api` | [sdks/js](./sdks/js/README.md) |
| JSR (Deno / Bun / Edge) | [`@tiksave/api`](https://jsr.io/@tiksave/api) | `npx jsr add @tiksave/api` | [sdks/js](./sdks/js/README.md) |
| Python (3.9+) | [`tiksave-api`](https://pypi.org/project/tiksave-api/) | `pip install tiksave-api` | [sdks/python](./sdks/python/README.md) |
| Go (1.21+) | [`sdks/go`](https://pkg.go.dev/github.com/miftahganz/Api-Tiksave/sdks/go) | `go get github.com/miftahganz/Api-Tiksave/sdks/go` | [sdks/go](./sdks/go/README.md) |

```ts
// JS / TypeScript
import { TikSaveClient } from 'tiksave-api';

const client = new TikSaveClient();
const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
const posts = await client.userPosts('mrbeast', { count: 10 });
```

```python
# Python
from tiksave import TikSaveClient

client = TikSaveClient()
video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
posts = client.user_posts("mrbeast", count=10)
```

```go
// Go
client := tiksave.NewClient("")
posts, err := client.UserPosts(context.Background(), "mrbeast", 10, "0")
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

27 operations in the current OpenAPI spec, grouped by job.

### Session and health

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/device/register` | Issue a signed `device_id` and `device_token` for per-device quotas |
| `POST` | `/api/auth/handshake` | Issue HMAC session ticket |
| `GET` | `/api/health` | Service status, uptime, and live gateway metrics |

### Media and downloads

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/download` | Extract HD video, photo slides, and music metadata |
| `GET` | `/api/download/audio` | Download MP3 with embedded ID3v2 tags and cover art |
| `GET` | `/api/download/photos` | Download photo carousel as ZIP archive |
| `GET` | `/api/m/{token}` | Stream media token URL with HTTP Range support |
| `POST` | `/api/comments` | List top-level comments for a post |
| `POST` | `/api/comment/replies` | List replies for a comment |
| `POST` | `/api/related` | List related videos for an item |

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

### Creators, playlists, music, and hashtags

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/user/detail` | Fetch creator profile, bio, secUid, and stats |
| `POST` | `/api/user/posts` | List creator published posts |
| `POST` | `/api/user/reposts` | List creator reposted videos |
| `POST` | `/api/user/favorites` | List creator public favorite videos |
| `POST` | `/api/user/story` | List creator active stories |
| `POST` | `/api/user/playlists` | List creator public playlists (mixes) |
| `POST` | `/api/playlist/posts` | List videos inside a creator playlist or mix |
| `POST` | `/api/music/detail` | Fetch sound and music metadata |
| `POST` | `/api/music/posts` | List posts using a sound or music ID |
| `POST` | `/api/hashtag/detail` | Fetch hashtag and challenge metadata |
| `POST` | `/api/hashtag/posts` | List posts under a hashtag or challenge_id |

Request and response schemas for every operation live in the [OpenAPI spec](https://api.tiksave.web.id/api/openapi.json).

## Rate limits

| Scope | Limit |
| --- | --- |
| Registered device (`device_token`) | 45 requests / minute per device (90 / min IP cap) |
| Unregistered session | 30 requests / minute per IP |
| Device registration | 10 requests / minute per IP |
| Media proxy (`/api/m/*`) | 180 requests / minute per IP |

Responses include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` headers. Requests exceeding the limit receive HTTP `429` (`RATE_LIMIT_EXCEEDED`) with a `Retry-After` header.

## Known limits

- Search endpoints can return `502` when the upstream is saturated. Retry with backoff instead of hammering; a fresh handshake is cheap if the ticket expired.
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
