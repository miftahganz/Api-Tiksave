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

const emptyBodySHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

type APIError struct {
	Status     int
	Code       string
	Message    string
	RetryAfter int
}

func (e *APIError) Error() string {
	return fmt.Sprintf("tiksave HTTP %d (%s): %s", e.Status, e.Code, e.Message)
}

type Client struct {
	BaseURL     string
	DeviceID    string
	DeviceToken string
	ClientID    string
	Platform    string
	HTTP        *http.Client

	mu            sync.Mutex
	sessionToken  string
	sessionSecret string
	expiresAt     int64
}

func NewClient(baseURL string) *Client {
	if baseURL == "" {
		baseURL = "https://api.tiksave.web.id"
	}
	return &Client{
		BaseURL:  strings.TrimRight(baseURL, "/"),
		ClientID: "tiksave_go",
		Platform: "go",
		HTTP:     &http.Client{Timeout: 30 * time.Second},
	}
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

func (c *Client) Request(ctx context.Context, method, path string, body any, query url.Values) (map[string]any, error) {
	sessTok, sessSec, err := c.ensureSession(ctx)
	if err != nil {
		return nil, err
	}
	methodUp := strings.ToUpper(method)
	ts := strconv.FormatInt(time.Now().UnixMilli(), 10)
	nonce := randomNonce()

	var rawBody []byte
	bodyHash := emptyBodySHA256
	if methodUp == http.MethodPost && body != nil {
		rawBody, err = json.Marshal(body)
		if err != nil {
			return nil, err
		}
		sum := sha256.Sum256(rawBody)
		bodyHash = hex.EncodeToString(sum[:])
	}

	cq := canonicalQuery(query)
	canonical := fmt.Sprintf("%s\n%s\n%s\n%s\n%s\n%s", methodUp, path, cq, bodyHash, ts, nonce)
	sig := hmacHex(canonical, sessSec)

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
	req.Header.Set("x-tiksave-timestamp", ts)
	req.Header.Set("x-tiksave-nonce", nonce)
	req.Header.Set("x-tiksave-session", sessTok)
	req.Header.Set("x-tiksave-signature", sig)

	resp, err := c.HTTP.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	rawResp, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	var out map[string]any
	_ = json.Unmarshal(rawResp, &out)
	if resp.StatusCode >= 400 {
		errCode, _ := out["error"].(string)
		errMsg, _ := out["message"].(string)
		if resp.StatusCode == 401 && errCode == "SESSION_EXPIRED_OR_INVALID" {
			c.mu.Lock()
			c.sessionToken = ""
			c.mu.Unlock()
		}
		ra, _ := strconv.Atoi(resp.Header.Get("retry-after"))
		return nil, &APIError{Status: resp.StatusCode, Code: errCode, Message: errMsg, RetryAfter: ra}
	}
	return out, nil
}

func (c *Client) Download(ctx context.Context, urlOrID string) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/download", map[string]any{"url": urlOrID}, nil)
}

func (c *Client) SearchVideo(ctx context.Context, keyword string, count int) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/search/video", map[string]any{"keyword": keyword, "count": count}, nil)
}

func (c *Client) SearchSuggest(ctx context.Context, keyword string) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/search/suggest", map[string]any{"keyword": keyword}, nil)
}

func (c *Client) UserDetail(ctx context.Context, uniqueID string) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/user/detail", map[string]any{"unique_id": uniqueID}, nil)
}

func (c *Client) UserPosts(ctx context.Context, uniqueID string, count int, cursor string) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/user/posts", map[string]any{"unique_id": uniqueID, "count": count, "cursor": cursor}, nil)
}

func (c *Client) Comments(ctx context.Context, urlOrID string, count int) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/comments", map[string]any{"url": urlOrID, "count": count}, nil)
}

func (c *Client) HashtagPosts(ctx context.Context, hashtag string, count int) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/hashtag/posts", map[string]any{"hashtag": hashtag, "count": count}, nil)
}

func (c *Client) MusicPosts(ctx context.Context, musicID string, count int) (map[string]any, error) {
	return c.Request(ctx, http.MethodPost, "/api/music/posts", map[string]any{"music_id": musicID, "count": count}, nil)
}
