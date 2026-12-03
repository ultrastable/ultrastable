// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { gunzipSync } from 'node:zlib';
import { snapshotD1, EXCLUDE, PREFIX, PAGE, MAX_ATTEMPTS, ATTEMPT_GAP_MS, ATTEMPTS_PREFIX } from '../src/d1snapshot.js';

const d1 = (db, log = []) => {
  const stmt = (s) => ({ all: async () => { const results = db.prepare(s).all(); log.push({ sql: s, rows: results.length }); return { results }; } });
  return { log, prepare: stmt, batch: async () => { throw new Error('the snapshot reads a page at a time, never every table in one batch'); } };
};
const r2 = (broken = false) => {
  const m = new Map();
  return { m,
    head: async (k) => (m.has(k) ? { key: k } : null),
    put: async (k, v) => { m.set(k, broken ? new Uint8Array([1, 2, 3]) : new Uint8Array(v)); },
    get: async (k) => (m.has(k) ? { arrayBuffer: async () => m.get(k).buffer } : null),
    list: async ({ prefix }) => ({ objects: [...m.keys()].filter(k => k.startsWith(prefix)).map(key => ({ key })), truncated: false }),
    delete: async (ks) => { for (const k of [].concat(ks)) m.delete(k); } };
};
const fixture = () => {
  const db = new DatabaseSync(':memory:');
  db.exec("CREATE TABLE items (id TEXT, title TEXT); INSERT INTO items VALUES ('a','one'),('b','two'); CREATE TABLE credentials (k TEXT); INSERT INTO credentials VALUES ('sealed');");
  return db;
};

test('a daily snapshot is stored, read back whole and taken once per day; sealed credentials stay out', async () => {
  const b = r2(), now = Date.parse('2026-11-22T01:00:00Z');
  const r = await snapshotD1(d1(fixture()), b, { now });
  assert.equal(r.key, `${PREFIX}ultrastable-org/2026-11-22.ndjson.gz`);
  assert.equal(r.rows, 2);
  assert.equal(r.readback, true);
  assert.deepEqual(Object.keys(r.counts), ['items']);
  assert.equal((await snapshotD1(d1(fixture()), b, { now })).skipped, 'already taken today');
});

test('a copy that does not read back is reported, and nothing is pruned on it', async () => {
  const b = r2(true);
  for (const d of ['2026-11-01', '2026-11-02']) b.m.set(`${PREFIX}ultrastable-org/${d}.ndjson.gz`, new Uint8Array([0]));
  const r = await snapshotD1(d1(fixture()), b, { now: Date.parse('2026-11-22T01:00:00Z'), keep: 1 });
  assert.equal(r.readback, false);
  assert.equal(r.deleted, 0);
});

test('only the newest copies are kept', async () => {
  const b = r2();
  for (const d of ['2026-11-01', '2026-11-02', '2026-11-03']) b.m.set(`${PREFIX}ultrastable-org/${d}.ndjson.gz`, new Uint8Array([0]));
  const r = await snapshotD1(d1(fixture()), b, { now: Date.parse('2026-11-22T01:00:00Z'), keep: 2 });
  assert.equal(r.deleted, 2);
  assert.deepEqual([...b.m.keys()].filter(k => k.startsWith(PREFIX)).sort(), [`${PREFIX}ultrastable-org/2026-11-03.ndjson.gz`, `${PREFIX}ultrastable-org/2026-11-22.ndjson.gz`]);
});

test('no bucket bound is a stated skip, never a pass', async () => {
  assert.equal((await snapshotD1(d1(fixture()), null)).skipped, 'no AUDIT bucket bound');
});

