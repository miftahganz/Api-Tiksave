// Credit API key (ts_live_...), the primary mode. All 38 endpoints,
// 1 credit per successful request. Create a key and top up credit at
// https://tiksave.web.id/akun
// Run: TIKSAVE_API_KEY=ts_live_... node examples/credit.mjs
import { writeFile } from 'node:fs/promises';

import { TikSaveClient, TikSaveError } from 'tiksave-api';

const client = new TikSaveClient({ apiKey: process.env.TIKSAVE_API_KEY });

try {
  const search = await client.searchVideo('kucing', { count: 5 });
  console.log('search code', search.code);

  const video = await client.download('https://vt.tiktok.com/ZSGAgYpyv/');
  for (const q of video.data?.qualities ?? []) {
    console.log(q.label, q.width, q.height, q.codec, q.size_bytes);
  }
  console.log('media links expire at', video.data?.media_expires_at);

  // Premium endpoints are included on the credit path.
  const transcript = await client.videoTranscript('7706755650570751262', {
    language: 'en',
    format: 'srt',
  });
  console.log(transcript.data?.content?.slice(0, 200));

  const analytics = await client.creatorAnalytics('mrbeast', { sampleSize: 30 });
  console.log('engagement rate', analytics.data?.engagement?.engagement_rate_percent);

  const followers = await client.userFollowers('mrbeast', { count: 30 });
  console.log('followers page', followers.data?.users?.length);

  // Audio and photo ZIP come back as bytes; the key rides in a header.
  const mp3 = await client.downloadAudio('https://vt.tiktok.com/ZSGAgYpyv/');
  await writeFile('audio.mp3', mp3);
  console.log('wrote audio.mp3', mp3.length, 'bytes');
} catch (err) {
  if (err instanceof TikSaveError) {
    console.error(`HTTP ${err.status} (${err.code}): ${err.message}`);
    if (err.isInvalidApiKey) console.error('Check your key at https://tiksave.web.id/akun');
  } else {
    throw err;
  }
}
