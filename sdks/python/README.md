# tiksave-api

Zero-dependency Python client for [TikSave API](https://api.tiksave.web.id). Built on the Python 3.9+ standard library (`urllib`, `hmac`, `hashlib`).

- Live gateway: https://api.tiksave.web.id
- Interactive API docs: https://api.tiksave.web.id/openapi
- OpenAPI 3.0 spec: https://api.tiksave.web.id/api/openapi.json
- Repository: https://github.com/miftahganz/Api-Tiksave

## Installation

```bash
pip install tiksave-api
```

## Quickstart

```python
from tiksave import TikSaveClient, TikSaveError

client = TikSaveClient()

try:
    video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
    posts = client.user_posts("mrbeast", count=10)
    search = client.search_video("kucing", count=5)
    audio_url = client.download_audio_url("https://vt.tiktok.com/ZSGAgYpyv/")

    print(video["code"], len(posts["data"]["videos"]), audio_url)
except TikSaveError as err:
    print(f"HTTP {err.status} ({err.code}): {err}")
```

## Client configuration

```python
client = TikSaveClient(
    base_url="https://api.tiksave.web.id",
    client_id="my_python_bot",
    platform="python",
    device_id="",
    device_token="",
    timeout=30.0,
)
```

| Parameter | Default | Description |
| --- | --- | --- |
| `base_url` | `https://api.tiksave.web.id` | Gateway base URL |
| `device_id` | `""` | Optional client device identifier |
| `device_token` | `""` | Cached token from `/api/device/register` |
| `client_id` | `"tiksave_py"` | Application identifier |
| `platform` | `"python"` | Client platform label |
| `timeout` | `30.0` | HTTP request timeout in seconds |

## Methods and endpoints

### Media, comments, and related

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `download(url_or_id)` | `POST /api/download` | TikTok URL, short link, or item ID |
| `download_audio_url(url_or_id)` | `GET /api/download/audio` | Returns a signed MP3 download URL |
| `download_photos_url(item_id_or_url, include_audio=False)` | `GET /api/download/photos` | Returns a signed ZIP download URL |
| `comments(url_or_id, count=20, cursor=0)` | `POST /api/comments` | `url_or_id`, `count`, `cursor` |
| `comment_replies(item_id, comment_id, count=20, cursor=0)` | `POST /api/comment/replies` | `item_id`, `comment_id`, `count`, `cursor` |
| `related(item_id, count=12)` | `POST /api/related` | `item_id`, `count` |

### Search and discovery

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `search_video(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/video` | `keyword`, `count`, `cursor`, `region` |
| `search_photo(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/photo` | `keyword`, `count`, `cursor`, `region` |
| `search_general(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/general` | `keyword`, `count`, `cursor`, `region` |
| `search_user(keyword, count=12, cursor=0)` | `POST /api/search/user` | `keyword`, `count`, `cursor` |
| `search_suggest(keyword)` | `POST /api/search/suggest` | Autocomplete query string |
| `explore(count=12, category="trending", region="ID")` | `POST /api/explore` | `count`, `category`, `region` |
| `recommend(count=12, region="ID")` | `POST /api/recommend` | `count`, `region` |

### Creators, playlists, music, and hashtags

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `user_detail(unique_id)` | `POST /api/user/detail` | Username or `secUid` |
| `user_posts(unique_id, count=16, cursor="0")` | `POST /api/user/posts` | `unique_id`, `count`, `cursor` |
| `user_reposts(unique_id, count=16, cursor="0")` | `POST /api/user/reposts` | `unique_id`, `count`, `cursor` |
| `user_favorites(unique_id, count=16, cursor="0")` | `POST /api/user/favorites` | `unique_id`, `count`, `cursor` |
| `user_story(unique_id, count=10, cursor="0")` | `POST /api/user/story` | `unique_id`, `count`, `cursor` |
| `user_playlists(unique_id, count=20, cursor="0")` | `POST /api/user/playlists` | `unique_id`, `count`, `cursor` |
| `playlist_posts(mix_id, count=20, cursor="0")` | `POST /api/playlist/posts` | `mix_id`, `count`, `cursor` |
| `music_detail(music_id_or_url, region="ID")` | `POST /api/music/detail` | Music ID or share URL, `region` |
| `music_posts(music_id_or_url, count=20, cursor="0", region="ID")` | `POST /api/music/posts` | `music_id_or_url`, `count`, `cursor`, `region` |
| `hashtag_detail(hashtag, region="ID")` | `POST /api/hashtag/detail` | Hashtag name without `#`, `region` |
| `hashtag_posts(hashtag, count=20, cursor="0", region="ID")` | `POST /api/hashtag/posts` | `hashtag`, `count`, `cursor`, `region` |

### System and low-level helpers

| Method | Endpoint | Description |
| --- | --- | --- |
| `health()` | `GET /api/health` | Gateway status, uptime, and live metrics |
| `request(method, path, body=None, query=None)` | Any `/api/*` | Send a signed request to any endpoint |
| `signed_url(path, query)` | Any `GET /api/*` | Generate a signed URL with query auth params |

## Authentication and rate limits

The client handles authentication automatically:

1. Registers a device via `POST /api/device/register` when `device_token` is empty.
2. Exchanges the device token at `POST /api/auth/handshake` for a 30-minute session ticket.
3. Signs every request with HMAC-SHA256 (`x-tiksave-timestamp`, `x-tiksave-nonce`, `x-tiksave-session`, `x-tiksave-signature`) and refreshes expired sessions automatically.

Gateway rate limits:

| Scope | Limit |
| --- | --- |
| Registered device (`device_token`) | 45 requests / minute per device (90 / min IP cap) |
| Unregistered session | 30 requests / minute per IP |
| Device registration | 10 requests / minute per IP |
| Media proxy (`/api/m/*`) | 180 requests / minute per IP |
| Free path total | 100 requests / day per IP |
| Free path search + downloads | 30 requests / day per IP |

When a limit is exceeded, the gateway returns HTTP `429` (`RATE_LIMIT_EXCEEDED`), and `TikSaveError.retry_after` holds the wait duration in seconds.

The SDK runs on the free handshake path: 22 core endpoints. Premium endpoints (live, drama, transcript, creator analytics, followers/following/suggested) need an API.market key (https://api.market/store/mxltic/tiktok-data-api) and return HTTP `403` with `error_code` `PREMIUM_ENDPOINT` here. Daily free quotas return HTTP `429` with `FREE_QUOTA_EXCEEDED` or `FREE_HEAVY_QUOTA_EXCEEDED` and a `retry_after` wait.

## License

MIT
