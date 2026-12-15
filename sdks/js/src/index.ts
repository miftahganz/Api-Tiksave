const EMPTY_BODY_SHA256 =
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855';

export interface TikSaveOptions {
  baseUrl?: string;
  deviceId?: string;
  deviceToken?: string;
  clientId?: string;
  platform?: string;
  fetchImpl?: typeof fetch;
}

export interface ApiResponse<T = any> {
  code: number;
  status: string;
  msg?: string;
  message?: string;
  data?: T;
  error?: string;
}

export interface PageOptions {
  count?: number;
  cursor?: string | number;
  region?: string;
}

interface SessionState {
  sessionToken: string;
  sessionSecret: string;
  expiresAt: number;
}

const AUTH_QUERY_KEYS = new Set([
  'ts',
  'timestamp',
  'sig',
  'signature',
  'nonce',
  'session',
]);

function toHex(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let out = '';
  for (let i = 0; i < bytes.length; i++) {
    out += bytes[i].toString(16).padStart(2, '0');
  }
  return out;
}

async function sha256Hex(text: string): Promise<string> {
  const data = new TextEncoder().encode(text);
  const digest = await globalThis.crypto.subtle.digest('SHA-256', data);
  return toHex(digest);
}

async function hmacSha256Hex(message: string, secret: string): Promise<string> {
  const enc = new TextEncoder();
  const key = await globalThis.crypto.subtle.importKey(
    'raw',
    enc.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  );
  const sig = await globalThis.crypto.subtle.sign('HMAC', key, enc.encode(message));
  return toHex(sig);
}

function buildCanonicalQuery(params: Record<string, string | number | boolean | undefined>): string {
  const pairs: [string, string][] = [];
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || AUTH_QUERY_KEYS.has(k)) continue;
    pairs.push([k, String(v)]);
  }
  pairs.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0));
  return pairs
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
    .join('&');
}

export class TikSaveError extends Error {
  status: number;
  code?: string;
  retryAfter?: number;
  body?: any;

  constructor(message: string, status: number, body?: any, retryAfter?: number) {
    super(message);
    this.name = 'TikSaveError';
    this.status = status;
    this.code = body?.error;
    this.retryAfter = retryAfter ?? body?.retry_after;
    this.body = body;
  }
}

export class TikSaveClient {
  readonly baseUrl: string;
  private deviceId: string;
  private deviceToken: string;
  private clientId: string;
  private platform: string;
  private fetchFn: typeof fetch;
  private session: SessionState | null = null;
  private initPromise: Promise<SessionState> | null = null;

