# tiksave-api

Python client for the [TikSave API](https://api.tiksave.web.id), a TikTok data API with 38 endpoints: search, profiles, posts, comments, downloads with quality variants, live rooms, short drama, transcripts, creator analytics, and follower lists. No dependencies, Python 3.9+ standard library only.

- Docs: https://api.tiksave.web.id/openapi
- OpenAPI spec: https://api.tiksave.web.id/api/openapi.json
- Credit API keys: https://tiksave.web.id/akun
- API.market plans: https://api.market/store/mxltic/tiktok-data-api
- Repository: https://github.com/miftahganz/Api-Tiksave

## Install

```bash
pip install tiksave-api
```

## Three ways in

**Credit API key (primary).** Create an account at https://tiksave.web.id/akun, make a key (`ts_live_...`), and top up credit. The client sends the key as the `x-api-key` header to api.tiksave.web.id: all 38 endpoints, premium included, 1 credit per successful request, credit does not expire. Packs: 1,000 credits Rp25,000; 3,500 credits Rp75,000; 10,000 credits Rp199,000. Keys can carry their own per-minute rate limit, endpoint permissions, credit limit, and expiry.

**API.market key.** All 38 endpoints, plan quotas instead of credit. Get a key at https://api.market/store/mxltic/tiktok-data-api. Plans at the time of writing: Free trial 100 calls for 7 days, Pro $9.99 for 2,500 calls per month, Ultra $29.99 for 10,000, Mega $59.99 for 25,000, pay as you go $0.007 per call.

**Free handshake path (deprecated).** No key: the client registers a device, runs the handshake, and signs requests with HMAC-SHA256. It covers the 22 core endpoints at 50 requests per day per IP, search and downloads sharing a 30 per day sub-quota, and premium endpoints return HTTP 403 with `error_code` `PREMIUM_ENDPOINT`. This path will be retired. Constructing a client with no key raises a `DeprecationWarning` with the migration steps: create an account, make a key, pass it as `api_key`.

```python
import os

from tiksave import TikSaveClient, TikSaveError

# Credit API key (primary), premium endpoints included
client = TikSaveClient(api_key=os.environ["TIKSAVE_API_KEY"])  # ts_live_...
search = client.search_video("kucing", count=5)
print("search code", search["code"])

# API.market key instead
paid = TikSaveClient(marketplace_key=os.environ["TIKSAVE_MARKETPLACE_KEY"])

try:
    video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
    for variant in video["data"].get("qualities", []):
        print(variant.get("label"), variant.get("size_bytes"))

    transcript = client.video_transcript(
        "7706755650570751262", language="en", format="srt"
    )
    print((transcript["data"].get("content") or "")[:200])

    analytics = client.creator_analytics("mrbeast", sample_size=30)
    print(analytics["data"]["engagement"]["engagement_rate_percent"])

    followers = client.user_followers("mrbeast", count=30)
    print(len(followers["data"].get("users", [])))
except TikSaveError as err:
    print(f"HTTP {err.status} ({err.code}): {err}")
    if err.is_invalid_api_key:
        print("Check your key at https://tiksave.web.id/akun")
    if err.is_premium_endpoint:
        print("Get a key:", err.marketplace_url)
    if err.is_quota_exceeded:
        print("Retry after seconds:", err.retry_after)
```

Runnable versions live in [`examples/`](./examples).

## Configuration

| Parameter | Default | Notes |
| --- | --- | --- |
| `api_key` | `""` | Credit API key (`ts_live_...`). A key without that prefix is treated as an API.market key, as in 0.1.x. |
| `marketplace_key` | `""` | API.market key. Setting it switches to the marketplace gateway. |
| `base_url` | direct gateway, or marketplace gateway with `marketplace_key` | Override only for testing. |
| `device_id` | `""` | Deprecated handshake device identifier. |
| `device_token` | `""` | Cached token from `/api/device/register`. |
| `client_id` | `"tiksave_py"` | Application identifier sent at handshake. |
| `platform` | `"python"` | Platform label sent at handshake. |
| `timeout` | `30.0` | HTTP timeout in seconds. |

## Methods

All 38 endpoints have helpers. Premium means a credit or API.market key is required; the deprecated handshake path returns 403 for those.

### Media and comments

| Method | Endpoint |
| --- | --- |
| `download(url_or_id, fresh=False)` | `POST /api/download` |
| `comments(aweme_id_or_url, count=20, cursor=0)` | `POST /api/comments` |
| `comment_replies(item_id, comment_id, count=20, cursor=0)` | `POST /api/comment/replies` |
| `related(item_id, count=12)` | `POST /api/related` |
| `download_audio(url_or_id)` | MP3 bytes with ID3 tags, credit or handshake mode |
| `download_photos(item_id_or_url, include_audio=False)` | Photo ZIP bytes, credit or handshake mode |
| `download_audio_url(url_or_id)` | Signed MP3 URL, deprecated handshake only |
| `download_photos_url(item_id_or_url, include_audio=False)` | Signed photo ZIP URL, deprecated handshake only |

Download responses list quality variants in `data.qualities` with resolution, codec, format, and `size_bytes`, so you can pick a smaller file before downloading. Media links expire after two hours (`media_expires_at`). On `MEDIA_LINK_EXPIRED`, call `download` again with the item ID for a fresh link.

### Search and discovery

| Method | Endpoint |
| --- | --- |
| `search_video(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/video` |
| `search_photo(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/photo` |
| `search_general(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/general` |
| `search_user(keyword, count=12, cursor=0, region="ID")` | `POST /api/search/user` |
| `search_suggest(keyword, region="ID")` | `POST /api/search/suggest` |
| `explore(count=12, cursor=0, category="trending", region="ID")` | `POST /api/explore` |
| `recommend(count=12, region="ID")` | `POST /api/recommend` |

Search is best effort against TikTok upstream. A page can return fewer items than `count`, and transient upstream failures return 503 with an `UPSTREAM_` error code. Retry those with backoff.

### Creators and playlists

| Method | Endpoint |
| --- | --- |
| `user_detail(username, sec_uid=None)` | `POST /api/user/detail` |
| `user_posts(username, count=16, cursor="0", sec_uid=None)` | `POST /api/user/posts` |
| `user_reposts(username, count=16, cursor="0", sec_uid=None)` | `POST /api/user/reposts` |
| `user_favorites(username, count=16, cursor="0", sec_uid=None)` | `POST /api/user/favorites` |
| `user_story(username, count=10, cursor="0", sec_uid=None)` | `POST /api/user/story` |
| `user_playlists(username, count=20, cursor="0", sec_uid=None)` | `POST /api/user/playlists` |
| `playlist_posts(mix_id, count=20, cursor="0", region="ID")` | `POST /api/playlist/posts` |

Pass a username, or a secUid starting with `MS4w`, or set `sec_uid`.

### Music and hashtags

| Method | Endpoint |
| --- | --- |
| `music_detail(music_id, region="ID")` | `POST /api/music/detail` |
| `music_posts(music_id, count=20, cursor="0", region="ID")` | `POST /api/music/posts` |
| `hashtag_detail(hashtag, region="ID")` | `POST /api/hashtag/detail` |
| `hashtag_posts(hashtag="", count=20, cursor="0", region="ID", challenge_id=None)` | `POST /api/hashtag/posts` |

The music ID comes from `music_info.id` in a post or download response, not from a media proxy URL.

### Premium

| Method | Endpoint |
| --- | --- |
| `video_transcript(item_id_or_url, language=None, format="json", fresh=False)` | `POST /api/video/transcript` |
| `creator_analytics(username, sample_size=30, fresh=False)` | `POST /api/analytics/creator` |
| `user_followers(username="", count=30, min_cursor="0", sec_uid=None)` | `POST /api/user/followers` |
| `user_following(username="", count=30, min_cursor="0", sec_uid=None)` | `POST /api/user/following` |
| `user_suggested(username="", count=30, user_id=None)` | `POST /api/user/suggested` |
| `live_search(keyword, count=12, cursor=0)` | `POST /api/live/search` |
| `live_feed()` | `POST /api/live/feed` |
| `live_detail(room_id)` | `POST /api/live/detail` |
| `live_check_alive(room_id)` | `POST /api/live/check-alive` |
| `live_ranklist(room_id, anchor_id=None)` | `POST /api/live/ranklist` |
| `live_gifts()` | `POST /api/live/gifts` |
| `drama_categories(language="id")` | `POST /api/drama/categories` |
| `drama_list(count=20, cursor="0", language="id", store_region="ID", theme_type="10")` | `POST /api/drama/list` |
| `drama_detail(drama_id, language="id")` | `POST /api/drama/detail` |
| `drama_episodes(drama_id, count=24, cursor="0", language="id", store_region="ID")` | `POST /api/drama/episodes` |
| `drama_recommendations(drama_id, count=20, cursor="0", language="id", store_region="ID", author_uid=None)` | `POST /api/drama/recommendations` |

Limits stated plainly: transcripts depend on caption tracks TikTok generated, automatic captions can be inaccurate, and `has_transcript: false` is a normal response. Creator analytics is computed from a sample of recent posts, not official TikTok analytics. Drama is an Indonesia-region catalog with Indonesian or English metadata; episode lists carry no media links, so use `download` with an episode item ID. Follower and following lists return one page of 30 per request, and private lists return 403 `FOLLOWING_PRIVATE`. Live rooms can end at any time.

### Low level

| Method | Notes |
| --- | --- |
| `request(method, path, body=None, query=None)` | Any endpoint, keyed or signed to match the client mode. |
| `mode` | `"credit"`, `"marketplace"`, or `"handshake"`. |
| `signed_url(path, query)` | Signed GET URL, deprecated handshake only. |
| `health()` | Gateway status. |
| `last_quota` | Daily quota headers from the latest handshake-path response. |
| `PREMIUM_ENDPOINTS` | The 16 premium paths. |

## Errors

Failures raise `TikSaveError` with English messages and fields you can branch on:

| Field | Meaning |
| --- | --- |
| `status` | HTTP status. |
| `code` / `error_code` | Stable code, for example `USER_NOT_FOUND`, `PREMIUM_ENDPOINT`, `FREE_QUOTA_EXCEEDED`. |
| `retry_after` | Seconds to wait on 429. |
| `quota_reset_at` | Unix seconds when the daily free quota resets. |
| `quota_limit` | Daily limit that was hit. |
| `marketplace_url` | Where to get a key, on premium errors. |
| `is_invalid_api_key` | True for 401 `INVALID_API_KEY`: wrong, disabled, or expired credit key. |
| `is_premium_endpoint` | True for 403 `PREMIUM_ENDPOINT`. Do not retry; get a key. |
| `is_quota_exceeded` | True for daily quota 429s. Wait for `retry_after`. |
| `body` | Raw error body. |

## License

MIT
