"""Deprecated: free handshake path, 22 core endpoints, 50/day per IP. It will be retired; migrate to a credit key (ts_live_...): https://tiksave.web.id/akun, see examples/credit.py.

Run: python examples/free.py
"""

from tiksave import TikSaveClient, TikSaveError

client = TikSaveClient()

try:
    search = client.search_video("kucing", count=5)
    print("search code", search["code"])
    if client.last_quota:
        print("free quota left today", client.last_quota.get("remaining"))

    video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
    variants = video["data"].get("qualities", [])
    if variants:
        smallest = min(variants, key=lambda q: q.get("size_bytes") or float("inf"))
        print("smallest variant", smallest.get("label"), smallest.get("size_bytes"))
except TikSaveError as err:
    if err.is_quota_exceeded:
        print(f"Daily quota used up. Retry after {err.retry_after} seconds.")
    else:
        raise