  constructor(options: TikSaveOptions = {}) {
    this.baseUrl = (options.baseUrl ?? 'https://api.tiksave.web.id').replace(/\/+$/, '');
    this.deviceId = options.deviceId ?? '';
    this.deviceToken = options.deviceToken ?? '';
    this.clientId = options.clientId ?? 'tiksave_js';
    this.platform = options.platform ?? 'js';
    this.fetchFn = options.fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  private async ensureSession(): Promise<SessionState> {
    if (this.session && Date.now() < this.session.expiresAt - 60_000) {
      return this.session;
    }
    if (this.initPromise) return this.initPromise;

    this.initPromise = (async () => {
      try {
        if (!this.deviceToken) {
          const regRes = await this.fetchFn(`${this.baseUrl}/api/device/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              device_id: this.deviceId || undefined,
              client_id: this.clientId,
              platform: this.platform,
            }),
          });
          if (regRes.ok) {
            const regJson: any = await regRes.json();
            if (regJson?.data?.device_token) {
              this.deviceId = regJson.data.device_id;
              this.deviceToken = regJson.data.device_token;
            }
          }
        }

        const hsRes = await this.fetchFn(`${this.baseUrl}/api/auth/handshake`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            device_id: this.deviceId || undefined,
            device_token: this.deviceToken || undefined,
            client_id: this.clientId,
          }),
        });
        const hsJson: any = await hsRes.json();
        if (!hsRes.ok || !hsJson?.data?.session_token) {
          throw new TikSaveError(
            hsJson?.message || 'Handshake failed',
            hsRes.status,
            hsJson
          );
        }
        this.session = {
          sessionToken: hsJson.data.session_token,
          sessionSecret: hsJson.data.session_secret,
          expiresAt: Number(hsJson.data.expires_at),
        };
        return this.session;
      } finally {
        this.initPromise = null;
      }
    })();

    return this.initPromise;
  }

  async request<T = any>(
    method: 'GET' | 'POST',
    path: string,
    body?: Record<string, any>,
    query: Record<string, string | number | boolean | undefined> = {}
  ): Promise<ApiResponse<T>> {
    const sess = await this.ensureSession();
    const ts = String(Date.now());
    const nonce = globalThis.crypto.randomUUID();
    const rawBody = method === 'POST' && body ? JSON.stringify(body) : '';
    const bodyHash = rawBody ? await sha256Hex(rawBody) : EMPTY_BODY_SHA256;
    const canonicalQuery = buildCanonicalQuery(query);
    const canonical = `${method}\n${path}\n${canonicalQuery}\n${bodyHash}\n${ts}\n${nonce}`;
    const sig = await hmacSha256Hex(canonical, sess.sessionSecret);

    const qs = canonicalQuery ? `?${canonicalQuery}` : '';
    const res = await this.fetchFn(`${this.baseUrl}${path}${qs}`, {
      method,
      headers: {
        ...(rawBody ? { 'Content-Type': 'application/json' } : {}),
        'x-tiksave-timestamp': ts,
        'x-tiksave-nonce': nonce,
        'x-tiksave-session': sess.sessionToken,
        'x-tiksave-signature': sig,
      },
      ...(rawBody ? { body: rawBody } : {}),
    });

    const data: any = await res.json().catch(() => null);
    if (!res.ok) {
      if (res.status === 401 && data?.error === 'SESSION_EXPIRED_OR_INVALID') {
        this.session = null;
      }
      const retryAfter = Number(res.headers.get('retry-after') || 0) || undefined;
      throw new TikSaveError(
        data?.message || `Request failed with HTTP ${res.status}`,
        res.status,
        data,
        retryAfter
      );
    }
    return data as ApiResponse<T>;
  }

  async signedUrl(
    path: string,
    query: Record<string, string | number | boolean | undefined>
  ): Promise<string> {
    const sess = await this.ensureSession();
    const ts = String(Date.now());
    const nonce = globalThis.crypto.randomUUID();
    const canonicalQuery = buildCanonicalQuery(query);
    const canonical = `GET\n${path}\n${canonicalQuery}\n${EMPTY_BODY_SHA256}\n${ts}\n${nonce}`;
    const sig = await hmacSha256Hex(canonical, sess.sessionSecret);
    const authParams = new URLSearchParams({
      ts,
      nonce,
      session: sess.sessionToken,
      sig,
    });
    const prefix = canonicalQuery ? `${canonicalQuery}&` : '';
    return `${this.baseUrl}${path}?${prefix}${authParams.toString()}`;
  }

  async health(): Promise<any> {
    const res = await this.fetchFn(`${this.baseUrl}/api/health`);
    return res.json();
  }

  download(urlOrId: string) {
    return this.request('POST', '/api/download', { url: urlOrId });
  }

  downloadAudioUrl(urlOrId: string) {
    return this.signedUrl('/api/download/audio', { url: urlOrId });
  }

  downloadPhotosUrl(itemIdOrUrl: string, includeAudio = false) {
    return this.signedUrl('/api/download/photos', {
      item_id: itemIdOrUrl,
      include_audio: includeAudio,
    });
  }

  searchVideo(keyword: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/search/video', { keyword, ...opts });
  }

  searchPhoto(keyword: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/search/photo', { keyword, ...opts });
  }

  searchGeneral(keyword: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/search/general', { keyword, ...opts });
  }

  searchUser(keyword: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/search/user', { keyword, ...opts });
  }

  searchSuggest(keyword: string) {
    return this.request('POST', '/api/search/suggest', { keyword });
  }

  explore(opts: { count?: number; category?: string; region?: string } = {}) {
    return this.request('POST', '/api/explore', opts);
  }

  recommend(opts: PageOptions = {}) {
    return this.request('POST', '/api/recommend', opts);
  }

  related(itemId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/related', { item_id: itemId, ...opts });
  }

  comments(urlOrId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/comments', { url: urlOrId, ...opts });
  }

  commentReplies(itemId: string, commentId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/comment/replies', {
      item_id: itemId,
      comment_id: commentId,
      ...opts,
    });
  }

  userDetail(uniqueId: string) {
    return this.request('POST', '/api/user/detail', { unique_id: uniqueId });
  }

  userPosts(uniqueId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/user/posts', { unique_id: uniqueId, ...opts });
  }

  userReposts(uniqueId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/user/reposts', { unique_id: uniqueId, ...opts });
  }

  userFavorites(uniqueId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/user/favorites', { unique_id: uniqueId, ...opts });
  }

  userStory(uniqueId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/user/story', { unique_id: uniqueId, ...opts });
  }

  userPlaylists(uniqueId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/user/playlists', { unique_id: uniqueId, ...opts });
  }

  playlistPosts(mixId: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/playlist/posts', { mix_id: mixId, ...opts });
  }

  musicDetail(musicIdOrUrl: string, region = 'ID') {
    return this.request('POST', '/api/music/detail', { music_id: musicIdOrUrl, region });
  }

  musicPosts(musicIdOrUrl: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/music/posts', { music_id: musicIdOrUrl, ...opts });
  }

  hashtagDetail(hashtag: string, region = 'ID') {
    return this.request('POST', '/api/hashtag/detail', { hashtag, region });
  }

  hashtagPosts(hashtag: string, opts: PageOptions = {}) {
    return this.request('POST', '/api/hashtag/posts', { hashtag, ...opts });
  }
}

export default TikSaveClient;
