// Independent wake-up for the existing collector. This Worker never calls a tennis provider.
const ORIGIN = 'https://rallybook-sports.pirat038038.workers.dev';
const REPO = 'pirat038038-BOAT/rallybook';
const API = 'https://api.github.com/repos/' + REPO + '/actions/workflows/live-tennis-free.yml';
const STATUS_URL = ORIGIN + '/api/updates/status';
const SIDECAR_PREFIX = 'live-tennis-daily/tennis/';
const MINUTE = 60000;
const STALE = 40 * MINUTE;
const COOLDOWN = 25 * MINUTE;
const MAX_BYTES = 1024 * 1024;
const bangkok = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Bangkok', year: 'numeric', month: '2-digit', day: '2-digit' });
function dayAt(ms) {
  const p = Object.fromEntries(bangkok.formatToParts(new Date(ms)).map(x => [x.type, x.value]));
  return p.year + '-' + p.month + '-' + p.day;
}

function time(v) {
  return typeof v === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(v) ? Date.parse(v) : NaN;
}

async function bounded(stream, cap = MAX_BYTES) {
  if (!stream) throw new Error('no_body');
  const reader = stream.getReader(), chunks = [];
  let total = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > cap) {
        await reader.cancel();
        throw new Error('body_too_large');
      }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  const out = new Uint8Array(total);
  let pos = 0;
  for (const c of chunks) { out.set(c, pos); pos += c.length; }
  return out;
}

function json(bytes) { return JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes)); }

async function releaseStatus(fetcher) {
  let res;
  try {
    res = await fetcher(STATUS_URL, {headers: {Accept: 'application/json'}, redirect: 'error'});
  } catch { throw new Error('site_binding_fetch_failed'); }
  if (res.status !== 200) throw new Error('release_http');
  if (!/^application\/json(?:\s*;|$)/i.test(res.headers.get('content-type') || ''))
    throw new Error('release_content_type');
  const bytes = await bounded(res.body, 128 * 1024);
  let obj;
  try { obj = json(bytes); }
  catch { throw new Error('release_json_invalid'); }
  if (obj?.status !== 'served' || obj.engine !== 'github-actions' ||
      obj.repository !== REPO || obj.branch !== 'main' || obj.site !== ORIGIN ||
      !/^[0-9a-f]{40}$/.test(obj.commit)) throw new Error('release_identity_invalid');
  return obj;
}

function verifiedObservation(row, now) {
  const date = row?.date, stamp = time(row?.checkedAt);
  if (typeof date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
      row.path !== SIDECAR_PREFIX + date + '.json.gz' || row.provider !== 'LiveTennisAPI' ||
      row.scope?.endpoint !== '/fixtures' || !Number.isSafeInteger(row.matches) ||
      row.matches < 1 || row.matches > 400 || !Number.isFinite(stamp) ||
      (dayAt(stamp) !== date && dayAt(stamp + 24 * 60 * MINUTE) !== date))
    throw new Error('release_supplement_invalid');
  if (stamp > now) throw new Error('future_timestamp');
  return [date, stamp];
}

async function freshness(fetcher, now) {
  // The site generates this metadata after validating the exact gzip files
  // staged in the same deployment. Never use the build or request timestamp.
  const release = await releaseStatus(fetcher);
  const today = dayAt(now), yesterday = dayAt(now - 24 * 60 * MINUTE);
  const observations = new Map();
  for (const row of [release.tennisLiveSupplement, release.tennisLiveNextDaySupplement]) {
    if (row === undefined) continue;
    const [date, stamp] = verifiedObservation(row, now);
    if (observations.has(date)) throw new Error('release_supplement_invalid');
    observations.set(date, stamp);
  }
  const obs = observations.get(today);
  if (obs !== undefined) {
    if (dayAt(obs) !== today) return 'bangkok_rollover';
    return now - obs >= STALE ? 'stale' : 'fresh';
  }
  if (observations.has(yesterday)) return 'bangkok_rollover';
  throw new Error('missing_verified_baseline');
}

