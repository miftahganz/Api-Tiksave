import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import warnings
from typing import Any, Dict, Optional

EMPTY_BODY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
AUTH_QUERY_KEYS = {"ts", "timestamp", "sig", "signature", "nonce", "session"}

VERSION = "0.2.0"
CREDIT_BASE_URL = "https://api.tiksave.web.id"
# Deprecated alias. Same gateway; the free handshake path is deprecated.
FREE_BASE_URL = CREDIT_BASE_URL
# Where credit API keys (ts_live_...) are created and topped up.
ACCOUNT_URL = "https://tiksave.web.id/akun"
HANDSHAKE_DEPRECATION_MESSAGE = (
    "TikSave free handshake mode is deprecated and will be retired. "
    "Create an account, make an API key, and pass it as api_key "
    f"(ts_live_...): {ACCOUNT_URL}"
)
MARKETPLACE_BASE_URL = "https://prod.api.market/api/v1/mxltic/tiktok-data-api"
MARKETPLACE_URL = "https://api.market/store/mxltic/tiktok-data-api"

# Endpoints that need a credit or API.market key. The deprecated
# handshake path returns 403 PREMIUM_ENDPOINT for these.
PREMIUM_ENDPOINTS = (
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
)


class TikSaveError(Exception):
    def __init__(
        self,
        message: str,
        status: int,
        body: Optional[Dict[str, Any]] = None,
        retry_after: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.body = body or {}
        # Stable machine-readable code, for example PREMIUM_ENDPOINT.
        self.code = self.body.get("error_code") or self.body.get("error")
        self.error_code = self.code
        self.retry_after = retry_after or self.body.get("retry_after")
        # Unix seconds when the daily free quota resets, on quota errors.
        self.quota_reset_at = self.body.get("quota_reset_at")
        self.quota_limit = self.body.get("quota_limit")
        self.marketplace_url = self.body.get("marketplace_url")

    @property
    def is_premium_endpoint(self) -> bool:
        return self.code == "PREMIUM_ENDPOINT"

    @property
    def is_invalid_api_key(self) -> bool:
        # 401 INVALID_API_KEY: wrong, disabled, or expired credit key.
        return self.code == "INVALID_API_KEY"

    @property
    def is_quota_exceeded(self) -> bool:
        return self.code in (
            "FREE_QUOTA_EXCEEDED",
            "FREE_HEAVY_QUOTA_EXCEEDED",
            "DEMO_QUOTA_EXCEEDED",
        )


def _canonical_query(params: Optional[Dict[str, Any]]) -> str:
    if not params:
        return ""
    pairs = [
        (str(k), str(v))
        for k, v in params.items()
        if v is not None and str(k) not in AUTH_QUERY_KEYS
    ]
    pairs.sort(key=lambda x: (x[0], x[1]))
    return "&".join(
        f"{urllib.parse.quote(k, safe='~-._')}={urllib.parse.quote(v, safe='~-._')}"
        for k, v in pairs
    )


def _clean(body: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in body.items() if v is not None}


def _parse_quota(headers: Any) -> Optional[Dict[str, int]]:
    names = {
        "limit": "x-free-quota-limit",
        "remaining": "x-free-quota-remaining",
        "reset": "x-free-quota-reset",
        "heavy_limit": "x-free-heavy-quota-limit",
        "heavy_remaining": "x-free-heavy-quota-remaining",
        "heavy_reset": "x-free-heavy-quota-reset",
        "demo_limit": "x-demo-quota-limit",
        "demo_remaining": "x-demo-quota-remaining",
        "demo_reset": "x-demo-quota-reset",
    }
    quota: Dict[str, int] = {}
    for key, header in names.items():
        raw = headers.get(header) if headers is not None else None
        if raw is not None and str(raw).lstrip("-").isdigit():
            quota[key] = int(raw)
    return quota or None


class TikSaveClient:
    """Client for the TikSave API.

    Primary mode is a credit API key (ts_live_...): pass it as api_key.
    Requests go to api.tiksave.web.id with the x-api-key header, all 38
    endpoints are available, and each successful request costs 1 credit.
    Create a key at https://tiksave.web.id/akun.

    An API.market key goes in marketplace_key and calls the marketplace
    gateway. A bare api_key without the ts_live_ prefix is still treated
    as an API.market key, as in SDK 0.1.x.

    With no key at all the deprecated free handshake path is used:
    22 core endpoints, 50 requests per day per IP. It will be retired;
    migrate to a credit key.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: str = "",
        marketplace_key: str = "",
        device_id: str = "",
        device_token: str = "",
        client_id: str = "tiksave_py",
        platform: str = "python",
        timeout: float = 30.0,
    ) -> None:
        if api_key and marketplace_key:
            raise TikSaveError(
                "Pass either api_key (credit key, ts_live_...) or "
                "marketplace_key (API.market), not both.",
                400,
                {"error_code": "AMBIGUOUS_API_KEY"},
            )
        if marketplace_key:
            self.mode = "marketplace"
            self.api_key = marketplace_key
        elif api_key.startswith("ts_live_"):
            self.mode = "credit"
            self.api_key = api_key
        elif api_key:
            # 0.1.x behavior: a bare api_key was an API.market key.
            self.mode = "marketplace"
            self.api_key = api_key
        else:
            self.mode = "handshake"
            self.api_key = ""
            warnings.warn(
                HANDSHAKE_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=2
            )
        self.marketplace = self.mode == "marketplace"
        self.credit = self.mode == "credit"
        fallback = MARKETPLACE_BASE_URL if self.marketplace else CREDIT_BASE_URL
        self.base_url = (base_url or fallback).rstrip("/")
        self.device_id = device_id
        self.device_token = device_token
        self.client_id = client_id
        self.platform = platform
        self.timeout = timeout
        # Quota headers from the most recent free-path response.
        self.last_quota: Optional[Dict[str, int]] = None
        self._session_token = ""
        self._session_secret = ""
        self._expires_at = 0

    def _post_json(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=raw,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": f"tiksave-python/{VERSION}",
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _ensure_session(self) -> None:
        now_ms = int(time.time() * 1000)
        if self._session_token and now_ms < self._expires_at - 60_000:
            return
        if not self.device_token:
            try:
                reg = self._post_json(
                    "/api/device/register",
                    {
                        **({"device_id": self.device_id} if self.device_id else {}),
                        "client_id": self.client_id,
                        "platform": self.platform,
                    },
                )
                data = reg.get("data") or {}
                if data.get("device_token"):
                    self.device_id = data["device_id"]
                    self.device_token = data["device_token"]
            except Exception:
                pass

        hs = self._post_json(
            "/api/auth/handshake",
            {
                **({"device_id": self.device_id} if self.device_id else {}),
                **({"device_token": self.device_token} if self.device_token else {}),
                "client_id": self.client_id,
            },
        )
        data = hs.get("data") or {}
        if not data.get("session_token"):
            raise TikSaveError("Handshake failed", 500, hs)
        self._session_token = data["session_token"]
        self._session_secret = data["session_secret"]
        self._expires_at = int(data["expires_at"])

    def request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        query: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        method_up = method.upper()
        raw_bytes = (
            json.dumps(_clean(body), separators=(",", ":")).encode("utf-8")
            if method_up == "POST" and body is not None
            else b""
        )
        cq = _canonical_query(query)
        url = f"{self.base_url}{path}" + (f"?{cq}" if cq else "")
        headers = {
            "Accept": "application/json",
            "User-Agent": f"tiksave-python/{VERSION}",
        }
        if raw_bytes:
            headers["Content-Type"] = "application/json"

        if self.mode == "marketplace":
            headers["x-api-market-key"] = self.api_key
        elif self.mode == "credit":
            headers["x-api-key"] = self.api_key
        else:
            self._ensure_session()
            ts = str(int(time.time() * 1000))
            nonce = str(uuid.uuid4())
            body_hash = (
                hashlib.sha256(raw_bytes).hexdigest()
                if raw_bytes
                else EMPTY_BODY_SHA256
            )
            canonical = f"{method_up}\n{path}\n{cq}\n{body_hash}\n{ts}\n{nonce}"
            sig = hmac.new(
                self._session_secret.encode("utf-8"),
                canonical.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers.update(
                {
                    "x-tiksave-timestamp": ts,
                    "x-tiksave-nonce": nonce,
                    "x-tiksave-session": self._session_token,
                    "x-tiksave-signature": sig,
                }
            )

        req = urllib.request.Request(
            url,
            data=raw_bytes if raw_bytes else None,
            method=method_up,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                quota = _parse_quota(resp.headers)
                if quota:
                    self.last_quota = quota
                data = json.loads(resp.read().decode("utf-8"))
                if quota and isinstance(data, dict):
                    data["quota"] = quota
                return data
        except urllib.error.HTTPError as exc:
            raw_err = exc.read().decode("utf-8", errors="replace")
            try:
                err_body = json.loads(raw_err)
            except Exception:
                err_body = {"message": raw_err}
            if exc.code == 401 and err_body.get("error") == "SESSION_EXPIRED_OR_INVALID":
                self._session_token = ""
            ra = exc.headers.get("retry-after") if exc.headers else None
            raise TikSaveError(
                err_body.get("message") or f"HTTP {exc.code}",
                exc.code,
                err_body,
                int(ra) if ra and ra.isdigit() else None,
            ) from exc

    def signed_url(self, path: str, query: Dict[str, Any]) -> str:
        """Signed download URL for the deprecated handshake path only.

        Credit keys travel in the x-api-key header, so they cannot ride
        in a URL; use download_audio / download_photos, which return
        the bytes. The marketplace plan does not include audio or
        photo ZIP routes.
        """
        if self.mode != "handshake":
            raise TikSaveError(
                "Signed URLs are handshake-only. With a credit key, use "
                "download_audio() or download_photos(), which send the "
                "key in the x-api-key header and return the bytes."
                if self.mode == "credit"
                else "Signed URLs are handshake-only, and the marketplace "
                "plan does not include audio or photo ZIP routes.",
                400,
                {"error_code": "SIGNED_URL_HANDSHAKE_ONLY"},
            )
        self._ensure_session()
        ts = str(int(time.time() * 1000))
        nonce = str(uuid.uuid4())
        cq = _canonical_query(query)
        canonical = f"GET\n{path}\n{cq}\n{EMPTY_BODY_SHA256}\n{ts}\n{nonce}"
        sig = hmac.new(
            self._session_secret.encode("utf-8"),
            canonical.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        auth_qs = urllib.parse.urlencode(
            {"ts": ts, "nonce": nonce, "session": self._session_token, "sig": sig}
        )
        prefix = f"{cq}&" if cq else ""
        return f"{self.base_url}{path}?{prefix}{auth_qs}"

    def _download_bytes(self, path: str, query: Dict[str, Any]) -> bytes:
        if self.mode == "marketplace":
            raise TikSaveError(
                "Audio and photo ZIP downloads are not part of the "
                "marketplace plan. Use a credit key (ts_live_...) "
                f"instead: {ACCOUNT_URL}",
                400,
                {"error_code": "MEDIA_DOWNLOAD_NOT_ON_MARKETPLACE"},
            )
        cq = _canonical_query(query)
        url = f"{self.base_url}{path}" + (f"?{cq}" if cq else "")
        headers = {"User-Agent": f"tiksave-python/{VERSION}"}
        if self.mode == "credit":
            headers["x-api-key"] = self.api_key
        else:
            self._ensure_session()
            ts = str(int(time.time() * 1000))
            nonce = str(uuid.uuid4())
            canonical = f"GET\n{path}\n{cq}\n{EMPTY_BODY_SHA256}\n{ts}\n{nonce}"
            sig = hmac.new(
                self._session_secret.encode("utf-8"),
                canonical.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers.update(
                {
                    "x-tiksave-timestamp": ts,
                    "x-tiksave-nonce": nonce,
                    "x-tiksave-session": self._session_token,
                    "x-tiksave-signature": sig,
                }
            )
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            raw_err = exc.read().decode("utf-8", errors="replace")
            try:
                err_body = json.loads(raw_err)
            except Exception:
                err_body = {"message": raw_err}
            raise TikSaveError(
                err_body.get("message") or f"HTTP {exc.code}", exc.code, err_body
            ) from exc

    def download_audio(self, url_or_id: str) -> bytes:
        """MP3 bytes with ID3 tags. Credit or handshake mode.

        Costs 1 credit on the credit path.
        """
        return self._download_bytes("/api/download/audio", {"url": url_or_id})

    def download_photos(self, item_id_or_url: str, include_audio: bool = False) -> bytes:
        """Photo carousel ZIP bytes. Credit or handshake mode.

        Costs 1 credit on the credit path.
        """
        return self._download_bytes(
            "/api/download/photos",
            {
                "item_id": item_id_or_url,
                "include_audio": str(include_audio).lower(),
            },
        )

    def health(self) -> Dict[str, Any]:
        base = CREDIT_BASE_URL if self.marketplace else self.base_url
        with urllib.request.urlopen(f"{base}/api/health", timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def _post(self, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.request("POST", path, body or {})

    @staticmethod
    def _user_body(username: str, sec_uid: Optional[str], extra: Dict[str, Any]) -> Dict[str, Any]:
        body = dict(extra)
        if sec_uid:
            body["sec_uid"] = sec_uid
        elif username.startswith("MS4w"):
            body["sec_uid"] = username
        else:
            body["username"] = username
        return body

    # Media and comments

    def download(self, url_or_id: str, fresh: bool = False) -> Dict[str, Any]:
        """Metadata plus quality variants with size_bytes in data.qualities.

        Media links expire after two hours. Call again with the item ID
        for a fresh link.
        """
        body: Dict[str, Any] = (
            {"item_id": url_or_id} if url_or_id.isdigit() else {"url": url_or_id}
        )
        body["fresh"] = fresh
        return self._post("/api/download", body)

    def download_audio_url(self, url_or_id: str) -> str:
        return self.signed_url("/api/download/audio", {"url": url_or_id})

    def download_photos_url(self, item_id_or_url: str, include_audio: bool = False) -> str:
        return self.signed_url(
            "/api/download/photos",
            {"item_id": item_id_or_url, "include_audio": str(include_audio).lower()},
        )

    def comments(self, aweme_id_or_url: str, count: int = 20, cursor: int = 0) -> Dict[str, Any]:
        body: Dict[str, Any] = (
            {"aweme_id": aweme_id_or_url}
            if aweme_id_or_url.isdigit()
            else {"url": aweme_id_or_url}
        )
        body.update({"count": count, "cursor": cursor})
        return self._post("/api/comments", body)

    def comment_replies(self, item_id: str, comment_id: str, count: int = 20, cursor: int = 0) -> Dict[str, Any]:
        return self._post(
            "/api/comment/replies",
            {"item_id": item_id, "comment_id": comment_id, "count": count, "cursor": cursor},
        )

    def related(self, item_id: str, count: int = 12) -> Dict[str, Any]:
        return self._post("/api/related", {"item_id": item_id, "count": count})

    # Search and discovery

    def search_video(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/search/video", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_photo(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/search/photo", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_general(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/search/general", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_user(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/search/user", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_suggest(self, keyword: str, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/search/suggest", {"keyword": keyword, "region": region})

    def explore(self, count: int = 12, cursor: int = 0, category: str = "trending", region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/explore", {"count": count, "cursor": cursor, "category": category, "region": region})

    def recommend(self, count: int = 12, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/recommend", {"count": count, "region": region})

    # Creators and playlists

    def user_detail(self, username: str, sec_uid: Optional[str] = None) -> Dict[str, Any]:
        return self._post("/api/user/detail", self._user_body(username, sec_uid, {}))

    def user_posts(self, username: str, count: int = 16, cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        return self._post("/api/user/posts", self._user_body(username, sec_uid, {"count": count, "cursor": cursor}))

    def user_reposts(self, username: str, count: int = 16, cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        return self._post("/api/user/reposts", self._user_body(username, sec_uid, {"count": count, "cursor": cursor}))

    def user_favorites(self, username: str, count: int = 16, cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        return self._post("/api/user/favorites", self._user_body(username, sec_uid, {"count": count, "cursor": cursor}))

    def user_story(self, username: str, count: int = 10, cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        return self._post("/api/user/story", self._user_body(username, sec_uid, {"count": count, "cursor": cursor}))

    def user_playlists(self, username: str, count: int = 20, cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        return self._post("/api/user/playlists", self._user_body(username, sec_uid, {"count": count, "cursor": cursor}))

    def playlist_posts(self, mix_id: str, count: int = 20, cursor: str = "0", region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/playlist/posts", {"mix_id": mix_id, "count": count, "cursor": cursor, "region": region})

    # Music and hashtags

    def music_detail(self, music_id: str, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/music/detail", {"music_id": music_id, "region": region})

    def music_posts(self, music_id: str, count: int = 20, cursor: str = "0", region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/music/posts", {"music_id": music_id, "count": count, "cursor": cursor, "region": region})

    def hashtag_detail(self, hashtag: str, region: str = "ID") -> Dict[str, Any]:
        return self._post("/api/hashtag/detail", {"hashtag": hashtag, "region": region})

    def hashtag_posts(self, hashtag: str = "", count: int = 20, cursor: str = "0", region: str = "ID", challenge_id: Optional[str] = None) -> Dict[str, Any]:
        return self._post(
            "/api/hashtag/posts",
            {"hashtag": hashtag or None, "challenge_id": challenge_id, "count": count, "cursor": cursor, "region": region},
        )

    # Premium: credit or API.market key required (handshake returns 403)

    def video_transcript(
        self,
        item_id_or_url: str,
        language: Optional[str] = None,
        format: str = "json",
        fresh: bool = False,
    ) -> Dict[str, Any]:
        """Premium. Segments, or SRT/VTT text with format="srt" or "vtt".

        Automatic captions can be inaccurate.
        """
        body: Dict[str, Any] = (
            {"item_id": item_id_or_url}
            if item_id_or_url.isdigit()
            else {"url": item_id_or_url}
        )
        body.update({"language": language, "format": format, "fresh": fresh})
        return self._post("/api/video/transcript", body)

    def creator_analytics(self, username: str, sample_size: int = 30, fresh: bool = False) -> Dict[str, Any]:
        """Premium. Computed from recent posts, not official TikTok analytics."""
        return self._post(
            "/api/analytics/creator",
            {"username": username, "sample_size": sample_size, "fresh": fresh},
        )

    def user_followers(self, username: str = "", count: int = 30, min_cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        """Premium. One page of 30 per request; page with min_cursor."""
        return self._post(
            "/api/user/followers",
            {"username": None if sec_uid else username, "secUid": sec_uid, "count": count, "min_cursor": min_cursor},
        )

    def user_following(self, username: str = "", count: int = 30, min_cursor: str = "0", sec_uid: Optional[str] = None) -> Dict[str, Any]:
        """Premium. Private following lists return 403 FOLLOWING_PRIVATE."""
        return self._post(
            "/api/user/following",
            {"username": None if sec_uid else username, "secUid": sec_uid, "count": count, "min_cursor": min_cursor},
        )

    def user_suggested(self, username: str = "", count: int = 30, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Premium."""
        return self._post(
            "/api/user/suggested",
            {"username": None if user_id else username, "user_id": user_id, "count": count},
        )

    def live_search(self, keyword: str, count: int = 12, cursor: int = 0) -> Dict[str, Any]:
        """Premium. Live rooms can end at any time."""
        return self._post("/api/live/search", {"keyword": keyword, "count": count, "cursor": cursor})

    def live_feed(self) -> Dict[str, Any]:
        """Premium."""
        return self._post("/api/live/feed", {})

    def live_detail(self, room_id: str) -> Dict[str, Any]:
        """Premium."""
        return self._post("/api/live/detail", {"room_id": room_id})

    def live_check_alive(self, room_id: str) -> Dict[str, Any]:
        """Premium."""
        return self._post("/api/live/check-alive", {"room_id": room_id})

    def live_ranklist(self, room_id: str, anchor_id: Optional[str] = None) -> Dict[str, Any]:
        """Premium. Top viewers; anchor_id is derived from the room when omitted."""
        return self._post("/api/live/ranklist", {"room_id": room_id, "anchor_id": anchor_id})

    def live_gifts(self) -> Dict[str, Any]:
        """Premium."""
        return self._post("/api/live/gifts", {})

    def drama_categories(self, language: str = "id") -> Dict[str, Any]:
        """Premium. Indonesia-region catalog, metadata in Indonesian or English."""
        return self._post("/api/drama/categories", {"language": language})

    def drama_list(
        self,
        count: int = 20,
        cursor: str = "0",
        language: str = "id",
        store_region: str = "ID",
        theme_type: str = "10",
    ) -> Dict[str, Any]:
        """Premium."""
        return self._post(
            "/api/drama/list",
            {"count": count, "cursor": cursor, "language": language, "store_region": store_region, "theme_type": theme_type},
        )

    def drama_detail(self, drama_id: str, language: str = "id") -> Dict[str, Any]:
        """Premium."""
        return self._post("/api/drama/detail", {"drama_id": drama_id, "language": language})

    def drama_episodes(
        self,
        drama_id: str,
        count: int = 24,
        cursor: str = "0",
        language: str = "id",
        store_region: str = "ID",
    ) -> Dict[str, Any]:
        """Premium. Episode list only; use download with an episode item ID for media."""
        return self._post(
            "/api/drama/episodes",
            {"drama_id": drama_id, "count": count, "cursor": cursor, "language": language, "store_region": store_region},
        )

    def drama_recommendations(
        self,
        drama_id: str,
        count: int = 20,
        cursor: str = "0",
        language: str = "id",
        store_region: str = "ID",
        author_uid: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Premium."""
        return self._post(
            "/api/drama/recommendations",
            {
                "drama_id": drama_id,
                "author_uid": author_uid,
                "count": count,
                "cursor": cursor,
                "language": language,
                "store_region": store_region,
            },
        )
