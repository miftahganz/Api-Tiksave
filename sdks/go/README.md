# tiksave (Go SDK)

Go client for the [TikSave API](https://api.tiksave.web.id), a TikTok data API with 38 endpoints: search, profiles, posts, comments, downloads with quality variants, live rooms, short drama, transcripts, creator analytics, and follower lists. No dependencies, Go 1.21+ standard library only. Safe for concurrent use.

- Docs: https://api.tiksave.web.id/openapi
- OpenAPI spec: https://api.tiksave.web.id/api/openapi.json
- API.market plans: https://api.market/store/mxltic/tiktok-data-api
- Repository: https://github.com/miftahganz/Api-Tiksave

## Install

```bash
go get github.com/miftahganz/Api-Tiksave/sdks/go
```

## Two ways in

**Free handshake path.** `NewClient("")` needs no key. The client registers a device, runs the handshake, and signs requests with HMAC-SHA256. It covers the 22 core endpoints at 50 requests per day per IP. Search and downloads share a 30 per day sub-quota. Premium endpoints return HTTP 403 with `error_code` `PREMIUM_ENDPOINT`.

**API.market key.** `NewMarketplaceClient(key)` covers all 38 endpoints with plan quotas instead of the free limits. Get a key at https://api.market/store/mxltic/tiktok-data-api. Plans at the time of writing: Free trial 100 calls for 7 days, Pro $9.99 for 2,500 calls per month, Ultra $29.99 for 10,000, Mega $59.99 for 25,000, pay as you go $0.007 per call.

```go
package main

import (
	"context"
	"errors"
	"fmt"
	"os"

	tiksave "github.com/miftahganz/Api-Tiksave/sdks/go"
)

func main() {
	ctx := context.Background()

	// Free path
	free := tiksave.NewClient("")
	search, err := free.SearchVideo(ctx, "kucing", 5)
	if err == nil {
		fmt.Println("search code", search["code"])
		if quota := free.LastQuota(); quota != nil {
			fmt.Println("free quota left today", quota.Remaining)
		}
	}

	// Marketplace key, premium endpoints included
	client := tiksave.NewMarketplaceClient(os.Getenv("TIKSAVE_API_KEY"))

	video, err := client.Download(ctx, "https://vt.tiktok.com/ZSGAgYpyv/")
	if err != nil {
		var apiErr *tiksave.APIError
		if errors.As(err, &apiErr) {
			fmt.Printf("HTTP %d (%s): %s\n", apiErr.Status, apiErr.Code, apiErr.Message)
			if apiErr.IsPremiumEndpoint() {
				fmt.Println("Get a key:", apiErr.MarketplaceURL)
			}
			if apiErr.IsQuotaExceeded() {
				fmt.Println("Retry after seconds:", apiErr.RetryAfter)
			}
		}
		return
	}
	fmt.Println("download code", video["code"])

	transcript, err := client.VideoTranscript(ctx, "7706755650570751262", "en", "srt")
	if err == nil {
		fmt.Println("transcript code", transcript["code"])
	}

	analytics, err := client.CreatorAnalytics(ctx, "mrbeast", 30)
	if err == nil {
		fmt.Println("analytics code", analytics["code"])
	}

	followers, err := client.UserFollowers(ctx, "mrbeast", 30, "")
	if err == nil {
		fmt.Println("followers code", followers["code"])
	}
}
```

More examples live in [`example_test.go`](./example_test.go).

## Client fields

| Field | Default | Notes |
| --- | --- | --- |
| `BaseURL` | free gateway, or marketplace gateway from `NewMarketplaceClient` | Override only for testing. |
| `APIKey` | `""` | API.market key. Setting it switches to the marketplace gateway. |
| `DeviceID` | `""` | Free path device identifier. |
| `DeviceToken` | `""` | Cached token from `/api/device/register`. |
| `ClientID` | `"tiksave_go"` | Application identifier sent at handshake. |
| `Platform` | `"go"` | Platform label sent at handshake. |
| `HTTP` | 30s timeout client | Custom `*http.Client`. |

## Methods

All 38 endpoints have helpers. Premium means an API.market key is required. Every method takes `context.Context` first and returns `(map[string]any, error)`.

### Media and comments

| Method | Endpoint |
| --- | --- |
| `Download(ctx, urlOrID)` | `POST /api/download` |
| `Comments(ctx, awemeIDOrURL, count)` | `POST /api/comments` |
| `CommentReplies(ctx, itemID, commentID, count, cursor)` | `POST /api/comment/replies` |
| `Related(ctx, itemID, count)` | `POST /api/related` |
| `DownloadAudioURL(ctx, urlOrID)` | Signed MP3 URL, free path only |
| `DownloadPhotosURL(ctx, itemIDOrURL, includeAudio)` | Signed photo ZIP URL, free path only |

Download responses list quality variants in `data.qualities` with resolution, codec, format, and `size_bytes`, so you can pick a smaller file before downloading. Media links expire after two hours (`media_expires_at`). On `MEDIA_LINK_EXPIRED`, call `Download` again with the item ID for a fresh link.

### Search and discovery

| Method | Endpoint |
| --- | --- |
| `SearchVideo(ctx, keyword, count)` | `POST /api/search/video` |
| `SearchPhoto(ctx, keyword, count)` | `POST /api/search/photo` |
| `SearchGeneral(ctx, keyword, count)` | `POST /api/search/general` |
| `SearchUser(ctx, keyword, count)` | `POST /api/search/user` |
| `SearchSuggest(ctx, keyword)` | `POST /api/search/suggest` |
| `Explore(ctx, count, category, region)` | `POST /api/explore` |
| `Recommend(ctx, count, region)` | `POST /api/recommend` |

Search is best effort against TikTok upstream. A page can return fewer items than `count`, and transient upstream failures return 503 with an `UPSTREAM_` error code. Retry those with backoff.

### Creators and playlists

| Method | Endpoint |
| --- | --- |
| `UserDetail(ctx, username)` | `POST /api/user/detail` |
| `UserPosts(ctx, username, count, cursor)` | `POST /api/user/posts` |
| `UserReposts(ctx, username, opts)` | `POST /api/user/reposts` |
| `UserFavorites(ctx, username, opts)` | `POST /api/user/favorites` |
| `UserStory(ctx, username, opts)` | `POST /api/user/story` |
| `UserPlaylists(ctx, username, opts)` | `POST /api/user/playlists` |
| `PlaylistPosts(ctx, mixID, opts)` | `POST /api/playlist/posts` |

Pass a username, or a secUid starting with `MS4w`, or set `opts.SecUID`.

### Music and hashtags

| Method | Endpoint |
| --- | --- |
| `MusicDetail(ctx, musicID, region)` | `POST /api/music/detail` |
| `MusicPosts(ctx, musicID, count)` | `POST /api/music/posts` |
| `HashtagDetail(ctx, hashtag, region)` | `POST /api/hashtag/detail` |
| `HashtagPosts(ctx, hashtag, count)` | `POST /api/hashtag/posts` |

The music ID comes from `music_info.id` in a post or download response, not from a media proxy URL.

### Premium

| Method | Endpoint |
| --- | --- |
| `VideoTranscript(ctx, itemIDOrURL, language, format)` | `POST /api/video/transcript` |
| `CreatorAnalytics(ctx, username, sampleSize)` | `POST /api/analytics/creator` |
| `UserFollowers(ctx, username, count, minCursor)` | `POST /api/user/followers` |
| `UserFollowing(ctx, username, count, minCursor)` | `POST /api/user/following` |
| `UserSuggested(ctx, username, count)` | `POST /api/user/suggested` |
| `LiveSearch(ctx, keyword, count)` | `POST /api/live/search` |
| `LiveFeed(ctx)` | `POST /api/live/feed` |
| `LiveDetail(ctx, roomID)` | `POST /api/live/detail` |
| `LiveCheckAlive(ctx, roomID)` | `POST /api/live/check-alive` |
| `LiveRanklist(ctx, roomID, anchorID)` | `POST /api/live/ranklist` |
| `LiveGifts(ctx)` | `POST /api/live/gifts` |
| `DramaCategories(ctx, language)` | `POST /api/drama/categories` |
| `DramaList(ctx, opts)` | `POST /api/drama/list` |
| `DramaDetail(ctx, dramaID, language)` | `POST /api/drama/detail` |
| `DramaEpisodes(ctx, dramaID, opts)` | `POST /api/drama/episodes` |
| `DramaRecommendations(ctx, dramaID, opts)` | `POST /api/drama/recommendations` |

Limits stated plainly: transcripts depend on caption tracks TikTok generated, automatic captions can be inaccurate, and `has_transcript: false` is a normal response. Creator analytics is computed from a sample of recent posts, not official TikTok analytics. Drama is an Indonesia-region catalog with Indonesian or English metadata; episode lists carry no media links, so use `Download` with an episode item ID. Follower and following lists return one page of 30 per request, and private lists return 403 `FOLLOWING_PRIVATE`. Live rooms can end at any time.

### Low level

| Method | Notes |
| --- | --- |
| `Request(ctx, method, path, body, query)` | Any endpoint, signed or keyed to match the client. |
| `SignedURL(ctx, path, query)` | Signed GET URL, free path only. |
| `Health(ctx)` | Gateway status. |
| `LastQuota()` | Daily quota headers from the latest free-path response. |
| `PremiumEndpoints` | The 16 premium paths. |

## Errors

Failures return `*APIError` with English messages and fields you can branch on:

| Field | Meaning |
| --- | --- |
| `Status` | HTTP status. |
| `Code` | Stable code, for example `USER_NOT_FOUND`, `PREMIUM_ENDPOINT`, `FREE_QUOTA_EXCEEDED`. |
| `Message` | English message. |
| `RetryAfter` | Seconds to wait on 429. |
| `QuotaResetAt` | Unix seconds when the daily free quota resets. |
| `QuotaLimit` | Daily limit that was hit. |
| `MarketplaceURL` | Where to get a key, on premium errors. |
| `IsPremiumEndpoint()` | True for 403 `PREMIUM_ENDPOINT`. Do not retry; get a key. |
| `IsQuotaExceeded()` | True for daily quota 429s. Wait for `RetryAfter`. |
| `Body` | Raw error body. |

## License

MIT