function shouldWait(body, now) {
  if (!Array.isArray(body?.workflow_runs) || body.workflow_runs.length > 30) throw new Error('runs_schema');
  for (const run of body.workflow_runs) {
    const started = time(run.created_at), finished = time(run.updated_at);
    if (run.head_branch !== 'main' || !Number.isFinite(started) || started > now || typeof run.status !== 'string') {
      throw new Error('run_schema');
    }
    if (run.status !== 'completed') return 'collector_active';
    if (!Number.isFinite(finished) || finished < started || finished > now) throw new Error('run_completion_schema');
    if (['workflow_dispatch','push','schedule'].includes(run.event) && now - finished < COOLDOWN) return 'cooldown';
  }
  // No hidden pagination near the cooldown threshold: last 30 are required to span it.
  if (body.workflow_runs.length === 30 && body.workflow_runs.every(r => now - time(r.created_at) < COOLDOWN)) {
    throw new Error('run_history_window');
  }
  return null;
}

export async function heartbeat(env, {fetcher = fetch, now = Date.now()} = {}) {
  // Same-account workers.dev requests need an explicit routing mode. Use the
  // service binding in production; keep the injectable fetch for local tests.
  const siteFetcher = env.RALLYBOOK_SITE
    ? (url, init) => env.RALLYBOOK_SITE.fetch(new Request(url, init)) : fetcher;
  let state;
  try { state = await freshness(siteFetcher, now); }
  catch (error) {
    const reasons = new Set(['site_binding_fetch_failed','release_http','release_content_type','release_json_invalid',
      'release_identity_invalid','release_supplement_invalid','future_timestamp','missing_verified_baseline','body_too_large','no_body']);
    return 'public_data_unverified:' + (reasons.has(error?.message) ? error.message : 'release_body_read_failed');
  }
  if (state === 'fresh') return state;
  const token = env.GITHUB_TENNIS_ACTIONS_TOKEN;
  if (typeof token !== 'string' || !token.trim()) return 'stale_observe_only';
  const headers = {
    Accept: 'application/vnd.github+json', Authorization: 'Bearer ' + token,
    'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'Rallybook-Tennis-Heartbeat'
  };
  try {
    const runs = await fetcher(API + '/runs?branch=main&per_page=30', {
      headers, redirect: 'error', signal: AbortSignal.timeout(9000)
    });
    if (runs.status !== 200) return 'github_history_unavailable';
    const wait = shouldWait(json(await bounded(runs.body)), now);
    if (wait) return wait;
    // A deployment may have caught up after the first freshness read.
    if (await freshness(siteFetcher, now) === 'fresh') return 'fresh_after_recheck';
    const res = await fetcher(API + '/dispatches', {
      method: 'POST', redirect: 'error', signal: AbortSignal.timeout(9000),
      headers: {...headers, 'Content-Type': 'application/json'},
      body: JSON.stringify({ref: 'main', inputs: {confirm_free_request: true, sample_history: false}})
    });
    if (res.status === 204) return 'dispatch_accepted';
    // A timeout or unexpected response never results in a retry within the same tick.
    return 'github_dispatch_http_' + res.status;
  } catch { return 'github_check_or_dispatch_unverified'; }
}

export default {
  fetch() { return new Response('Not found', {status: 404}); },
  async scheduled(event, env) {
    const now = Date.now();
    if (event.cron !== '*/10 * * * *' || !Number.isFinite(event.scheduledTime) ||
        now - event.scheduledTime > 8 * MINUTE || event.scheduledTime - now > MINUTE) {
      console.log('tennis-heartbeat skipped_late_or_unexpected_tick');
      return;
    }
    if (!env.RALLYBOOK_SITE || typeof env.RALLYBOOK_SITE.fetch !== 'function') {
      console.log('tennis-heartbeat public_data_unverified:site_binding_missing');
      return;
    }
    console.log('tennis-heartbeat ' + await heartbeat(env, {now}));
  }
};