// SNAPSHOT-BOUNDED-1
const big = (n) => {
  const db = new DatabaseSync(':memory:');
  db.exec('CREATE TABLE beats (id INTEGER PRIMARY KEY AUTOINCREMENT, detail TEXT); CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT) WITHOUT ROWID;');
  const ins = db.prepare('INSERT INTO beats (detail) VALUES (?)'), kv = db.prepare('INSERT INTO kv VALUES (?, ?)');
  for (let i = 0; i < n; i++) ins.run('row ' + i);
  for (let i = 0; i < 3; i++) kv.run('k' + i, 'v' + i);
  db.exec('DELETE FROM beats WHERE id % 7 = 0');  // gaps in rowid, as retention leaves them
  return db;
};

test('a table larger than a page is read a page at a time by rowid and every row is copied once, in one gzip stream', async () => {
  const n = PAGE * 2 + 10, db = d1(big(n)), b = r2(), now = Date.parse('2026-11-30T00:05:00Z');
  const r = await snapshotD1(db, b, { now });
  const kept = n - Math.floor(n / 7);
  assert.deepEqual(r.counts, { beats: kept, kv: 3 });
  assert.equal(r.readback, true);
  assert.ok(Math.max(...db.log.map(q => q.rows)) <= PAGE, 'no query returns more than a page');
  assert.ok(db.log.filter(q => /FROM "beats"/.test(q.sql)).every(q => /rowid > \d+ ORDER BY rowid LIMIT/.test(q.sql)), 'a rowid table is paged by key, never by a full scan');
  const lines = gunzipSync(b.m.get(r.key)).toString().trim().split('\n').map(l => JSON.parse(l));
  assert.equal(lines.length, kept + 3);
  assert.equal(new Set(lines.filter(l => l.t === 'beats').map(l => l.r.id)).size, kept, 'no row twice, none missing');
  assert.ok(lines.every(l => !('__rid' in l.r)), 'the paging key is not part of the copy');
  assert.deepEqual(lines.filter(l => l.t === 'kv').map(l => l.r.k), ['k0', 'k1', 'k2'], 'a table without a rowid is still copied');
});

test('a copy that dies mid-read is counted before it reads: the next cron waits, and a day reads the database at most MAX_ATTEMPTS times', async () => {
  const b = r2(), t0 = Date.parse('2026-11-30T00:05:00Z');
  let reads = 0;
  const dying = { prepare: (s) => ({ all: async () => { if (/sqlite_master/.test(s)) { reads++; throw new Error('invocation killed'); } return { results: [] }; } }) };
  const go = (now) => snapshotD1(dying, b, { now }).catch(e => ({ threw: e.message }));
  assert.equal((await go(t0)).threw, 'invocation killed');
  for (let m = 10; m < 120; m += 10) assert.match((await go(t0 + m * 60e3)).skipped, /waiting before the next/);  // the storm: every ten minutes
  assert.equal(reads, 1, 'eleven crons later the database was read once');
  for (let i = 1; i < MAX_ATTEMPTS; i++) assert.equal((await go(t0 + i * ATTEMPT_GAP_MS)).threw, 'invocation killed');
  const spent = await go(t0 + MAX_ATTEMPTS * ATTEMPT_GAP_MS);
  assert.match(spent.error, new RegExp(`no copy of ultrastable-org today after ${MAX_ATTEMPTS} attempts`));
  assert.equal(reads, MAX_ATTEMPTS);
  assert.equal((await go(t0 + 86400e3)).threw, 'invocation killed', 'a new day starts a new count');
  assert.ok(![...b.m.keys()].some(k => k.startsWith(PREFIX)) && b.m.has(`${ATTEMPTS_PREFIX}ultrastable-org.json`), 'the attempt ledger is outside the pruned prefix');
});

test('the excluded tables match the weekly drill (doctrine/backup.json)', () => {
  const p = new URL('../../../doctrine/backup.json', import.meta.url);
  if (!existsSync(p)) return;  // seed checkout
  assert.deepEqual([...EXCLUDE].sort(), [...JSON.parse(readFileSync(p, 'utf8')).exclude_tables].sort());
});
