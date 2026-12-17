const EMPTY_BODY_SHA256 =
  'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855';

export const VERSION = '0.1.3';
export const FREE_BASE_URL = 'https://api.tiksave.web.id';
export const MARKETPLACE_BASE_URL =
  'https://prod.api.market/api/v1/mxltic/tiktok-data-api';
export const MARKETPLACE_URL = 'https://api.market/store/mxltic/tiktok-data-api';

/** Endpoints that need an API.market key. The free handshake path returns 403 PREMIUM_ENDPOINT for these. */
export const PREMIUM_ENDPOINTS = [
  '/api/live/search',
  '/api/live/detail',
  '/api/live/check-alive',
  '/api/live/feed',
  '/api/live/ranklist',
  '/api/live/gifts',
  '/api/drama/categories',
  '/api/drama/list',
  '/api/drama/detail',
  '/api/drama/episodes',
  '/api/drama/recommendations',
  '/api/video/transcript',
  '/api/analytics/creator',
  '/api/user/followers',
  '/api/user/following',
  '/api/user/suggested',
] as const;

export interface TikSaveOptions {
  /**
   * API.market key. When set, requests go to the marketplace gateway with
   * the x-api-market-key header and all 38 endpoints are available.
   * When omitted, the free handshake path is used: 22 core endpoints,
   * 50 requests per day per IP.
   */
  apiKey?: string;
  baseUrl?: string;
  deviceId?: string;
  deviceToken?: string;
  clientId?: string;
  platform?: string;
  fetchImpl?: typeof fetch;
}

export interface QuotaInfo {
  limit?: number;
  remaining?: number;
  /** Unix seconds when the daily window resets. */
  reset?: number;
  heavyLimit?: number;
  heavyRemaining?: number;
  heavyReset?: number;
  demoLimit?: number;
  demoRemaining?: number;
  demoReset?: number;
}

export interface ApiResponse<T = any> {
  code: number;
  status: string;
  msg?: string;
  message?: string;
  data?: T;
  error?: string;
  error_code?: string;
  /** Daily free-path quota from response headers, when the gateway sent them. */
  quota?: QuotaInfo;
  [key: string]: any;
}

export interface PageOptions {
  count?: number;
  cursor?: string | number;
  region?: string;
}

export interface UserOptions extends PageOptions {
  secUid?: string;
}

export interface DownloadOptions {
  fresh?: boolean;
}

export interface TranscriptOptions {
  language?: string;
  format?: 'json' | 'srt' | 'vtt';
  fresh?: boolean;
}

export interface AnalyticsOptions {
  sampleSize?: number;
  fresh?: boolean;
}

export interface FollowListOptions {
  count?: number;
  minCursor?: string;
  secUid?: string;
}

export interface DramaOptions {
  language?: string;
  storeRegion?: string;
  count?: number;
  cursor?: string;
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

function cleanBody(body: Record<string, any>): Record<string, any> {
  const out: Record<string, any> = {};
  for (const [k, v] of Object.entries(body)) {
    if (v !== undefined) out[k] = v;
  }
  return out;
}

function parseQuota(headers: Headers): QuotaInfo | undefined {
  const num = (name: string) => {
    const raw = headers.get(name);
    if (raw === null) return undefined;
    const value = Number(raw);
    return Number.isFinite(value) ? value : undefined;
  };
  const quota: QuotaInfo = {
    limit: num('x-free-quota-limit'),
    remaining: num('x-free-quota-remaining'),
    reset: num('x-free-quota-reset'),
    heavyLimit: num('x-free-heavy-quota-limit'),
    heavyRemaining: num('x-free-heavy-quota-remaining'),
    heavyReset: num('x-free-heavy-quota-reset'),
    demoLimit: num('x-demo-quota-limit'),
    demoRemaining: num('x-demo-quota-remaining'),
    demoReset: num('x-demo-quota-reset'),
  };
  return Object.values(quota).some((v) => v !== undefined) ? quota : undefined;
}

export class TikSaveError extends Error {
  status: number;
  /** Stable machine-readable code, for example PREMIUM_ENDPOINT or FREE_QUOTA_EXCEEDED. */
  code?: string;
  errorCode?: string;
  /** Seconds to wait before retrying, on 429 responses. */
  retryAfter?: number;
  /** Unix seconds when the daily free quota resets, on quota errors. */
  quotaResetAt?: number;
  quotaLimit?: number;
  marketplaceUrl?: string;
  body?: any;

