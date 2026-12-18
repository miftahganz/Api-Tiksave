package tiksave

import (
	"bytes"
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

const (
	Version = "0.2.0"
	// CreditBaseURL is the direct gateway for credit API keys.
	CreditBaseURL = "https://api.tiksave.web.id"
	// Deprecated: use CreditBaseURL. Same gateway; the free handshake
	// path is deprecated and will be retired.
	FreeBaseURL        = CreditBaseURL
	MarketplaceBaseURL = "https://prod.api.market/api/v1/mxltic/tiktok-data-api"
	MarketplaceURL     = "https://api.market/store/mxltic/tiktok-data-api"
	// AccountURL is where credit API keys (ts_live_...) are created
	// and topped up.
	AccountURL = "https://tiksave.web.id/akun"

	// Auth modes returned by Client.Mode.
	ModeCredit      = "credit"
	ModeMarketplace = "marketplace"
	ModeHandshake   = "handshake"

	emptyBodySHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
)

// PremiumEndpoints need a credit or API.market key. The deprecated
// handshake path returns 403 PREMIUM_ENDPOINT for these.
var PremiumEndpoints = []string{
	"/api/live/search",
	"/api/live/detail",
	"/api/live/check-alive",
	"/api/live/feed",
	"/api/live/ranklist",
	"/api/live/gifts",
	"/api/drama/categories",
	"/api/drama/list",
	"/api/drama/detail",
	"/api/drama/episodes",
	"/api/drama/recommendations",
	"/api/video/transcript",
	"/api/analytics/creator",
	"/api/user/followers",
	"/api/user/following",
	"/api/user/suggested",
}

type APIError struct {
	Status int
	// Code is the stable machine-readable error_code, for example
	// PREMIUM_ENDPOINT or FREE_QUOTA_EXCEEDED.
	Code           string
	Message        string
	RetryAfter     int
	QuotaResetAt   int64
	QuotaLimit     int
	MarketplaceURL string
	Body           map[string]any
}

func (e *APIError) Error() string {
	return fmt.Sprintf("tiksave HTTP %d (%s): %s", e.Status, e.Code, e.Message)
}

func (e *APIError) IsPremiumEndpoint() bool {
	return e.Code == "PREMIUM_ENDPOINT"
}

// IsInvalidAPIKey reports 401 INVALID_API_KEY: a wrong, disabled, or
// expired credit key.
func (e *APIError) IsInvalidAPIKey() bool {
	return e.Code == "INVALID_API_KEY"
}

func (e *APIError) IsQuotaExceeded() bool {
	switch e.Code {
	case "FREE_QUOTA_EXCEEDED", "FREE_HEAVY_QUOTA_EXCEEDED", "DEMO_QUOTA_EXCEEDED":
		return true
	}
	return false
}

// QuotaInfo mirrors the daily free-path quota response headers.
// Reset values are Unix seconds.
type QuotaInfo struct {
	Limit          int
	Remaining      int
	Reset          int64
	HeavyLimit     int
	HeavyRemaining int
	HeavyReset     int64
	DemoLimit      int
	DemoRemaining  int
	DemoReset      int64
}

type PageOptions struct {
	Count  int
	Cursor string
	Region string
}

type UserOptions struct {
	PageOptions
	SecUID string
}

type DramaOptions struct {
	Language    string
	StoreRegion string
	Count       int
	Cursor      string
}

// Client is safe for concurrent use.
//
// The primary mode is a credit API key (ts_live_...) via
// NewCreditClient: all 38 endpoints, 1 credit per successful request.
// NewMarketplaceClient calls the API.market gateway instead.
//
// Without a key (NewClient) the deprecated free handshake path is
// used: 22 core endpoints, 50 requests per day per IP. It will be
// retired; migrate to a credit key from AccountURL.
type Client struct {
	BaseURL     string
	APIKey      string
	DeviceID    string
	DeviceToken string
	ClientID    string
	Platform    string
	HTTP        *http.Client

	mode string

	mu            sync.Mutex
	sessionToken  string
	sessionSecret string
	expiresAt     int64
	lastQuota     *QuotaInfo
}

func newClient(baseURL, mode string) *Client {
	return &Client{
		BaseURL:  strings.TrimRight(baseURL, "/"),
		ClientID: "tiksave_go",
		Platform: "go",
		HTTP:     &http.Client{Timeout: 30 * time.Second},
		mode:     mode,
	}
}

// NewCreditClient returns the primary client: a credit API key
// (ts_live_...) sent as the x-api-key header to api.tiksave.web.id.
// All 38 endpoints are available; each successful request costs
// 1 credit. Create a key at AccountURL.
func NewCreditClient(apiKey string) *Client {
	c := newClient(CreditBaseURL, ModeCredit)
	c.APIKey = apiKey
	return c
}

// NewMarketplaceClient returns a client that calls the API.market
// gateway with the given key. All 38 endpoints are available.
func NewMarketplaceClient(apiKey string) *Client {
	c := newClient(MarketplaceBaseURL, ModeMarketplace)
	c.APIKey = apiKey
	return c
}

// NewClient returns a free handshake-path client. An empty baseURL
// uses https://api.tiksave.web.id.
//
// Deprecated: the free handshake path will be retired. Create an
// account, make an API key, and use NewCreditClient instead:
// https://tiksave.web.id/akun
func NewClient(baseURL string) *Client {
	if baseURL == "" {
		baseURL = CreditBaseURL
	}
	return newClient(baseURL, ModeHandshake)
}

// Mode reports the auth mode: ModeCredit, ModeMarketplace, or
// ModeHandshake. A Client built by hand with APIKey set is read by
// key prefix: ts_live_ means credit, anything else marketplace.
func (c *Client) Mode() string {
	if c.mode != "" {
		return c.mode
	}
	switch {
	case strings.HasPrefix(c.APIKey, "ts_live_"):
		return ModeCredit
	case c.APIKey != "":
		return ModeMarketplace
	default:
		return ModeHandshake
	}
}

func (c *Client) Marketplace() bool {
	return c.Mode() == ModeMarketplace
}

// Credit reports whether the client uses a credit API key.
func (c *Client) Credit() bool {
	return c.Mode() == ModeCredit
}

// LastQuota returns quota headers from the most recent free-path
// response, or nil when the gateway sent none.
func (c *Client) LastQuota() *QuotaInfo {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.lastQuota == nil {
		return nil
	}
	quota := *c.lastQuota
	return &quota
}

func randomNonce() string {
	var b [16]byte
	_, _ = rand.Read(b[:])
	return hex.EncodeToString(b[:])
}

func hmacHex(msg, secret string) string {
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(msg))
	return hex.EncodeToString(mac.Sum(nil))
}

