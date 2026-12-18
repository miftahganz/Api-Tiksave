package tiksave_test

import (
	"context"
	"errors"
	"fmt"
	"os"

	tiksave "github.com/miftahganz/Api-Tiksave/sdks/go"
)

// Credit API key (ts_live_...), the primary mode. All 38 endpoints,
// 1 credit per successful request. Create a key at
// https://tiksave.web.id/akun
func ExampleNewCreditClient() {
	client := tiksave.NewCreditClient(os.Getenv("TIKSAVE_API_KEY"))
	ctx := context.Background()

	search, err := client.SearchVideo(ctx, "kucing", 5)
	if err != nil {
		var apiErr *tiksave.APIError
		if errors.As(err, &apiErr) && apiErr.IsInvalidAPIKey() {
			fmt.Println("Check your key at", tiksave.AccountURL)
		}
		return
	}
	fmt.Println("search code", search["code"])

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

	mp3, err := client.DownloadAudio(ctx, "https://vt.tiktok.com/ZSGAgYpyv/")
	if err == nil {
		fmt.Println("mp3 bytes", len(mp3))
	}
}

// API.market key mode. All 38 endpoints under plan quotas:
// https://api.market/store/mxltic/tiktok-data-api
func ExampleNewMarketplaceClient() {
	client := tiksave.NewMarketplaceClient(os.Getenv("TIKSAVE_MARKETPLACE_KEY"))
	ctx := context.Background()

	search, err := client.SearchVideo(ctx, "kucing", 5)
	if err != nil {
		var apiErr *tiksave.APIError
		if errors.As(err, &apiErr) && apiErr.IsPremiumEndpoint() {
			fmt.Println("Get a key:", apiErr.MarketplaceURL)
		}
		return
	}
	fmt.Println("search code", search["code"])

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

func ExampleNewClient() {
	// Deprecated: free handshake path, 22 core endpoints, 50 requests
	// per day per IP. It will be retired; use NewCreditClient.
	client := tiksave.NewClient("")
	ctx := context.Background()

	video, err := client.Download(ctx, "https://vt.tiktok.com/ZSGAgYpyv/")
	if err != nil {
		var apiErr *tiksave.APIError
		if errors.As(err, &apiErr) && apiErr.IsQuotaExceeded() {
			fmt.Println("Daily quota used up. Retry after seconds:", apiErr.RetryAfter)
		}
		return
	}
	fmt.Println("download code", video["code"])
	if quota := client.LastQuota(); quota != nil {
		fmt.Println("free quota left today", quota.Remaining)
	}
}
