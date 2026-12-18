"""API.market key mode. All 38 endpoints under plan quotas.

https://api.market/store/mxltic/tiktok-data-api
Run: TIKSAVE_MARKETPLACE_KEY=<key> python examples/marketplace.py
"""

import os

from tiksave import TikSaveClient, TikSaveError

client = TikSaveClient(marketplace_key=os.environ["TIKSAVE_MARKETPLACE_KEY"])

try:
    search = client.search_video("kucing", count=5)
    print("search code", search["code"])

    video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
    for variant in video["data"].get("qualities", []):
        print(
            variant.get("label"),
            variant.get("width"),
            variant.get("height"),
            variant.get("codec"),
            variant.get("size_bytes"),
        )
    print("media links expire at", video["data"].get("media_expires_at"))

    transcript = client.video_transcript(
        "7706755650570751262", language="en", format="srt"
    )
    print((transcript["data"].get("content") or "")[:200])

    analytics = client.creator_analytics("mrbeast", sample_size=30)
    print(
        "engagement rate",
        analytics["data"]["engagement"]["engagement_rate_percent"],
    )

    followers = client.user_followers("mrbeast", count=30)
    print("followers page", len(followers["data"].get("users", [])))
except TikSaveError as err:
    print(f"HTTP {err.status} ({err.code}): {err}")
    if err.is_premium_endpoint:
        print("Get a key:", err.marketplace_url)
    if err.is_quota_exceeded:
        print("Retry after seconds:", err.retry_after)
