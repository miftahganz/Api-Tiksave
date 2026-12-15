import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Dict, Optional

EMPTY_BODY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
AUTH_QUERY_KEYS = {"ts", "timestamp", "sig", "signature", "nonce", "session"}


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
        self.code = self.body.get("error")
        self.retry_after = retry_after or self.body.get("retry_after")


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


class TikSaveClient:
    def __init__(
        self,
        base_url: str = "https://api.tiksave.web.id",
        device_id: str = "",
        device_token: str = "",
        client_id: str = "tiksave_py",
        platform: str = "python",
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.device_id = device_id
        self.device_token = device_token
        self.client_id = client_id
        self.platform = platform
        self.timeout = timeout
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
                "User-Agent": "tiksave-python/0.1.0",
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
        self._ensure_session()
        method_up = method.upper()
        ts = str(int(time.time() * 1000))
        nonce = str(uuid.uuid4())
        raw_bytes = (
            json.dumps(body, separators=(",", ":")).encode("utf-8")
            if method_up == "POST" and body is not None
            else b""
        )
        body_hash = (
            hashlib.sha256(raw_bytes).hexdigest() if raw_bytes else EMPTY_BODY_SHA256
        )
        cq = _canonical_query(query)
        canonical = f"{method_up}\n{path}\n{cq}\n{body_hash}\n{ts}\n{nonce}"
        sig = hmac.new(
            self._session_secret.encode("utf-8"),
            canonical.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        url = f"{self.base_url}{path}" + (f"?{cq}" if cq else "")
        headers = {
            "Accept": "application/json",
            "User-Agent": "tiksave-python/0.1.0",
            "x-tiksave-timestamp": ts,
            "x-tiksave-nonce": nonce,
            "x-tiksave-session": self._session_token,
            "x-tiksave-signature": sig,
        }
        if raw_bytes:
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(
            url,
            data=raw_bytes if raw_bytes else None,
            method=method_up,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw_err = exc.read().decode("utf-8", errors="replace")
            try:
                err_body = json.loads(raw_err)
            except Exception:
                err_body = {"message": raw_err}
            if exc.code == 401 and err_body.get("error") == "SESSION_EXPIRED_OR_INVALID":
                self._session_token = ""
            ra = exc.headers.get("retry-after")
            raise TikSaveError(
                err_body.get("message") or f"HTTP {exc.code}",
                exc.code,
                err_body,
                int(ra) if ra and ra.isdigit() else None,
            ) from exc

    def signed_url(self, path: str, query: Dict[str, Any]) -> str:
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

    def health(self) -> Dict[str, Any]:
        with urllib.request.urlopen(f"{self.base_url}/api/health", timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def download(self, url_or_id: str) -> Dict[str, Any]:
        return self.request("POST", "/api/download", {"url": url_or_id})

    def download_audio_url(self, url_or_id: str) -> str:
        return self.signed_url("/api/download/audio", {"url": url_or_id})

    def download_photos_url(self, item_id_or_url: str, include_audio: bool = False) -> str:
        return self.signed_url(
            "/api/download/photos",
            {"item_id": item_id_or_url, "include_audio": str(include_audio).lower()},
        )

    def search_video(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/search/video", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_photo(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/search/photo", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_general(self, keyword: str, count: int = 12, cursor: int = 0, region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/search/general", {"keyword": keyword, "count": count, "cursor": cursor, "region": region})

    def search_user(self, keyword: str, count: int = 12, cursor: int = 0) -> Dict[str, Any]:
        return self.request("POST", "/api/search/user", {"keyword": keyword, "count": count, "cursor": cursor})

    def search_suggest(self, keyword: str) -> Dict[str, Any]:
        return self.request("POST", "/api/search/suggest", {"keyword": keyword})

    def explore(self, count: int = 12, category: str = "trending", region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/explore", {"count": count, "category": category, "region": region})

    def recommend(self, count: int = 12, region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/recommend", {"count": count, "region": region})

    def related(self, item_id: str, count: int = 12) -> Dict[str, Any]:
        return self.request("POST", "/api/related", {"item_id": item_id, "count": count})

    def comments(self, url_or_id: str, count: int = 20, cursor: int = 0) -> Dict[str, Any]:
        return self.request("POST", "/api/comments", {"url": url_or_id, "count": count, "cursor": cursor})

    def comment_replies(self, item_id: str, comment_id: str, count: int = 20, cursor: int = 0) -> Dict[str, Any]:
        return self.request("POST", "/api/comment/replies", {"item_id": item_id, "comment_id": comment_id, "count": count, "cursor": cursor})

    def user_detail(self, unique_id: str) -> Dict[str, Any]:
        return self.request("POST", "/api/user/detail", {"unique_id": unique_id})

    def user_posts(self, unique_id: str, count: int = 16, cursor: str = "0") -> Dict[str, Any]:
        return self.request("POST", "/api/user/posts", {"unique_id": unique_id, "count": count, "cursor": cursor})

    def user_reposts(self, unique_id: str, count: int = 16, cursor: str = "0") -> Dict[str, Any]:
        return self.request("POST", "/api/user/reposts", {"unique_id": unique_id, "count": count, "cursor": cursor})

    def user_favorites(self, unique_id: str, count: int = 16, cursor: str = "0") -> Dict[str, Any]:
        return self.request("POST", "/api/user/favorites", {"unique_id": unique_id, "count": count, "cursor": cursor})

    def user_story(self, unique_id: str, count: int = 10, cursor: str = "0") -> Dict[str, Any]:
        return self.request("POST", "/api/user/story", {"unique_id": unique_id, "count": count, "cursor": cursor})

    def user_playlists(self, unique_id: str, count: int = 20, cursor: str = "0") -> Dict[str, Any]:
        return self.request("POST", "/api/user/playlists", {"unique_id": unique_id, "count": count, "cursor": cursor})

    def playlist_posts(self, mix_id: str, count: int = 20, cursor: str = "0") -> Dict[str, Any]:
        return self.request("POST", "/api/playlist/posts", {"mix_id": mix_id, "count": count, "cursor": cursor})

    def music_detail(self, music_id_or_url: str, region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/music/detail", {"music_id": music_id_or_url, "region": region})

    def music_posts(self, music_id_or_url: str, count: int = 20, cursor: str = "0", region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/music/posts", {"music_id": music_id_or_url, "count": count, "cursor": cursor, "region": region})

    def hashtag_detail(self, hashtag: str, region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/hashtag/detail", {"hashtag": hashtag, "region": region})

    def hashtag_posts(self, hashtag: str, count: int = 20, cursor: str = "0", region: str = "ID") -> Dict[str, Any]:
        return self.request("POST", "/api/hashtag/posts", {"hashtag": hashtag, "count": count, "cursor": cursor, "region": region})
