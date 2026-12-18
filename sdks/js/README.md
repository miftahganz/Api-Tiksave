# tiksave-api

TypeScript and JavaScript client for the [TikSave API](https://api.tiksave.web.id), a TikTok data API with 38 endpoints: search, profiles, posts, comments, downloads with quality variants, live rooms, short drama, transcripts, creator analytics, and follower lists. No dependencies. Runs on Node.js 18+, Deno, Bun, browsers, and Cloudflare Workers with native `fetch` and WebCrypto.

- Docs: https://api.tiksave.web.id/openapi
- OpenAPI spec: https://api.tiksave.web.id/api/openapi.json
- Credit API keys: https://tiksave.web.id/akun
- API.market plans: https://api.market/store/mxltic/tiktok-data-api
- Repository: https://github.com/miftahganz/Api-Tiksave

## Install

```bash
npm install tiksave-api
# or, from JSR
npx jsr add @tiksave/api
```

## Three ways in

**Credit API key (primary).** Create an account at https://tiksave.web.id/akun, make a key (`ts_live_...`), and top up credit. The client sends the key as the `x-api-key` header to api.tiksave.web.id: all 38 endpoints, premium included, 1 credit per successful request, credit does not expire. Packs: 1,000 credits Rp25,000; 3,500 credits Rp75,000; 10,000 credits Rp199,000. Keys can carry their own per-minute rate limit, endpoint permissions, credit limit, and expiry.

**API.market key.** All 38 endpoints, plan quotas instead of credit. Get a key at https://api.market/store/mxltic/tiktok-data-api. Plans at the time of writing: Free trial 100 calls for 7 days, Pro $9.99 for 2,500 calls per month, Ultra $29.99 for 10,000, Mega $59.99 for 25,000, pay as you go $0.007 per call.

**Free handshake path (deprecated).** No key: the client registers a device, runs the handshake, and signs requests with HMAC-SHA256. It covers the 22 core endpoints at 50 requests per day per IP, search and downloads sharing a 30 per day sub-quota, and premium endpoints return HTTP 403 with `error_code` `PREMIUM_ENDPOINT`. This path will be retired. Constructing a client with no key logs a deprecation warning with the migration steps: create an account, make a key, pass it as `apiKey`.

```ts
import { TikSaveClient, TikSaveError } from 'tiksave-api';

// Credit API key (primary), premium endpoints included
const client = new TikSaveClient({ apiKey: process.env.TIKSAVE_API_KEY }); // ts_live_...
const search = await client.searchVideo('kucing', { count: 5 });
console.log('search code', search.code);

// API.market key instead
const paid = new TikSaveClient({ marketplaceKey: process.env.TIKSAVE_MARKETPLACE_KEY });

try {
  const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
  for (const q of video.data?.qualities ?? []) {
    console.log(q.label, q.width, q.height, q.codec, q.size_bytes);
  }

  const transcript = await client.videoTranscript('7706755650570751262', {
    language: 'en',
    format: 'srt',
  });
  console.log(transcript.data?.content?.slice(0, 200));

  const analytics = await client.creatorAnalytics('mrbeast', { sampleSize: 30 });
  console.log(analytics.data?.engagement?.engagement_rate_percent);

  const followers = await client.userFollowers('mrbeast', { count: 30 });
  console.log(followers.data?.users?.length);
} catch (err) {
  if (err instanceof TikSaveError) {
    console.error(`HTTP ${err.status} (${err.code}): ${err.message}`);
    if (err.isInvalidApiKey) console.error('Check your key at https://tiksave.web.id/akun');
    if (err.isPremiumEndpoint) console.error('Get a key:', err.marketplaceUrl);
    if (err.isQuotaExceeded) console.error('Retry after seconds:', err.retryAfter);
  }
}
```

Runnable versions live in [`examples/`](./examples).

## Configuration

| Option | Default | Notes |
| --- | --- | --- |
| `apiKey` | none | Credit API key (`ts_live_...`). A key without that prefix is treated as an API.market key, as in 0.1.x. |
| `marketplaceKey` | none | API.market key. Setting it switches to the marketplace gateway. |
| `baseUrl` | direct gateway, or marketplace gateway with `marketplaceKey` | Override only for testing. |
| `deviceId` | `""` | Deprecated handshake device identifier. |
| `deviceToken` | `""` | Cached token from `/api/device/register`. |
| `clientId` | `"tiksave_js"` | Application identifier sent at handshake. |
| `platform` | `"js"` | Platform label sent at handshake. |
| `fetchImpl` | `globalThis.fetch` | Custom fetch, useful in tests. |

## Methods

All 38 endpoints have typed helpers. Premium means a credit or API.market key is required; the deprecated handshake path returns 403 for those.

### Media and comments

| Method | Endpoint |
| --- | --- |
| `download(urlOrId, opts?)` | `POST /api/download` |
| `comments(awemeIdOrUrl, opts?)` | `POST /api/comments` |
| `commentReplies(itemId, commentId, opts?)` | `POST /api/comment/replies` |
| `related(itemId, opts?)` | `POST /api/related` |
| `downloadAudio(urlOrId)` | MP3 bytes with ID3 tags, credit or handshake mode |
| `downloadPhotos(itemIdOrUrl, includeAudio?)` | Photo ZIP bytes, credit or handshake mode |
| `downloadAudioUrl(urlOrId)` | Signed MP3 URL, deprecated handshake only |
| `downloadPhotosUrl(itemIdOrUrl, includeAudio?)` | Signed photo ZIP URL, deprecated handshake only |

Download responses list quality variants in `data.qualities` with resolution, codec, format, and `size_bytes`, so you can pick a smaller file before downloading. Media links expire after two hours (`media_expires_at`). On `MEDIA_LINK_EXPIRED`, call `download` again with the item ID for a fresh link.

### Search and discovery

| Method | Endpoint |
| --- | --- |
| `searchVideo(keyword, opts?)` | `POST /api/search/video` |
| `searchPhoto(keyword, opts?)` | `POST /api/search/photo` |
| `searchGeneral(keyword, opts?)` | `POST /api/search/general` |
| `searchUser(keyword, opts?)` | `POST /api/search/user` |
| `searchSuggest(keyword, region?)` | `POST /api/search/suggest` |
| `explore(opts?)` | `POST /api/explore` |
| `recommend(opts?)` | `POST /api/recommend` |

Search is best effort against TikTok upstream. A page can return fewer items than `count`, and transient upstream failures return 503 with an `UPSTREAM_` error code. Retry those with backoff.

### Creators and playlists

| Method | Endpoint |
| --- | --- |
| `userDetail(username, opts?)` | `POST /api/user/detail` |
| `userPosts(username, opts?)` | `POST /api/user/posts` |
| `userReposts(username, opts?)` | `POST /api/user/reposts` |
| `userFavorites(username, opts?)` | `POST /api/user/favorites` |
| `userStory(username, opts?)` | `POST /api/user/story` |
| `userPlaylists(username, opts?)` | `POST /api/user/playlists` |
| `playlistPosts(mixId, opts?)` | `POST /api/playlist/posts` |

Pass a username, or a secUid starting with `MS4w`, or set `opts.secUid`.

### Music and hashtags

| Method | Endpoint |
| --- | --- |
| `musicDetail(musicId, region?)` | `POST /api/music/detail` |
| `musicPosts(musicId, opts?)` | `POST /api/music/posts` |
| `hashtagDetail(hashtag, region?)` | `POST /api/hashtag/detail` |
| `hashtagPosts(hashtag, opts?)` | `POST /api/hashtag/posts` |

The music ID comes from `music_info.id` in a post or download response, not from a media proxy URL.

### Premium

| Method | Endpoint |
| --- | --- |
| `videoTranscript(itemIdOrUrl, opts?)` | `POST /api/video/transcript` |
| `creatorAnalytics(username, opts?)` | `POST /api/analytics/creator` |
| `userFollowers(username, opts?)` | `POST /api/user/followers` |
| `userFollowing(username, opts?)` | `POST /api/user/following` |
| `userSuggested(username, opts?)` | `POST /api/user/suggested` |
| `liveSearch(keyword, opts?)` | `POST /api/live/search` |
| `liveFeed()` | `POST /api/live/feed` |
| `liveDetail(roomId)` | `POST /api/live/detail` |
| `liveCheckAlive(roomId)` | `POST /api/live/check-alive` |
| `liveRanklist(roomId, anchorId?)` | `POST /api/live/ranklist` |
| `liveGifts()` | `POST /api/live/gifts` |
| `dramaCategories(language?)` | `POST /api/drama/categories` |
| `dramaList(opts?)` | `POST /api/drama/list` |
| `dramaDetail(dramaId, language?)` | `POST /api/drama/detail` |
| `dramaEpisodes(dramaId, opts?)` | `POST /api/drama/episodes` |
| `dramaRecommendations(dramaId, opts?)` | `POST /api/drama/recommendations` |

Limits stated plainly: transcripts depend on caption tracks TikTok generated, automatic captions can be inaccurate, and `has_transcript: false` is a normal response. Creator analytics is computed from a sample of recent posts, not official TikTok analytics. Drama is an Indonesia-region catalog with Indonesian or English metadata; episode lists carry no media links, so use `download` with an episode item ID. Follower and following lists return one page of 30 per request, and private lists return 403 `FOLLOWING_PRIVATE`. Live rooms can end at any time.

### Low level

| Method | Notes |
| --- | --- |
| `request(method, path, body?, query?)` | Any endpoint, keyed or signed to match the client mode. |
| `mode` | `'credit'`, `'marketplace'`, or `'handshake'`. |
| `signedUrl(path, query)` | Signed GET URL, deprecated handshake only. |
| `health()` | Gateway status. |
| `lastQuota` | Daily quota headers from the latest handshake-path response. |
| `PREMIUM_ENDPOINTS` | The 16 premium paths. |

## Errors

Failures throw `TikSaveError` with English messages and fields you can branch on:

| Field | Meaning |
| --- | --- |
| `status` | HTTP status. |
| `code` / `errorCode` | Stable code, for example `USER_NOT_FOUND`, `PREMIUM_ENDPOINT`, `FREE_QUOTA_EXCEEDED`. |
| `retryAfter` | Seconds to wait on 429. |
| `quotaResetAt` | Unix seconds when the daily free quota resets. |
| `quotaLimit` | Daily limit that was hit. |
| `marketplaceUrl` | Where to get a key, on premium errors. |
| `isInvalidApiKey` | True for 401 `INVALID_API_KEY`: wrong, disabled, or expired credit key. |
| `isPremiumEndpoint` | True for 403 `PREMIUM_ENDPOINT`. Do not retry; get a key. |
| `isQuotaExceeded` | True for daily quota 429s. Wait for `retryAfter`. |
| `body` | Raw error body. |

## License

MIT
