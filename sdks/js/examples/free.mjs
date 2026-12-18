// Deprecated: free handshake path, 22 core endpoints, 50 requests per
// day per IP. It will be retired. Migrate to a credit API key
// (ts_live_...): https://tiksave.web.id/akun, see examples/credit.mjs.
// Run: node examples/free.mjs
import { TikSaveClient, TikSaveError } from 'tiksave-api';

const client = new TikSaveClient();

try {
  const search = await client.searchVideo('kucing', { count: 5 });
  console.log('search code', search.code);
  console.log('free quota left today', client.lastQuota?.remaining);

  const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
  const smallest = [...(video.data?.qualities ?? [])].sort(
    (a, b) => (a.size_bytes ?? Infinity) - (b.size_bytes ?? Infinity)
  )[0];
  console.log('smallest variant', smallest?.label, smallest?.size_bytes);
} catch (err) {
  if (err instanceof TikSaveError && err.isQuotaExceeded) {
    console.error(`Daily quota used up. Retry after ${err.retryAfter} seconds.`);
  } else {
    throw err;
  }
}
