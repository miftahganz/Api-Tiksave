# tiksave-api (Python SDK)

Zero-dependency Python client for [TikSave API](https://api.tiksave.web.id) (Python 3.9+).

## Install

```bash
pip install tiksave-api
```

## Usage

```python
from tiksave import TikSaveClient

client = TikSaveClient()

video = client.download("https://vt.tiktok.com/ZSGAgYpyv/")
posts = client.user_posts("mrbeast", count=10)
search = client.search_video("kucing", count=5)
```

The client registers a device token (`/api/device/register`), starts a session (`/api/auth/handshake`), refreshes expired sessions, and signs every request automatically.
