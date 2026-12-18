# Changelog

## 0.2.0

All SDKs: JavaScript/TypeScript (npm and JSR), Python, and Go.

- Credit API key mode is now the primary path. Create an account at https://tiksave.web.id/akun, make a key (`ts_live_...`), and pass it as `apiKey` in JS, `api_key` in Python, or `NewCreditClient` in Go. Requests go to api.tiksave.web.id with the `x-api-key` header, all 38 endpoints are available with premium included, and each successful request costs 1 credit. Credit does not expire.
- The free handshake path is deprecated and will be retired. It still works in this release: 22 core endpoints, 50 requests per day per IP. JS logs a one-time deprecation warning and Python raises a `DeprecationWarning` when a client is constructed with no key; Go marks `NewClient` and `SignedURL` as deprecated in godoc. No retirement date has been announced yet.
- API.market mode is unchanged and now has explicit names: `marketplaceKey` in JS, `marketplace_key` in Python, `NewMarketplaceClient` in Go. A bare `apiKey` / `api_key` without the `ts_live_` prefix is still treated as an API.market key, as in 0.1.x, so existing marketplace code keeps working. Passing both keys is an error (`AMBIGUOUS_API_KEY`).
- New byte helpers for audio and photo ZIP downloads in credit and handshake modes: `downloadAudio` / `downloadPhotos` in JS, `download_audio` / `download_photos` in Python, `DownloadAudio` / `DownloadPhotos` in Go. The credit key travels in a header, so signed URLs stay handshake-only and now refuse other modes with `SIGNED_URL_HANDSHAKE_ONLY` (previously `FREE_PATH_ONLY`). The marketplace plan still does not include audio or photo ZIP routes (`MEDIA_DOWNLOAD_NOT_ON_MARKETPLACE`).
- Clients expose their auth mode (`mode` in JS and Python, `Mode()` in Go), and errors expose an invalid-key check (`isInvalidApiKey` / `is_invalid_api_key` / `IsInvalidAPIKey()`) for 401 `INVALID_API_KEY`.
- READMEs and examples rewritten around the credit key, with migration steps from the handshake path. New `examples/credit.*` in JS and Python and `ExampleNewCreditClient` in Go.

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
