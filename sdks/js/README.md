# tiksave-api (JS / TypeScript SDK)

Zero-dependency TypeScript/JavaScript client for [TikSave API](https://api.tiksave.web.id). Works in Node.js 18+, Deno, Bun, browsers, and Cloudflare Workers.

## Install

```bash
# npm
npm install tiksave-api

# JSR
npx jsr add @tiksave/api
```

## Usage

```ts
import { TikSaveClient } from 'tiksave-api';

const client = new TikSaveClient();

const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
const posts = await client.userPosts('mrbeast', { count: 10 });
const search = await client.searchVideo('kucing', { count: 5 });
```

The client registers a device token (`/api/device/register`), starts a session (`/api/auth/handshake`), refreshes expired sessions, and signs every request automatically.
