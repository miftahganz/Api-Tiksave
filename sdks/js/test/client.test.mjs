import assert from 'node:assert/strict';
import test from 'node:test';

import { PREMIUM_ENDPOINTS, TikSaveClient, TikSaveError } from '../dist/index.js';

function jsonResponse(body, init = {}) {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: { 'Content-Type': 'application/json', ...(init.headers ?? {}) },
  });
}

test('marketplace client sends the API key and skips the handshake', async () => {
  const calls = [];
  const client = new TikSaveClient({
    apiKey: 'test-key',
    fetchImpl: async (url, init) => {
      calls.push({ url, init });
      return jsonResponse({ code: 0, status: 'success', data: { ok: true } });
    },
  });

  const res = await client.creatorAnalytics('mrbeast', { sampleSize: 30 });

  assert.equal(res.code, 0);
  assert.equal(calls.length, 1);
  assert.match(calls[0].url, /prod\.api\.market\/api\/v1\/mxltic\/tiktok-data-api\/api\/analytics\/creator$/);
  assert.equal(calls[0].init.headers['x-api-market-key'], 'test-key');
  assert.deepEqual(JSON.parse(calls[0].init.body), {
    username: 'mrbeast',
    sample_size: 30,
  });
});

test('premium error exposes code and marketplace URL', async () => {
  const client = new TikSaveClient({
    apiKey: 'test-key',
    fetchImpl: async () =>
      jsonResponse(
        {
          code: -1,
          status: 'error',
          error_code: 'PREMIUM_ENDPOINT',
          message: 'Premium endpoint.',
          marketplace_url: 'https://api.market/store/mxltic/tiktok-data-api',
        },
        { status: 403 }
      ),
  });

  await assert.rejects(client.liveFeed(), (err) => {
    assert.ok(err instanceof TikSaveError);
    assert.equal(err.status, 403);
    assert.equal(err.code, 'PREMIUM_ENDPOINT');
    assert.equal(err.isPremiumEndpoint, true);
    assert.match(err.marketplaceUrl, /api\.market/);
    return true;
  });
});

test('quota headers and quota error fields are readable', async () => {
  const client = new TikSaveClient({
    apiKey: 'test-key',
    fetchImpl: async () =>
      jsonResponse(
        {
          code: -1,
          status: 'error',
          error_code: 'FREE_QUOTA_EXCEEDED',
          message: 'Daily quota exceeded.',
          retry_after: 3600,
          quota_limit: 50,
          quota_reset_at: 1797600000,
        },
        {
          status: 429,
          headers: {
            'retry-after': '3600',
            'x-free-quota-limit': '50',
            'x-free-quota-remaining': '0',
            'x-free-quota-reset': '1797600000',
          },
        }
      ),
  });

  await assert.rejects(client.searchVideo('kucing', { count: 5 }), (err) => {
    assert.equal(err.isQuotaExceeded, true);
    assert.equal(err.retryAfter, 3600);
    assert.equal(err.quotaLimit, 50);
    assert.equal(err.quotaResetAt, 1797600000);
    return true;
  });
  assert.equal(client.lastQuota.limit, 50);
  assert.equal(client.lastQuota.remaining, 0);
});

test('premium endpoint list has 16 entries', () => {
  assert.equal(PREMIUM_ENDPOINTS.length, 16);
});

test('credit client sends x-api-key to the direct gateway and skips the handshake', async () => {
  const calls = [];
  const client = new TikSaveClient({
    apiKey: 'ts_live_testkey',
    fetchImpl: async (url, init) => {
      calls.push({ url, init });
      return jsonResponse({ code: 0, status: 'success', data: { ok: true } });
    },
  });

  assert.equal(client.mode, 'credit');
  assert.equal(client.credit, true);
  assert.equal(client.marketplace, false);

  const res = await client.creatorAnalytics('mrbeast', { sampleSize: 30 });
  assert.equal(res.code, 0);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'https://api.tiksave.web.id/api/analytics/creator');
  assert.equal(calls[0].init.headers['x-api-key'], 'ts_live_testkey');
  assert.equal(calls[0].init.headers['x-api-market-key'], undefined);
  assert.equal(calls[0].init.headers['x-tiksave-session'], undefined);
});

test('legacy bare apiKey stays marketplace, marketplaceKey is explicit', () => {
  const legacy = new TikSaveClient({ apiKey: 'market-key', fetchImpl: async () => jsonResponse({}) });
  assert.equal(legacy.mode, 'marketplace');
  const explicit = new TikSaveClient({ marketplaceKey: 'market-key', fetchImpl: async () => jsonResponse({}) });
  assert.equal(explicit.mode, 'marketplace');
  assert.throws(
    () => new TikSaveClient({ apiKey: 'ts_live_x', marketplaceKey: 'y' }),
    (err) => err instanceof TikSaveError && err.code === 'AMBIGUOUS_API_KEY'
  );
});

test('handshake mode warns once with the migration message', () => {
  const warnings = [];
  const original = console.warn;
  console.warn = (msg) => warnings.push(msg);
  try {
    const client = new TikSaveClient({ fetchImpl: async () => jsonResponse({}) });
    assert.equal(client.mode, 'handshake');
    new TikSaveClient({ fetchImpl: async () => jsonResponse({}) });
  } finally {
    console.warn = original;
  }
  assert.equal(warnings.length, 1);
  assert.match(warnings[0], /deprecated and will be retired/);
  assert.match(warnings[0], /tiksave\.web\.id\/akun/);
});

test('credit downloadAudio returns bytes with the key in the header', async () => {
  const calls = [];
  const client = new TikSaveClient({
    apiKey: 'ts_live_testkey',
    fetchImpl: async (url, init) => {
      calls.push({ url, init });
      return new Response(new Uint8Array([0x49, 0x44, 0x33]), { status: 200 });
    },
  });
  const bytes = await client.downloadAudio('https://vt.tiktok.com/ZSGAgYpyv/');
  assert.deepEqual([...bytes], [0x49, 0x44, 0x33]);
  assert.match(calls[0].url, /api\.tiksave\.web\.id\/api\/download\/audio\?url=/);
  assert.equal(calls[0].init.headers['x-api-key'], 'ts_live_testkey');
});

test('signedUrl refuses credit mode and points at the byte helpers', async () => {
  const client = new TikSaveClient({
    apiKey: 'ts_live_testkey',
    fetchImpl: async () => jsonResponse({}),
  });
  await assert.rejects(client.downloadAudioUrl('x'), (err) => {
    assert.equal(err.code, 'SIGNED_URL_HANDSHAKE_ONLY');
    assert.match(err.message, /downloadAudio/);
    return true;
  });
});

test('invalid credit key error is branchable', async () => {
  const client = new TikSaveClient({
    apiKey: 'ts_live_bad',
    fetchImpl: async () =>
      jsonResponse(
        {
          code: -1,
          status: 'error',
          error_code: 'INVALID_API_KEY',
          message: 'Invalid, disabled, or expired API key. Create one at https://tiksave.web.id/akun',
        },
        { status: 401 }
      ),
  });
  await assert.rejects(client.userDetail('mrbeast'), (err) => {
    assert.equal(err.status, 401);
    assert.equal(err.isInvalidApiKey, true);
    return true;
  });
});