  constructor(message: string, status: number, body?: any, retryAfter?: number) {
    super(message);
    this.name = 'TikSaveError';
    this.status = status;
    this.code = body?.error_code ?? body?.error;
    this.errorCode = this.code;
    this.retryAfter = retryAfter ?? body?.retry_after;
    this.quotaResetAt = body?.quota_reset_at;
    this.quotaLimit = body?.quota_limit;
    this.marketplaceUrl = body?.marketplace_url;
    this.body = body;
  }

  get isPremiumEndpoint(): boolean {
    return this.code === 'PREMIUM_ENDPOINT';
  }

  get isQuotaExceeded(): boolean {
    return (
      this.code === 'FREE_QUOTA_EXCEEDED' ||
      this.code === 'FREE_HEAVY_QUOTA_EXCEEDED' ||
      this.code === 'DEMO_QUOTA_EXCEEDED'
    );
  }
}

export class TikSaveClient {
  readonly baseUrl: string;
  readonly marketplace: boolean;
  /** Quota headers from the most recent free-path response. */
  lastQuota?: QuotaInfo;
  private apiKey: string;
  private deviceId: string;
  private deviceToken: string;
  private clientId: string;
  private platform: string;
  private fetchFn: typeof fetch;
  private session: SessionState | null = null;
  private initPromise: Promise<SessionState> | null = null;

  constructor(options: TikSaveOptions = {}) {
    this.apiKey = options.apiKey ?? '';
    this.marketplace = this.apiKey !== '';
    const fallback = this.marketplace ? MARKETPLACE_BASE_URL : FREE_BASE_URL;
    this.baseUrl = (options.baseUrl ?? fallback).replace(/\/+$/, '');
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
    const rawBody = method === 'POST' && body ? JSON.stringify(cleanBody(body)) : '';
    const canonicalQuery = buildCanonicalQuery(query);
    const qs = canonicalQuery ? `?${canonicalQuery}` : '';

    const headers: Record<string, string> = {};
    if (rawBody) headers['Content-Type'] = 'application/json';

    if (this.marketplace) {
      headers['x-api-market-key'] = this.apiKey;
    } else {
      const sess = await this.ensureSession();
      const ts = String(Date.now());
      const nonce = globalThis.crypto.randomUUID();
      const bodyHash = rawBody ? await sha256Hex(rawBody) : EMPTY_BODY_SHA256;
      const canonical = `${method}\n${path}\n${canonicalQuery}\n${bodyHash}\n${ts}\n${nonce}`;
      headers['x-tiksave-timestamp'] = ts;
      headers['x-tiksave-nonce'] = nonce;
      headers['x-tiksave-session'] = sess.sessionToken;
      headers['x-tiksave-signature'] = await hmacSha256Hex(canonical, sess.sessionSecret);
    }

    const res = await this.fetchFn(`${this.baseUrl}${path}${qs}`, {
      method,
      headers,
      ...(rawBody ? { body: rawBody } : {}),
    });

    const data: any = await res.json().catch(() => null);
    const quota = parseQuota(res.headers);
    if (quota) this.lastQuota = quota;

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
    if (data && typeof data === 'object' && quota) data.quota = quota;
    return data as ApiResponse<T>;
  }

  /** Signed download URL. Free handshake path only; the marketplace plan does not include audio or photo ZIP routes. */
  async signedUrl(
    path: string,
    query: Record<string, string | number | boolean | undefined>
  ): Promise<string> {
    if (this.marketplace) {
      throw new TikSaveError(
        'Signed URLs need the free handshake path. Create a client without apiKey for audio and photo ZIP downloads.',
        400,
        { error_code: 'FREE_PATH_ONLY' }
      );
    }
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
    const base = this.marketplace ? FREE_BASE_URL : this.baseUrl;
    const res = await this.fetchFn(`${base}/api/health`);
    return res.json();
  }

