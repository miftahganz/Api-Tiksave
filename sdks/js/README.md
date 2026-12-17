# tiksave-api

Zero-dependency TypeScript and JavaScript client for [TikSave API](https://api.tiksave.web.id). Works in Node.js 18+, Deno, Bun, modern browsers, and Cloudflare Workers using native `fetch` and WebCrypto.

- Live gateway: https://api.tiksave.web.id
- Interactive API docs: https://api.tiksave.web.id/openapi
- OpenAPI 3.0 spec: https://api.tiksave.web.id/api/openapi.json
- Repository: https://github.com/miftahganz/Api-Tiksave

## Installation

```bash
# npm
npm install tiksave-api

# JSR
npx jsr add @tiksave/api
```

## Quickstart

```ts
import { TikSaveClient, TikSaveError } from 'tiksave-api';

const client = new TikSaveClient();

try {
  const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
  const posts = await client.userPosts('mrbeast', { count: 10 });
  const search = await client.searchVideo('kucing', { count: 5 });
  const audioUrl = await client.downloadAudioUrl('https://vt.tiktok.com/ZSGAgYpyv/');

  console.log({ video, posts, search, audioUrl });
} catch (err) {
  if (err instanceof TikSaveError) {
    console.error(`HTTP ${err.status} (${err.code}): ${err.message}`);
  }
}
```

## Client configuration

```ts
const client = new TikSaveClient({
  baseUrl: 'https://api.tiksave.web.id',
  clientId: 'my_web_app',
  platform: 'web',
  deviceId: 'optional_custom_id',
  deviceToken: 'optional_cached_device_token',
  fetchImpl: fetch,
});
```

| Option | Default | Description |
| --- | --- | --- |
| `baseUrl` | `https://api.tiksave.web.id` | Gateway base URL |
| `deviceId` | `""` | Optional client device identifier |
| `deviceToken` | `""` | Cached token from `/api/device/register` |
| `clientId` | `"tiksave_js"` | Application identifier |
| `platform` | `"js"` | Client platform label |
| `fetchImpl` | `globalThis.fetch` | Custom `fetch` implementation |

## Methods and endpoints

### Media, comments, and related

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `download(urlOrId)` | `POST /api/download` | TikTok URL, short link, or item ID |
| `downloadAudioUrl(urlOrId)` | `GET /api/download/audio` | Returns a signed MP3 download URL |
| `downloadPhotosUrl(itemIdOrUrl, includeAudio?)` | `GET /api/download/photos` | Returns a signed ZIP download URL |
| `comments(urlOrId, opts?)` | `POST /api/comments` | `urlOrId`, `{ count?, cursor?, region? }` |
| `commentReplies(itemId, commentId, opts?)` | `POST /api/comment/replies` | `itemId`, `commentId`, `{ count?, cursor?, region? }` |
| `related(itemId, opts?)` | `POST /api/related` | `itemId`, `{ count?, cursor?, region? }` |

### Search and discovery

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `searchVideo(keyword, opts?)` | `POST /api/search/video` | `keyword`, `{ count?, cursor?, region? }` |
| `searchPhoto(keyword, opts?)` | `POST /api/search/photo` | `keyword`, `{ count?, cursor?, region? }` |
| `searchGeneral(keyword, opts?)` | `POST /api/search/general` | `keyword`, `{ count?, cursor?, region? }` |
| `searchUser(keyword, opts?)` | `POST /api/search/user` | `keyword`, `{ count?, cursor?, region? }` |
| `searchSuggest(keyword)` | `POST /api/search/suggest` | Autocomplete query string |
| `explore(opts?)` | `POST /api/explore` | `{ count?, category?, region? }` |
| `recommend(opts?)` | `POST /api/recommend` | `{ count?, cursor?, region? }` |

### Creators, playlists, music, and hashtags

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `userDetail(uniqueId)` | `POST /api/user/detail` | Username or `secUid` |
| `userPosts(uniqueId, opts?)` | `POST /api/user/posts` | `uniqueId`, `{ count?, cursor?, region? }` |
| `userReposts(uniqueId, opts?)` | `POST /api/user/reposts` | `uniqueId`, `{ count?, cursor?, region? }` |
| `userFavorites(uniqueId, opts?)` | `POST /api/user/favorites` | `uniqueId`, `{ count?, cursor?, region? }` |
| `userStory(uniqueId, opts?)` | `POST /api/user/story` | `uniqueId`, `{ count?, cursor?, region? }` |
| `userPlaylists(uniqueId, opts?)` | `POST /api/user/playlists` | `uniqueId`, `{ count?, cursor?, region? }` |
| `playlistPosts(mixId, opts?)` | `POST /api/playlist/posts` | `mixId`, `{ count?, cursor?, region? }` |
| `musicDetail(musicIdOrUrl, region?)` | `POST /api/music/detail` | Music ID or share URL, `region = "ID"` |
| `musicPosts(musicIdOrUrl, opts?)` | `POST /api/music/posts` | `musicIdOrUrl`, `{ count?, cursor?, region? }` |
| `hashtagDetail(hashtag, region?)` | `POST /api/hashtag/detail` | Hashtag name without `#`, `region = "ID"` |
| `hashtagPosts(hashtag, opts?)` | `POST /api/hashtag/posts` | `hashtag`, `{ count?, cursor?, region? }` |

### System and low-level helpers

| Method | Endpoint | Description |
| --- | --- | --- |
| `health()` | `GET /api/health` | Gateway status, uptime, and live metrics |
| `request(method, path, body?, query?)` | Any `/api/*` | Send a signed request to any endpoint |
| `signedUrl(path, query)` | Any `GET /api/*` | Generate a signed URL with query auth params |

## Authentication and rate limits

The client handles authentication automatically:

1. Registers a device via `POST /api/device/register` when no `deviceToken` is set.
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

When a limit is exceeded, the gateway responds with HTTP `429` (`RATE_LIMIT_EXCEEDED`), and `TikSaveError.retryAfter` contains the wait time in seconds.

The SDK runs on the free handshake path: 22 core endpoints. Premium endpoints (live, drama, transcript, creator analytics, followers/following/suggested) need an API.market key (https://api.market/store/mxltic/tiktok-data-api) and return HTTP `403` with `error_code` `PREMIUM_ENDPOINT` here. Daily free quotas return HTTP `429` with `FREE_QUOTA_EXCEEDED` or `FREE_HEAVY_QUOTA_EXCEEDED` and a `retry_after` wait.

## License

MIT
