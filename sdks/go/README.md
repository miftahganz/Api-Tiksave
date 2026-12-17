# tiksave (Go SDK)

Zero-dependency Go client for [TikSave API](https://api.tiksave.web.id). Built on the Go 1.21+ standard library (`net/http`, `crypto/hmac`, `crypto/sha256`).

- Live gateway: https://api.tiksave.web.id
- Interactive API docs: https://api.tiksave.web.id/openapi
- OpenAPI 3.0 spec: https://api.tiksave.web.id/api/openapi.json
- Repository: https://github.com/miftahganz/Api-Tiksave

## Installation

```bash
go get github.com/miftahganz/Api-Tiksave/sdks/go
```

## Quickstart

```go
package main

import (
	"context"
	"errors"
	"fmt"

	tiksave "github.com/miftahganz/Api-Tiksave/sdks/go"
)

func main() {
	client := tiksave.NewClient("")
	ctx := context.Background()

	posts, err := client.UserPosts(ctx, "mrbeast", 10, "0")
	if err != nil {
		var apiErr *tiksave.APIError
		if errors.As(err, &apiErr) {
			fmt.Printf("HTTP %d (%s): %s\n", apiErr.Status, apiErr.Code, apiErr.Message)
		}
		return
	}
	fmt.Println(posts["code"], posts["data"])
}
```

## Client fields

`NewClient(baseURL)` defaults to `https://api.tiksave.web.id` when `baseURL` is empty.

| Field | Default | Description |
| --- | --- | --- |
| `BaseURL` | `https://api.tiksave.web.id` | Gateway base URL |
| `DeviceID` | `""` | Optional client device identifier |
| `DeviceToken` | `""` | Cached token from `/api/device/register` |
| `ClientID` | `"tiksave_go"` | Application identifier |
| `Platform` | `"go"` | Client platform label |
| `HTTP` | `30s` timeout client | Custom `*http.Client` |

## Methods and endpoints

| Method | Endpoint | Parameters |
| --- | --- | --- |
| `Download(ctx, urlOrID)` | `POST /api/download` | TikTok URL, short link, or item ID |
| `SearchVideo(ctx, keyword, count)` | `POST /api/search/video` | `keyword`, `count` |
| `SearchSuggest(ctx, keyword)` | `POST /api/search/suggest` | Autocomplete query string |
| `UserDetail(ctx, uniqueID)` | `POST /api/user/detail` | Username or `secUid` |
| `UserPosts(ctx, uniqueID, count, cursor)` | `POST /api/user/posts` | `uniqueID`, `count`, `cursor` |
| `Comments(ctx, urlOrID, count)` | `POST /api/comments` | `urlOrID`, `count` |
| `HashtagPosts(ctx, hashtag, count)` | `POST /api/hashtag/posts` | `hashtag` without `#`, `count` |
| `MusicPosts(ctx, musicID, count)` | `POST /api/music/posts` | `musicID`, `count` |
| `Request(ctx, method, path, body, query)` | Any `/api/*` | Send a signed request to any endpoint |

You can call any additional endpoint (such as `/api/search/photo`, `/api/user/story`, `/api/user/playlists`, `/api/playlist/posts`, `/api/music/detail`, or `/api/explore`) directly via `client.Request(ctx, "POST", "/api/...", body, nil)`.

## Authentication and rate limits

`Client` is safe for concurrent use (`sync.Mutex` guards session initialization) and handles authentication automatically:

1. Registers a device via `POST /api/device/register` when `DeviceToken` is empty.
2. Exchanges the device token at `POST /api/auth/handshake` for a 30-minute session ticket.
3. Signs every request with HMAC-SHA256 (`x-tiksave-timestamp`, `x-tiksave-nonce`, `x-tiksave-session`, `x-tiksave-signature`) and clears expired sessions automatically.

Gateway rate limits:

| Scope | Limit |
| --- | --- |
| Registered device (`device_token`) | 45 requests / minute per device (90 / min IP cap) |
| Unregistered session | 30 requests / minute per IP |
| Device registration | 10 requests / minute per IP |
| Media proxy (`/api/m/*`) | 180 requests / minute per IP |
| Free path total | 100 requests / day per IP |
| Free path search + downloads | 30 requests / day per IP |

When a limit is exceeded, `Request` returns `*tiksave.APIError` with `Status == 429`, `Code == "RATE_LIMIT_EXCEEDED"`, and `RetryAfter` in seconds.

The SDK runs on the free handshake path: 22 core endpoints. Premium endpoints (live, drama, transcript, creator analytics, followers/following/suggested) need an API.market key (https://api.market/store/mxltic/tiktok-data-api) and return HTTP `403` with `error_code` `PREMIUM_ENDPOINT` here. Daily free quotas return HTTP `429` with `FREE_QUOTA_EXCEEDED` or `FREE_HEAVY_QUOTA_EXCEEDED` and a `retry_after` wait.

## License

MIT
