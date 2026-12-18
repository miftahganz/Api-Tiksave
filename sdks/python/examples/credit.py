"""Credit API key (ts_live_...), the primary mode.

All 38 endpoints, 1 credit per successful request. Create a key and
top up credit at https://tiksave.web.id/akun
Run: TIKSAVE_API_KEY=ts_live_... python examples/credit.py
"""

import os

from tiksave import TikSaveClient, TikSaveError

client = TikSaveClient(api_key=os.environ["TIKSAVE_API_KEY"])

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

    # Premium endpoints are included on the credit path.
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

    # Audio and photo ZIP come back as bytes; the key rides in a header.
    mp3 = client.download_audio("https://vt.tiktok.com/ZSGAgYpyv/")
    with open("audio.mp3", "wb") as f:
        f.write(mp3)
    print("wrote audio.mp3", len(mp3), "bytes")
except TikSaveError as err:
    print(f"HTTP {err.status} ({err.code}): {err}")
    if err.is_invalid_api_key:
        print("Check your key at https://tiksave.web.id/akun")
