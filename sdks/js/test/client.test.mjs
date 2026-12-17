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
