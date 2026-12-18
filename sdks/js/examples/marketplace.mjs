// API.market key mode. All 38 endpoints under plan quotas:
// https://api.market/store/mxltic/tiktok-data-api
// Run: TIKSAVE_MARKETPLACE_KEY=<key> node examples/marketplace.mjs
import { TikSaveClient, TikSaveError } from 'tiksave-api';

const client = new TikSaveClient({ marketplaceKey: process.env.TIKSAVE_MARKETPLACE_KEY });

try {
  const search = await client.searchVideo('kucing', { count: 5 });
  console.log('search code', search.code);

  const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
  const variants = video.data?.qualities ?? [];
  for (const q of variants) {
    console.log(q.label, q.width, q.height, q.codec, q.size_bytes);
  }
  console.log('media links expire at', video.data?.media_expires_at);

  const transcript = await client.videoTranscript('7706755650570751262', {
    language: 'en',
    format: 'srt',
  });
  console.log(transcript.data?.content?.slice(0, 200));

  const analytics = await client.creatorAnalytics('mrbeast', { sampleSize: 30 });
  console.log('engagement rate', analytics.data?.engagement?.engagement_rate_percent);

  const followers = await client.userFollowers('mrbeast', { count: 30 });
  console.log('followers page', followers.data?.users?.length);
} catch (err) {
  if (err instanceof TikSaveError) {
    console.error(`HTTP ${err.status} (${err.code}): ${err.message}`);
    if (err.isPremiumEndpoint) console.error('Get a key:', err.marketplaceUrl);
    if (err.isQuotaExceeded) console.error('Retry after seconds:', err.retryAfter);
  } else {
    throw err;
  }
}