func canonicalQuery(params url.Values) string {
	if len(params) == 0 {
		return ""
	}
	type kv struct{ k, v string }
	var pairs []kv
	for k, vals := range params {
		switch k {
		case "ts", "timestamp", "sig", "signature", "nonce", "session":
			continue
		}
		for _, v := range vals {
			pairs = append(pairs, kv{k, v})
		}
	}
	sort.Slice(pairs, func(i, j int) bool {
		if pairs[i].k == pairs[j].k {
			return pairs[i].v < pairs[j].v
		}
		return pairs[i].k < pairs[j].k
	})
	parts := make([]string, 0, len(pairs))
	for _, p := range pairs {
		parts = append(parts, url.QueryEscape(p.k)+"="+url.QueryEscape(p.v))
	}
	return strings.Join(parts, "&")
}

func (c *Client) ensureSession(ctx context.Context) (string, string, error) {
	c.mu.Lock()
	defer c.mu.Unlock()

	now := time.Now().UnixMilli()
	if c.sessionToken != "" && now < c.expiresAt-60_000 {
		return c.sessionToken, c.sessionSecret, nil
	}

	if c.DeviceToken == "" {
		regBody, _ := json.Marshal(map[string]string{
			"device_id": c.DeviceID,
			"client_id": c.ClientID,
			"platform":  c.Platform,
		})
		req, _ := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/device/register", bytes.NewReader(regBody))
		req.Header.Set("Content-Type", "application/json")
		if resp, err := c.HTTP.Do(req); err == nil {
			var reg struct {
				Data struct {
					DeviceID    string `json:"device_id"`
					DeviceToken string `json:"device_token"`
				} `json:"data"`
			}
			_ = json.NewDecoder(resp.Body).Decode(&reg)
			resp.Body.Close()
			if reg.Data.DeviceToken != "" {
				c.DeviceID = reg.Data.DeviceID
				c.DeviceToken = reg.Data.DeviceToken
			}
		}
	}

	hsBody, _ := json.Marshal(map[string]string{
		"device_id":    c.DeviceID,
		"device_token": c.DeviceToken,
		"client_id":    c.ClientID,
	})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/auth/handshake", bytes.NewReader(hsBody))
	if err != nil {
		return "", "", err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return "", "", err
	}
	defer resp.Body.Close()

	var hs struct {
		Message string `json:"message"`
		Data    struct {
			SessionToken  string `json:"session_token"`
			SessionSecret string `json:"session_secret"`
			ExpiresAt     int64  `json:"expires_at"`
		} `json:"data"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&hs); err != nil {
		return "", "", err
	}
	if resp.StatusCode >= 400 || hs.Data.SessionToken == "" {
		return "", "", &APIError{Status: resp.StatusCode, Code: "HANDSHAKE_FAILED", Message: hs.Message}
	}
	c.sessionToken = hs.Data.SessionToken
	c.sessionSecret = hs.Data.SessionSecret
	c.expiresAt = hs.Data.ExpiresAt
	return c.sessionToken, c.sessionSecret, nil
}

func parseQuota(h http.Header) *QuotaInfo {
	get := func(name string) int64 {
		v, _ := strconv.ParseInt(h.Get(name), 10, 64)
		return v
	}
	quota := &QuotaInfo{
		Limit:          int(get("x-free-quota-limit")),
		Remaining:      int(get("x-free-quota-remaining")),
		Reset:          get("x-free-quota-reset"),
		HeavyLimit:     int(get("x-free-heavy-quota-limit")),
		HeavyRemaining: int(get("x-free-heavy-quota-remaining")),
		HeavyReset:     get("x-free-heavy-quota-reset"),
		DemoLimit:      int(get("x-demo-quota-limit")),
		DemoRemaining:  int(get("x-demo-quota-remaining")),
		DemoReset:      get("x-demo-quota-reset"),
	}
	if quota.Limit == 0 && quota.HeavyLimit == 0 && quota.DemoLimit == 0 {
		return nil
	}
	return quota
}

func (c *Client) Request(ctx context.Context, method, path string, body any, query url.Values) (map[string]any, error) {
	methodUp := strings.ToUpper(method)

	var rawBody []byte
	var err error
	if methodUp == http.MethodPost && body != nil {
		rawBody, err = json.Marshal(body)
		if err != nil {
			return nil, err
		}
	}

	cq := canonicalQuery(query)
	target := c.BaseURL + path
	if cq != "" {
		target += "?" + cq
	}
	var bodyReader io.Reader
	if len(rawBody) > 0 {
		bodyReader = bytes.NewReader(rawBody)
	}
	req, err := http.NewRequestWithContext(ctx, methodUp, target, bodyReader)
	if err != nil {
		return nil, err
	}
	if len(rawBody) > 0 {
		req.Header.Set("Content-Type", "application/json")
	}
	req.Header.Set("User-Agent", "tiksave-go/"+Version)

	switch c.Mode() {
	case ModeMarketplace:
		req.Header.Set("x-api-market-key", c.APIKey)
	case ModeCredit:
		req.Header.Set("x-api-key", c.APIKey)
	default:
		sessTok, sessSec, err := c.ensureSession(ctx)
		if err != nil {
			return nil, err
		}
		ts := strconv.FormatInt(time.Now().UnixMilli(), 10)
		nonce := randomNonce()
		bodyHash := emptyBodySHA256
		if len(rawBody) > 0 {
			sum := sha256.Sum256(rawBody)
			bodyHash = hex.EncodeToString(sum[:])
		}
		canonical := fmt.Sprintf("%s\n%s\n%s\n%s\n%s\n%s", methodUp, path, cq, bodyHash, ts, nonce)
		req.Header.Set("x-tiksave-timestamp", ts)
		req.Header.Set("x-tiksave-nonce", nonce)
		req.Header.Set("x-tiksave-session", sessTok)
		req.Header.Set("x-tiksave-signature", hmacHex(canonical, sessSec))
	}

	resp, err := c.HTTP.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	if quota := parseQuota(resp.Header); quota != nil {
		c.mu.Lock()
		c.lastQuota = quota
		c.mu.Unlock()
	}

	rawResp, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	var out map[string]any
	_ = json.Unmarshal(rawResp, &out)
	if resp.StatusCode >= 400 {
		errCode, _ := out["error_code"].(string)
		if errCode == "" {
			errCode, _ = out["error"].(string)
		}
		errMsg, _ := out["message"].(string)
		if resp.StatusCode == 401 && errCode == "SESSION_EXPIRED_OR_INVALID" {
			c.mu.Lock()
			c.sessionToken = ""
			c.mu.Unlock()
		}
		retryAfter, _ := strconv.Atoi(resp.Header.Get("retry-after"))
		if retryAfter == 0 {
			if v, ok := out["retry_after"].(float64); ok {
				retryAfter = int(v)
			}
		}
		var quotaResetAt int64
		if v, ok := out["quota_reset_at"].(float64); ok {
			quotaResetAt = int64(v)
		}
		var quotaLimit int
		if v, ok := out["quota_limit"].(float64); ok {
			quotaLimit = int(v)
		}
		marketplaceURL, _ := out["marketplace_url"].(string)
		return nil, &APIError{
			Status:         resp.StatusCode,
			Code:           errCode,
			Message:        errMsg,
			RetryAfter:     retryAfter,
			QuotaResetAt:   quotaResetAt,
			QuotaLimit:     quotaLimit,
			MarketplaceURL: marketplaceURL,
			Body:           out,
		}
	}
	return out, nil
}

// SignedURL builds a signed download URL for the deprecated
// handshake path only. Credit keys travel in the x-api-key header,
// so they cannot ride in a URL; use DownloadAudio or DownloadPhotos,
// which return the bytes. The marketplace plan does not include
// audio or photo ZIP routes.
//
// Deprecated: migrate to NewCreditClient and DownloadAudio /
// DownloadPhotos.
func (c *Client) SignedURL(ctx context.Context, path string, query url.Values) (string, error) {
	if c.Mode() != ModeHandshake {
		msg := "Signed URLs are handshake-only, and the marketplace plan does not include audio or photo ZIP routes."
		if c.Mode() == ModeCredit {
			msg = "Signed URLs are handshake-only. With a credit key, use DownloadAudio or DownloadPhotos, which send the key in the x-api-key header and return the bytes."
		}
		return "", &APIError{
			Status:  400,
			Code:    "SIGNED_URL_HANDSHAKE_ONLY",
			Message: msg,
		}
	}
	sessTok, sessSec, err := c.ensureSession(ctx)
	if err != nil {
		return "", err
	}
	ts := strconv.FormatInt(time.Now().UnixMilli(), 10)
	nonce := randomNonce()
	cq := canonicalQuery(query)
	canonical := fmt.Sprintf("GET\n%s\n%s\n%s\n%s\n%s", path, cq, emptyBodySHA256, ts, nonce)
	auth := url.Values{
		"ts":      {ts},
		"nonce":   {nonce},
		"session": {sessTok},
		"sig":     {hmacHex(canonical, sessSec)},
	}
	prefix := ""
	if cq != "" {
		prefix = cq + "&"
	}
	return c.BaseURL + path + "?" + prefix + auth.Encode(), nil
}

func (c *Client) downloadBytes(ctx context.Context, path string, query url.Values) ([]byte, error) {
	if c.Mode() == ModeMarketplace {
		return nil, &APIError{
			Status:  400,
			Code:    "MEDIA_DOWNLOAD_NOT_ON_MARKETPLACE",
			Message: "Audio and photo ZIP downloads are not part of the marketplace plan. Use a credit key (ts_live_...) instead: " + AccountURL,
		}
	}
	cq := canonicalQuery(query)
	target := c.BaseURL + path
	if cq != "" {
		target += "?" + cq
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, target, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", "tiksave-go/"+Version)
	if c.Mode() == ModeCredit {
		req.Header.Set("x-api-key", c.APIKey)
	} else {
		sessTok, sessSec, err := c.ensureSession(ctx)
		if err != nil {
			return nil, err
		}
		ts := strconv.FormatInt(time.Now().UnixMilli(), 10)
		nonce := randomNonce()
		canonical := fmt.Sprintf("GET\n%s\n%s\n%s\n%s\n%s", path, cq, emptyBodySHA256, ts, nonce)
		req.Header.Set("x-tiksave-timestamp", ts)
		req.Header.Set("x-tiksave-nonce", nonce)
		req.Header.Set("x-tiksave-session", sessTok)
		req.Header.Set("x-tiksave-signature", hmacHex(canonical, sessSec))
	}
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	if resp.StatusCode >= 400 {
		var out map[string]any
		_ = json.Unmarshal(raw, &out)
		errCode, _ := out["error_code"].(string)
		if errCode == "" {
			errCode, _ = out["error"].(string)
		}
		errMsg, _ := out["message"].(string)
		return nil, &APIError{Status: resp.StatusCode, Code: errCode, Message: errMsg, Body: out}
	}
	return raw, nil
}

// DownloadAudio returns MP3 bytes with ID3 tags. Credit or handshake
// mode; costs 1 credit on the credit path.
func (c *Client) DownloadAudio(ctx context.Context, urlOrID string) ([]byte, error) {
	return c.downloadBytes(ctx, "/api/download/audio", url.Values{"url": {urlOrID}})
}

// DownloadPhotos returns photo carousel ZIP bytes. Credit or
// handshake mode; costs 1 credit on the credit path.
func (c *Client) DownloadPhotos(ctx context.Context, itemIDOrURL string, includeAudio bool) ([]byte, error) {
	return c.downloadBytes(ctx, "/api/download/photos", url.Values{
		"item_id":       {itemIDOrURL},
		"include_audio": {strconv.FormatBool(includeAudio)},
	})
}

func (c *Client) Health(ctx context.Context) (map[string]any, error) {
	base := c.BaseURL
	if c.Marketplace() {
		base = CreditBaseURL
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, base+"/api/health", nil)
	if err != nil {
		return nil, err
	}
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	var out map[string]any
	if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
		return nil, err
	}
	return out, nil
}

func (c *Client) post(ctx context.Context, path string, body map[string]any) (map[string]any, error) {
	if body == nil {
		body = map[string]any{}
	}
	for k, v := range body {
		if v == nil {
			delete(body, k)
		}
	}
	return c.Request(ctx, http.MethodPost, path, body, nil)
}

func isNumeric(s string) bool {
	if s == "" {
		return false
	}
	for _, r := range s {
		if r < '0' || r > '9' {
			return false
		}
	}
	return true
}

func userBody(username string, opts UserOptions) map[string]any {
	body := map[string]any{}
	if opts.Count != 0 {
		body["count"] = opts.Count
	}
	if opts.Cursor != "" {
		body["cursor"] = opts.Cursor
	}
	if opts.Region != "" {
		body["region"] = opts.Region
	}
	switch {
	case opts.SecUID != "":
		body["sec_uid"] = opts.SecUID
	case strings.HasPrefix(username, "MS4w"):
		body["sec_uid"] = username
	default:
		body["username"] = username
	}
	return body
}

func pageBody(opts PageOptions) map[string]any {
	body := map[string]any{}
	if opts.Count != 0 {
		body["count"] = opts.Count
	}
	if opts.Cursor != "" {
		body["cursor"] = opts.Cursor
	}
	if opts.Region != "" {
		body["region"] = opts.Region
	}
	return body
}

// Media and comments

// Download returns metadata plus quality variants with size_bytes in
// data.qualities. Media links expire after two hours; call again with
// the item ID for a fresh link.
func (c *Client) Download(ctx context.Context, urlOrID string) (map[string]any, error) {
	body := map[string]any{}
	if isNumeric(urlOrID) {
		body["item_id"] = urlOrID
	} else {
		body["url"] = urlOrID
	}
	return c.post(ctx, "/api/download", body)
}

func (c *Client) DownloadAudioURL(ctx context.Context, urlOrID string) (string, error) {
	return c.SignedURL(ctx, "/api/download/audio", url.Values{"url": {urlOrID}})
}

func (c *Client) DownloadPhotosURL(ctx context.Context, itemIDOrURL string, includeAudio bool) (string, error) {
	return c.SignedURL(ctx, "/api/download/photos", url.Values{
		"item_id":       {itemIDOrURL},
		"include_audio": {strconv.FormatBool(includeAudio)},
	})
}

func (c *Client) Comments(ctx context.Context, awemeIDOrURL string, count int) (map[string]any, error) {
	body := map[string]any{"count": count}
	if isNumeric(awemeIDOrURL) {
		body["aweme_id"] = awemeIDOrURL
	} else {
		body["url"] = awemeIDOrURL
	}
	return c.post(ctx, "/api/comments", body)
}

func (c *Client) CommentReplies(ctx context.Context, itemID, commentID string, count, cursor int) (map[string]any, error) {
	return c.post(ctx, "/api/comment/replies", map[string]any{
		"item_id": itemID, "comment_id": commentID, "count": count, "cursor": cursor,
	})
}

func (c *Client) Related(ctx context.Context, itemID string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/related", map[string]any{"item_id": itemID, "count": count})
}

// Search and discovery

func (c *Client) SearchVideo(ctx context.Context, keyword string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/search/video", map[string]any{"keyword": keyword, "count": count})
}

func (c *Client) SearchPhoto(ctx context.Context, keyword string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/search/photo", map[string]any{"keyword": keyword, "count": count})
}

func (c *Client) SearchGeneral(ctx context.Context, keyword string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/search/general", map[string]any{"keyword": keyword, "count": count})
}

func (c *Client) SearchUser(ctx context.Context, keyword string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/search/user", map[string]any{"keyword": keyword, "count": count})
}

func (c *Client) SearchSuggest(ctx context.Context, keyword string) (map[string]any, error) {
	return c.post(ctx, "/api/search/suggest", map[string]any{"keyword": keyword})
}

func (c *Client) Explore(ctx context.Context, count int, category, region string) (map[string]any, error) {
	body := map[string]any{"count": count}
	if category != "" {
		body["category"] = category
	}
	if region != "" {
		body["region"] = region
	}
	return c.post(ctx, "/api/explore", body)
}

func (c *Client) Recommend(ctx context.Context, count int, region string) (map[string]any, error) {
	body := map[string]any{"count": count}
	if region != "" {
		body["region"] = region
	}
	return c.post(ctx, "/api/recommend", body)
}

// Creators and playlists

func (c *Client) UserDetail(ctx context.Context, username string) (map[string]any, error) {
	return c.post(ctx, "/api/user/detail", userBody(username, UserOptions{}))
}

func (c *Client) UserPosts(ctx context.Context, username string, count int, cursor string) (map[string]any, error) {
	return c.post(ctx, "/api/user/posts", userBody(username, UserOptions{
		PageOptions: PageOptions{Count: count, Cursor: cursor},
	}))
}

func (c *Client) UserReposts(ctx context.Context, username string, opts UserOptions) (map[string]any, error) {
	return c.post(ctx, "/api/user/reposts", userBody(username, opts))
}

func (c *Client) UserFavorites(ctx context.Context, username string, opts UserOptions) (map[string]any, error) {
	return c.post(ctx, "/api/user/favorites", userBody(username, opts))
}

func (c *Client) UserStory(ctx context.Context, username string, opts UserOptions) (map[string]any, error) {
	return c.post(ctx, "/api/user/story", userBody(username, opts))
}

func (c *Client) UserPlaylists(ctx context.Context, username string, opts UserOptions) (map[string]any, error) {
	return c.post(ctx, "/api/user/playlists", userBody(username, opts))
}

func (c *Client) PlaylistPosts(ctx context.Context, mixID string, opts PageOptions) (map[string]any, error) {
	body := pageBody(opts)
	body["mix_id"] = mixID
	return c.post(ctx, "/api/playlist/posts", body)
}

// Music and hashtags

func (c *Client) MusicDetail(ctx context.Context, musicID, region string) (map[string]any, error) {
	body := map[string]any{"music_id": musicID}
	if region != "" {
		body["region"] = region
	}
	return c.post(ctx, "/api/music/detail", body)
}

func (c *Client) MusicPosts(ctx context.Context, musicID string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/music/posts", map[string]any{"music_id": musicID, "count": count})
}

func (c *Client) HashtagDetail(ctx context.Context, hashtag, region string) (map[string]any, error) {
	body := map[string]any{"hashtag": hashtag}
	if region != "" {
		body["region"] = region
	}
	return c.post(ctx, "/api/hashtag/detail", body)
}

func (c *Client) HashtagPosts(ctx context.Context, hashtag string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/hashtag/posts", map[string]any{"hashtag": hashtag, "count": count})
}

// Premium: credit or API.market key required (handshake returns 403)

// VideoTranscript is premium. Format is "json", "srt", or "vtt".
// Automatic captions can be inaccurate.
func (c *Client) VideoTranscript(ctx context.Context, itemIDOrURL, language, format string) (map[string]any, error) {
	body := map[string]any{}
	if isNumeric(itemIDOrURL) {
		body["item_id"] = itemIDOrURL
	} else {
		body["url"] = itemIDOrURL
	}
	if language != "" {
		body["language"] = language
	}
	if format != "" {
		body["format"] = format
	}
	return c.post(ctx, "/api/video/transcript", body)
}

// CreatorAnalytics is premium. Computed from recent posts, not
// official TikTok analytics.
func (c *Client) CreatorAnalytics(ctx context.Context, username string, sampleSize int) (map[string]any, error) {
	body := map[string]any{"username": username}
	if sampleSize != 0 {
		body["sample_size"] = sampleSize
	}
	return c.post(ctx, "/api/analytics/creator", body)
}

// UserFollowers is premium. One page of 30 per request; page with
// minCursor.
func (c *Client) UserFollowers(ctx context.Context, username string, count int, minCursor string) (map[string]any, error) {
	body := map[string]any{"username": username, "count": count}
	if minCursor != "" {
		body["min_cursor"] = minCursor
	}
	return c.post(ctx, "/api/user/followers", body)
}

// UserFollowing is premium. Private following lists return 403
// FOLLOWING_PRIVATE.
func (c *Client) UserFollowing(ctx context.Context, username string, count int, minCursor string) (map[string]any, error) {
	body := map[string]any{"username": username, "count": count}
	if minCursor != "" {
		body["min_cursor"] = minCursor
	}
	return c.post(ctx, "/api/user/following", body)
}

// UserSuggested is premium.
func (c *Client) UserSuggested(ctx context.Context, username string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/user/suggested", map[string]any{"username": username, "count": count})
}

// LiveSearch is premium. Live rooms can end at any time.
func (c *Client) LiveSearch(ctx context.Context, keyword string, count int) (map[string]any, error) {
	return c.post(ctx, "/api/live/search", map[string]any{"keyword": keyword, "count": count})
}

// LiveFeed is premium.
func (c *Client) LiveFeed(ctx context.Context) (map[string]any, error) {
	return c.post(ctx, "/api/live/feed", nil)
}

// LiveDetail is premium.
func (c *Client) LiveDetail(ctx context.Context, roomID string) (map[string]any, error) {
	return c.post(ctx, "/api/live/detail", map[string]any{"room_id": roomID})
}

// LiveCheckAlive is premium.
func (c *Client) LiveCheckAlive(ctx context.Context, roomID string) (map[string]any, error) {
	return c.post(ctx, "/api/live/check-alive", map[string]any{"room_id": roomID})
}

// LiveRanklist is premium. Top viewers; anchorID is derived from the
// room when empty.
func (c *Client) LiveRanklist(ctx context.Context, roomID, anchorID string) (map[string]any, error) {
	body := map[string]any{"room_id": roomID}
	if anchorID != "" {
		body["anchor_id"] = anchorID
	}
	return c.post(ctx, "/api/live/ranklist", body)
}

// LiveGifts is premium.
func (c *Client) LiveGifts(ctx context.Context) (map[string]any, error) {
	return c.post(ctx, "/api/live/gifts", nil)
}

// DramaCategories is premium. Indonesia-region catalog, metadata in
// Indonesian or English.
func (c *Client) DramaCategories(ctx context.Context, language string) (map[string]any, error) {
	body := map[string]any{}
	if language != "" {
		body["language"] = language
	}
	return c.post(ctx, "/api/drama/categories", body)
}

// DramaList is premium.
func (c *Client) DramaList(ctx context.Context, opts DramaOptions) (map[string]any, error) {
	return c.post(ctx, "/api/drama/list", dramaBody(opts))
}

// DramaDetail is premium.
func (c *Client) DramaDetail(ctx context.Context, dramaID, language string) (map[string]any, error) {
	body := map[string]any{"drama_id": dramaID}
	if language != "" {
		body["language"] = language
	}
	return c.post(ctx, "/api/drama/detail", body)
}

// DramaEpisodes is premium. Episode list only; use Download with an
// episode item ID for media.
func (c *Client) DramaEpisodes(ctx context.Context, dramaID string, opts DramaOptions) (map[string]any, error) {
	body := dramaBody(opts)
	body["drama_id"] = dramaID
	return c.post(ctx, "/api/drama/episodes", body)
}

// DramaRecommendations is premium.
func (c *Client) DramaRecommendations(ctx context.Context, dramaID string, opts DramaOptions) (map[string]any, error) {
	body := dramaBody(opts)
	body["drama_id"] = dramaID
	return c.post(ctx, "/api/drama/recommendations", body)
}

func dramaBody(opts DramaOptions) map[string]any {
	body := map[string]any{}
	if opts.Language != "" {
		body["language"] = opts.Language
	}
	if opts.StoreRegion != "" {
		body["store_region"] = opts.StoreRegion
	}
	if opts.Count != 0 {
		body["count"] = opts.Count
	}
	if opts.Cursor != "" {
		body["cursor"] = opts.Cursor
	}
	return body
}