  private post(path: string, body: Record<string, any> = {}) {
    return this.request('POST', path, body);
  }

  private userBody(username: string, opts: UserOptions = {}): Record<string, any> {
    const { secUid, ...page } = opts;
    const body: Record<string, any> = { ...page };
    if (secUid) body.sec_uid = secUid;
    else if (username.startsWith('MS4w')) body.sec_uid = username;
    else body.username = username;
    return body;
  }

  // Media and comments

  /** Video, photo, and music metadata. data.qualities lists variants with size_bytes; media links expire after two hours, call again with the item ID for a fresh link. */
  download(urlOrId: string, opts: DownloadOptions = {}) {
    const body: Record<string, any> = /^\d+$/.test(urlOrId)
      ? { item_id: urlOrId }
      : { url: urlOrId };
    return this.post('/api/download', { ...body, fresh: opts.fresh });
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

  comments(awemeIdOrUrl: string, opts: PageOptions = {}) {
    const body: Record<string, any> = /^\d+$/.test(awemeIdOrUrl)
      ? { aweme_id: awemeIdOrUrl }
      : { url: awemeIdOrUrl };
    return this.post('/api/comments', { ...body, ...opts });
  }

  commentReplies(itemId: string, commentId: string, opts: PageOptions = {}) {
    return this.post('/api/comment/replies', {
      item_id: itemId,
      comment_id: commentId,
      ...opts,
    });
  }

  related(itemId: string, opts: PageOptions = {}) {
    return this.post('/api/related', { item_id: itemId, ...opts });
  }

  // Search and discovery

  searchVideo(keyword: string, opts: PageOptions = {}) {
    return this.post('/api/search/video', { keyword, ...opts });
  }

  searchPhoto(keyword: string, opts: PageOptions = {}) {
    return this.post('/api/search/photo', { keyword, ...opts });
  }

  searchGeneral(keyword: string, opts: PageOptions = {}) {
    return this.post('/api/search/general', { keyword, ...opts });
  }

  searchUser(keyword: string, opts: PageOptions = {}) {
    return this.post('/api/search/user', { keyword, ...opts });
  }

  searchSuggest(keyword: string, region?: string) {
    return this.post('/api/search/suggest', { keyword, region });
  }

  explore(opts: { count?: number; cursor?: number; category?: string; region?: string } = {}) {
    return this.post('/api/explore', opts);
  }

  recommend(opts: { count?: number; region?: string } = {}) {
    return this.post('/api/recommend', opts);
  }

  // Creators and playlists

  userDetail(username: string, opts: { secUid?: string } = {}) {
    return this.post('/api/user/detail', this.userBody(username, opts));
  }

  userPosts(username: string, opts: UserOptions = {}) {
    return this.post('/api/user/posts', this.userBody(username, opts));
  }

  userReposts(username: string, opts: UserOptions = {}) {
    return this.post('/api/user/reposts', this.userBody(username, opts));
  }

  userFavorites(username: string, opts: UserOptions = {}) {
    return this.post('/api/user/favorites', this.userBody(username, opts));
  }

  userStory(username: string, opts: UserOptions = {}) {
    return this.post('/api/user/story', this.userBody(username, opts));
  }

  userPlaylists(username: string, opts: UserOptions = {}) {
    return this.post('/api/user/playlists', this.userBody(username, opts));
  }

  playlistPosts(mixId: string, opts: PageOptions = {}) {
    return this.post('/api/playlist/posts', { mix_id: mixId, ...opts });
  }

  // Music and hashtags

  musicDetail(musicId: string, region = 'ID') {
    return this.post('/api/music/detail', { music_id: musicId, region });
  }

  musicPosts(musicId: string, opts: PageOptions = {}) {
    return this.post('/api/music/posts', { music_id: musicId, ...opts });
  }

  hashtagDetail(hashtag: string, region = 'ID') {
    return this.post('/api/hashtag/detail', { hashtag, region });
  }

  hashtagPosts(hashtag: string, opts: PageOptions & { challengeId?: string } = {}) {
    const { challengeId, ...page } = opts;
    return this.post('/api/hashtag/posts', {
      hashtag: hashtag || undefined,
      challenge_id: challengeId,
      ...page,
    });
  }

  // Premium: API.market key required

  /** Premium. Transcript segments, or SRT/VTT text with format. Automatic captions can be inaccurate. */
  videoTranscript(itemIdOrUrl: string, opts: TranscriptOptions = {}) {
    const body: Record<string, any> = /^\d+$/.test(itemIdOrUrl)
      ? { item_id: itemIdOrUrl }
      : { url: itemIdOrUrl };
    return this.post('/api/video/transcript', { ...body, ...opts });
  }

  /** Premium. Engagement, consistency, and trend computed from recent posts. Not official TikTok analytics. */
  creatorAnalytics(username: string, opts: AnalyticsOptions = {}) {
    return this.post('/api/analytics/creator', {
      username,
      sample_size: opts.sampleSize,
      fresh: opts.fresh,
    });
  }

  /** Premium. One page of 30 followers per request; page with minCursor. */
  userFollowers(username: string, opts: FollowListOptions = {}) {
    return this.post('/api/user/followers', {
      username: opts.secUid ? undefined : username,
      secUid: opts.secUid,
      count: opts.count,
      min_cursor: opts.minCursor,
    });
  }

  /** Premium. Private following lists return 403 FOLLOWING_PRIVATE. */
  userFollowing(username: string, opts: FollowListOptions = {}) {
    return this.post('/api/user/following', {
      username: opts.secUid ? undefined : username,
      secUid: opts.secUid,
      count: opts.count,
      min_cursor: opts.minCursor,
    });
  }

  /** Premium. */
  userSuggested(username: string, opts: { count?: number; userId?: string } = {}) {
    return this.post('/api/user/suggested', {
      username: opts.userId ? undefined : username,
      user_id: opts.userId,
      count: opts.count,
    });
  }

  /** Premium. Live rooms can end at any time. */
  liveSearch(keyword: string, opts: { count?: number; cursor?: number } = {}) {
    return this.post('/api/live/search', { keyword, ...opts });
  }

  /** Premium. */
  liveFeed() {
    return this.post('/api/live/feed', {});
  }

  /** Premium. */
  liveDetail(roomId: string) {
    return this.post('/api/live/detail', { room_id: roomId });
  }

  /** Premium. */
  liveCheckAlive(roomId: string) {
    return this.post('/api/live/check-alive', { room_id: roomId });
  }

  /** Premium. Top viewers; anchorId is derived from the room when omitted. */
  liveRanklist(roomId: string, anchorId?: string) {
    return this.post('/api/live/ranklist', { room_id: roomId, anchor_id: anchorId });
  }

  /** Premium. */
  liveGifts() {
    return this.post('/api/live/gifts', {});
  }

  /** Premium. Indonesia-region short drama catalog, metadata in Indonesian or English. */
  dramaCategories(language = 'id') {
    return this.post('/api/drama/categories', { language });
  }

  /** Premium. */
  dramaList(opts: DramaOptions & { themeType?: string } = {}) {
    return this.post('/api/drama/list', {
      language: opts.language,
      store_region: opts.storeRegion,
      theme_type: opts.themeType,
      count: opts.count,
      cursor: opts.cursor,
    });
  }

  /** Premium. */
  dramaDetail(dramaId: string, language = 'id') {
    return this.post('/api/drama/detail', { drama_id: dramaId, language });
  }

  /** Premium. Episode list only; use download with an episode item ID for media. */
  dramaEpisodes(dramaId: string, opts: DramaOptions = {}) {
    return this.post('/api/drama/episodes', {
      drama_id: dramaId,
      language: opts.language,
      store_region: opts.storeRegion,
      count: opts.count,
      cursor: opts.cursor,
    });
  }

  /** Premium. */
  dramaRecommendations(dramaId: string, opts: DramaOptions & { authorUid?: string } = {}) {
    return this.post('/api/drama/recommendations', {
      drama_id: dramaId,
      author_uid: opts.authorUid,
      language: opts.language,
      store_region: opts.storeRegion,
      count: opts.count,
      cursor: opts.cursor,
    });
  }
}

export default TikSaveClient;
