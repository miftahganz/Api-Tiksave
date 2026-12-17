package tiksave

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
)

func TestMarketplaceRequest(t *testing.T) {
	var gotKey, gotPath string
	var gotBody map[string]any
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		gotKey = r.Header.Get("x-api-market-key")
		gotPath = r.URL.Path
		_ = json.NewDecoder(r.Body).Decode(&gotBody)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"code":0,"status":"success","data":{"ok":true}}`))
	}))
	defer srv.Close()

	c := NewMarketplaceClient("test-key")
	c.BaseURL = srv.URL
	res, err := c.CreatorAnalytics(context.Background(), "mrbeast", 30)
	if err != nil {
		t.Fatalf("CreatorAnalytics failed: %v", err)
	}
	if gotKey != "test-key" || gotPath != "/api/analytics/creator" {
		t.Fatalf("unexpected request: key=%q path=%q", gotKey, gotPath)
	}
	if gotBody["username"] != "mrbeast" || gotBody["sample_size"] != float64(30) {
		t.Fatalf("unexpected body: %v", gotBody)
	}
	if code, _ := res["code"].(float64); code != 0 {
		t.Fatalf("unexpected code: %v", res["code"])
	}
}

func TestPremiumErrorFields(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusForbidden)
		_, _ = w.Write([]byte(`{"code":-1,"status":"error","error_code":"PREMIUM_ENDPOINT","message":"Premium endpoint.","marketplace_url":"https://api.market/store/mxltic/tiktok-data-api"}`))
	}))
	defer srv.Close()

	c := NewMarketplaceClient("test-key")
	c.BaseURL = srv.URL
	_, err := c.LiveFeed(context.Background())
	var apiErr *APIError
	if !errors.As(err, &apiErr) {
		t.Fatalf("expected APIError, got %v", err)
	}
	if !apiErr.IsPremiumEndpoint() || apiErr.MarketplaceURL == "" {
		t.Fatalf("unexpected error fields: %+v", apiErr)
	}
}

func TestQuotaHeadersAndError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("x-free-quota-limit", "50")
		w.Header().Set("x-free-quota-remaining", "0")
		w.Header().Set("x-free-quota-reset", "1797600000")
		w.Header().Set("Retry-After", "3600")
		w.WriteHeader(http.StatusTooManyRequests)
		_, _ = w.Write([]byte(`{"code":-1,"status":"error","error_code":"FREE_QUOTA_EXCEEDED","message":"Daily quota exceeded.","retry_after":3600,"quota_limit":50,"quota_reset_at":1797600000}`))
	}))
	defer srv.Close()

	c := NewMarketplaceClient("test-key")
	c.BaseURL = srv.URL
	_, err := c.SearchVideo(context.Background(), "kucing", 5)
	var apiErr *APIError
	if !errors.As(err, &apiErr) {
		t.Fatalf("expected APIError, got %v", err)
	}
	if !apiErr.IsQuotaExceeded() || apiErr.RetryAfter != 3600 || apiErr.QuotaLimit != 50 || apiErr.QuotaResetAt != 1797600000 {
		t.Fatalf("unexpected error fields: %+v", apiErr)
	}
	quota := c.LastQuota()
	if quota == nil || quota.Limit != 50 || quota.Remaining != 0 {
		t.Fatalf("unexpected quota: %+v", quota)
	}
}

func TestSearchSuggestLive(t *testing.T) {
	if os.Getenv("TIKSAVE_LIVE_TEST") == "" {
		t.Skip("set TIKSAVE_LIVE_TEST=1 to run against the live gateway")
	}
	c := NewClient("")
	res, err := c.SearchSuggest(context.Background(), "kucing")
	if err != nil {
		t.Fatalf("SearchSuggest failed: %v", err)
	}
	if code, _ := res["code"].(float64); code != 0 {
		t.Fatalf("unexpected code: %v", res["code"])
	}
}
