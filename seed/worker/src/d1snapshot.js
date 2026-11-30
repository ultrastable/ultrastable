// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
// D1-SNAPSHOT-1 (UNATTENDED-365 dependency offsite-backup): once a day the tick copies its own D1 database into the R2 bucket bound as AUDIT, then reads
// the copy back and counts its rows before it counts as a backup. This is the daily second home beside the weekly restore drill (foundation/backup.py,
// dumps in the ops repository). Format: gzip NDJSON, one {"t": table, "r": row} line per row, so a restore is a plain replay of INSERTs.
// Tables that hold sealed credentials are left out, the same list as doctrine/backup.json exclude_tables (they are re-minted through /connect).
export const EXCLUDE = ['credentials', 'credential_events', 'agent_keys', 'webhook_subscriptions'];
export const PREFIX = 'backups/d1/', KEEP = 14, MAX_ROWS = 200000;
// SNAPSHOT-BOUNDED-1 (measured 2026-11-29..30): the copy used to read every table in one batch and hold all rows, their JSON and the gzip input at
// once. When the database passed about 30 MB of rows the invocation was killed before the object was written, so nothing said "taken today", and
// the next cron read the whole database again: 144 full reads a day, about 1.2 million rows an hour against a budget of 120000, which held the
// tick lean and starved dispatch and execute. Two rules now hold. Memory is bounded: rows are read a page at a time by rowid and written straight
// into one gzip stream, so only a page of rows and the compressed bytes are ever held. Reads are bounded: an attempt is recorded in the bucket
// before the first row is read, so even an invocation that dies has been counted, and a day gets at most MAX_ATTEMPTS, ATTEMPT_GAP_MS apart.
export const PAGE = 5000, MAX_ATTEMPTS = 3, ATTEMPT_GAP_MS = 2 * 3600e3, ATTEMPTS_PREFIX = 'backups/d1-attempts/';

const day = (now) => new Date(now).toISOString().slice(0, 10);
const enc = new TextEncoder();

