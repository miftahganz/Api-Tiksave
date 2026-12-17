# Changelog

## 0.1.3

All SDKs: JavaScript/TypeScript (npm and JSR), Python, and Go.

- Typed helpers for all 38 endpoints. The 16 premium endpoints are new: live search, detail, check-alive, feed, ranklist, and gifts; drama categories, list, detail, episodes, and recommendations; video transcript with SRT/VTT export; creator analytics; followers, following, and suggested accounts. Go previously covered 8 endpoints and now covers all 38.
- Two authentication modes in every SDK. Without a key, the free handshake path covers the 22 core endpoints at 50 requests per day per IP. With an API.market key (`apiKey` in JS, `api_key` in Python, `NewMarketplaceClient` in Go), helpers call the marketplace gateway and all 38 endpoints are available under plan quotas.
- Errors expose typed fields: stable `error_code`, `retry_after`, `quota_reset_at`, `quota_limit`, and `marketplace_url`, plus premium and quota checks (`isPremiumEndpoint` / `is_premium_endpoint` / `IsPremiumEndpoint()`, and the quota equivalents).
- Daily free-path quota headers are readable after each request (`lastQuota` in JS, `last_quota` in Python, `LastQuota()` in Go).
- Correct request fields per the current OpenAPI spec: `username` and `sec_uid` for creator endpoints, `aweme_id` for comments, `item_id` for numeric download and transcript inputs.
- Runnable examples for the free path and the marketplace key in each SDK, and offline tests with mock servers. The Go live test now runs only with `TIKSAVE_LIVE_TEST=1`.
- READMEs rewritten: both auth modes, plan prices, method tables for all 38 endpoints, error fields, and stated limits for transcripts, analytics, drama, follower lists, and live rooms.

Audio MP3 and photo ZIP signed URLs stay free-path only; they are not part of the marketplace plan.

## 0.1.2

- Documentation synced with the 38-endpoint API, free quota of 50 requests per day, and premium endpoint boundary.
