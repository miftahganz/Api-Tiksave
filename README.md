# TikSave API

REST API for extracting TikTok video streams, photo carousels, MP3 audio, creator profiles, comments, playlists, and search results.

- Live gateway: https://api.tiksave.web.id
- Interactive API docs: https://api.tiksave.web.id/openapi
- OpenAPI 3.0 spec: https://api.tiksave.web.id/api/openapi
- Service health: https://api.tiksave.web.id/api/health

## What the API handles

TikSave accepts TikTok share links (including `vt.tiktok.com` short links), video IDs, usernames, music IDs, hashtag names, and search keywords, then returns normalized JSON responses.

Media extraction covers watermark-free video playback with HTTP `Range` seeking, MP3 audio downloads with embedded ID3 metadata and cover art, and photo carousel downloads bundled as a single ZIP archive.

## Quickstart

Start a session ticket with `/api/auth/handshake`, or test endpoints directly from the web interface at [api.tiksave.web.id](https://api.tiksave.web.id) and the [Scalar API reference](https://api.tiksave.web.id/openapi).

```bash
# Request a session ticket
curl -s -X POST https://api.tiksave.web.id/api/auth/handshake \
  -H "Content-Type: application/json" \
  -d '{"deviceId":"cli"}'

# Check gateway status and live metrics
curl -s https://api.tiksave.web.id/api/health
```

Protected `/api/*` routes require short-lived session tickets and request signing headers (`x-tiksave-timestamp`, `x-tiksave-nonce`, `x-tiksave-session`, `x-tiksave-signature`). The interactive docs at `/openapi` sign requests automatically in the browser so you can inspect live payloads without manual header setup.

## Endpoints

### Media and downloads

| Method | Path | Description |
| --- | --- | --- |
| `POST` / `GET` | `/api/download` | Resolve a TikTok URL or item ID into video streams, audio, cover art, and author metadata |
| `GET` | `/api/download/audio` | Download MP3 audio with ID3 tags and embedded cover image |
| `GET` | `/api/download/photos` | Download a photo carousel as a ZIP archive |
| `POST` / `GET` | `/api/comments` | Fetch top-level comments for a post |
| `POST` / `GET` | `/api/comment/replies` | Fetch replies for a specific comment |
| `POST` / `GET` | `/api/related` | Fetch related posts for a given item ID |

### Search and discovery

| Method | Path | Description |
| --- | --- | --- |
| `POST` / `GET` | `/api/search/video` | Search video posts by keyword with cursor pagination |
| `POST` / `GET` | `/api/search/photo` | Search photo carousels by keyword |
| `POST` / `GET` | `/api/search/general` | Run a mixed search across videos, carousels, and users |
| `POST` / `GET` | `/api/search/user` | Search creator accounts |
| `POST` / `GET` | `/api/search/suggest` | Retrieve search autocomplete suggestions |
| `POST` / `GET` | `/api/explore` | Browse category explore feeds |
| `POST` / `GET` | `/api/recommend` | Fetch regional recommendation feeds |

### Creators, playlists, music, and hashtags

| Method | Path | Description |
| --- | --- | --- |
| `POST` / `GET` | `/api/user/detail` | Fetch profile stats, bio, avatar, and `secUid` |
| `POST` / `GET` | `/api/user/posts` | List a creator's published posts |
| `POST` / `GET` | `/api/user/reposts` | List posts reposted by a creator |
| `POST` / `GET` | `/api/user/favorites` | List a creator's public favorited posts |
| `POST` / `GET` | `/api/user/story` | Fetch active stories for a creator |
| `POST` / `GET` | `/api/user/playlists` | List playlists created by a user |
| `POST` / `GET` | `/api/playlist/posts` | List items inside a playlist by `mix_id` |
| `POST` / `GET` | `/api/music/detail` | Retrieve sound metadata from a music ID or share link |
| `POST` / `GET` | `/api/music/posts` | List posts using a specific sound |
| `POST` / `GET` | `/api/hashtag/detail` | Fetch hashtag metadata and view counts |
| `POST` / `GET` | `/api/hashtag/posts` | List posts tagged with a hashtag |

## Stack

- Rust and Axum for the HTTP server, request routing, and range-enabled media streaming
- Astro and Tailwind CSS for the static web console and documentation pages
- OpenAPI 3.0 and Scalar for interactive endpoint testing

## Pages and policies

- [About](https://api.tiksave.web.id/about)
- [Terms of Service](https://api.tiksave.web.id/tos)
- [Privacy Policy](https://api.tiksave.web.id/privacy)

## Repository

Source and documentation home for the public docs repo: [github.com/miftahganz/api-tiksave](https://github.com/miftahganz/api-tiksave).