async function sha256(bytes) {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return [...h].map(b => b.toString(16).padStart(2, '0')).join('');
}
function join(chunks) {
  const out = new Uint8Array(chunks.reduce((n, c) => n + c.length, 0));
  let at = 0;
  for (const c of chunks) { out.set(c, at); at += c.length; }
  return out;
}
async function drain(readable, each) {
  const r = readable.getReader();
  for (;;) { const { done, value } = await r.read(); if (done) return; each(value); }
}
// the stored copy replays to this many rows: the lines are counted as they leave the gunzip stream, never held as one text
async function countRows(bytes) {
  let n = 0;
  await drain(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')), c => { for (let i = 0; i < c.length; i++) if (c[i] === 10) n++; });
  return n;
}
// one page of a table: by rowid, so a page costs only its own rows; a table without a rowid falls back to OFFSET
async function page(db, t, state) {
  if (state.keyed) {
    try {
      const rows = (await db.prepare(`SELECT rowid AS __rid, * FROM "${t}" WHERE rowid > ${state.last} ORDER BY rowid LIMIT ${PAGE}`).all()).results || [];
      if (rows.length) { const rid = Number(rows[rows.length - 1].__rid); if (!Number.isSafeInteger(rid)) throw new Error('rowid is not an integer'); state.last = rid; }
      for (const r of rows) delete r.__rid;
      return rows;
    } catch (e) { if (state.seen) throw e; state.keyed = false; }  // WITHOUT ROWID: no rowid to page on
  }
  return (await db.prepare(`SELECT * FROM "${t}" LIMIT ${PAGE} OFFSET ${state.seen}`).all()).results || [];
}
// the attempt ledger: one small object per database, written before any row is read
async function attempt(bucket, name, now) {
  const key = `${ATTEMPTS_PREFIX}${name}.json`, today = day(now);
  let prev = null;
  try { const o = await bucket.get(key); if (o) prev = JSON.parse(new TextDecoder().decode(await o.arrayBuffer())); } catch { prev = null; }
  const n = prev && prev.day === today ? Number(prev.n) || 0 : 0, lastAt = n ? Date.parse(prev.at) || 0 : 0;
  if (n >= MAX_ATTEMPTS) return { stop: { error: `no copy of ${name} today after ${n} attempts (the last began ${prev.at}); the next attempt is tomorrow`, attempts: n } };
  if (n && now - lastAt < ATTEMPT_GAP_MS) return { stop: { skipped: 'the last attempt did not finish; waiting before the next', attempts: n, next_at: new Date(lastAt + ATTEMPT_GAP_MS).toISOString() } };
  await bucket.put(key, enc.encode(JSON.stringify({ day: today, n: n + 1, at: new Date(now).toISOString() })), { httpMetadata: { contentType: 'application/json' } });
  return { n: n + 1 };
}

// db: a D1 binding; bucket: an R2 binding. Returns a record of names, counts and a hash, never a row.
export async function snapshotD1(db, bucket, { name = 'ultrastable-org', now = Date.now(), keep = KEEP } = {}) {
  if (!bucket) return { skipped: 'no AUDIT bucket bound' };
  if (!db) return { skipped: 'no DB bound' };
  const key = `${PREFIX}${name}/${day(now)}.ndjson.gz`;
  if (await bucket.head(key)) return { skipped: 'already taken today', key };
  const tried = await attempt(bucket, name, now);  // before the first read: a killed invocation is still counted
  if (tried.stop) return tried.stop;
  const listed = await db.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' AND name NOT LIKE 'd1_%' ORDER BY name").all();
  const tables = (listed.results || []).map(r => r.name).filter(t => !EXCLUDE.includes(t) && /^[A-Za-z_][\w]*$/.test(t));
  const gz = new CompressionStream('gzip'), out = [], w = gz.writable.getWriter();
  const pumped = drain(gz.readable, c => out.push(c));
  const counts = {}, truncated = [];
  let rows = 0;
  for (const t of tables) {
    const state = { keyed: true, last: 0, seen: 0 };
    for (;;) {
      let got = await page(db, t, state);
      const full = got.length === PAGE;
      if (state.seen + got.length > MAX_ROWS) { got = got.slice(0, MAX_ROWS - state.seen); truncated.push(t); }
      state.seen += got.length;
      if (got.length) await w.write(enc.encode(got.map(r => JSON.stringify({ t, r })).join('\n') + '\n'));
      if (!full || truncated.includes(t)) break;
    }
    counts[t] = state.seen; rows += state.seen;
  }
  await w.close(); await pumped;
  const bytes = join(out);
  const hash = await sha256(bytes);
  await bucket.put(key, bytes, { httpMetadata: { contentType: 'application/gzip' }, customMetadata: { rows: String(rows), sha256: hash, tables: String(tables.length) } });
  // a copy counts only after it is read back whole: the stored bytes hash the same and replay to the same row count
  const back = await bucket.get(key);
  const backBytes = back ? new Uint8Array(await back.arrayBuffer()) : new Uint8Array();
  const backRows = backBytes.length ? await countRows(backBytes).catch(() => -1) : -1;  // a corrupt copy is a failed readback, not a crash
  const readback = Boolean(back) && (await sha256(backBytes)) === hash && backRows === rows;
  const deleted = readback ? await prune(bucket, `${PREFIX}${name}/`, keep) : 0;  // never prune on a failed copy
  return { key, tables: tables.length, rows, bytes: bytes.length, sha256: hash, readback, excluded: EXCLUDE, truncated, deleted, counts, attempts: tried.n };
}

async function prune(bucket, prefix, keep) {
  const keys = [];
  let cursor;
  do { const l = await bucket.list({ prefix, cursor }); keys.push(...l.objects.map(o => o.key)); cursor = l.truncated ? l.cursor : undefined; } while (cursor);
  const old = keys.sort().slice(0, Math.max(0, keys.length - keep));
  if (old.length) await bucket.delete(old);
  return old.length;
}
