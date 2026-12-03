// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { refreshLiveChanges } from '../src/livechanges.js';
test('only merged PRs are cached, with origin', async () => {
  const batches = [];
  const db = { prepare: sql => ({ bind: (...a) => ({ sql, a }) }), batch: async s => { batches.push(s); } };
  const prs = [{ number: 7, title: 't', merged_at: '2026-11-18T01:00:00Z', html_url: 'u', head: { ref: 'claude/x' }, body: '' }, { number: 8, title: 'c', merged_at: null, head: { ref: 'a' } }];
  const f = async () => ({ ok: true, status: 200, text: async () => JSON.stringify(prs) });
  const r = await refreshLiveChanges({ db, token: 't', repo: 'o/r', fetch: f });
  assert.equal(r.merged_seen, 1);
  assert.equal(batches[0][0].a[3], 'agent session');
});
test('no token is reported, not thrown', async () => { assert.equal((await refreshLiveChanges({ db: {}, repo: 'o/r' })).status, 'no-token'); });

// SUBSTANCE-1: merged PRs are classified from their diff, two per pass, and the verdict survives the next refresh.
import { makeDb } from './d1shim.js';
import { classifyPending, readLiveChanges } from '../src/livechanges.js';
import { readFileSync } from 'node:fs';
test('classifyPending marks a trivial merge trivial and a logic change substantive, and a refresh keeps the verdict', async () => {
  const db = makeDb();
  for (const s of readFileSync(new URL('../migrations/0022_live_changes.sql', import.meta.url), 'utf8').split(';').map(x => x.trim()).filter(Boolean)) await db.prepare(s).run();
  Object.assign(db, { batch: async ss => { for (const s of ss) await s.run(); } });
  const prs = [{ number: 1, title: 'remove unused import', merged_at: '2026-11-21T01:00:00Z', html_url: 'u1', head: { ref: 'agent/x' }, body: 'Executor run x' },
    { number: 2, title: 'fix the lane', merged_at: '2026-11-21T02:00:00Z', html_url: 'u2', head: { ref: 'claude/y' }, body: '' }];
  const files = { 1: [{ filename: 'scripts/a.py', status: 'modified', patch: '@@ -1 +1 @@\n-import json, os\n+import os' }],
    2: [{ filename: 'seed/worker/src/lane.js', status: 'modified', patch: '@@ -1 +1 @@\n-if (a) go();\n+if (a && !b) go();' }] };
  const f = async u => { const m = /pulls\/(\d+)\/files/.exec(u); return m ? { ok: true, status: 200, text: async () => JSON.stringify(files[m[1]]) } : { ok: true, status: 200, text: async () => JSON.stringify(prs) }; };
  await refreshLiveChanges({ db, token: 't', repo: 'o/r', fetch: f });
  const r = await classifyPending({ db, token: 't', max: 2, fetch: f });
  assert.deepEqual(r.classified, { 'o/r#2': 'substantive', 'o/r#1': 'trivial' });
  await refreshLiveChanges({ db, token: 't', repo: 'o/r', fetch: f });
  const seen = Object.fromEntries((await readLiveChanges(db, 'o/r')).changes.map(c => [c.n, c.substance]));
  assert.deepEqual(seen, { 1: 'trivial', 2: 'substantive' });
  assert.deepEqual((await classifyPending({ db, token: 't', fetch: f })).classified, {}, 'nothing left to classify');
});

test('LIVE-STAMP-REPO-1: a pending change in another repository does not invalidate this one\'s kept answer', async () => {
  const db = makeDb();
  for (const s of readFileSync(new URL('../migrations/0022_live_changes.sql', import.meta.url), 'utf8').split(';').map(x => x.trim()).filter(Boolean)) await db.prepare(s).run();
  const ins = (repo, n) => db.prepare('INSERT INTO live_changes (n, repo, title, by_origin, merged_at, url) VALUES (?,?,?,?,?,?)').bind(n, repo, 't' + n, 'bot', `2026-12-01T0${n}:00:00Z`, 'u').run();
  await ins('o/a', 1); await ins('o/b', 2);
  await db.prepare('INSERT INTO live_changes_meta (repo, refreshed_at) VALUES (?,?)').bind('o/a', '2026-12-01T10:00:00Z').run();
  let walks = 0; const prep = db.prepare.bind(db);
  db.prepare = sql => { if (/SELECT n, title, by_origin/.test(sql)) walks++; return prep(sql); };
  await readLiveChanges(db, 'o/a');
  assert.equal(walks, 1);
  await ins('o/b', 3);                                     // another repository gets a merge that is not yet classified
  await readLiveChanges(db, 'o/a');
  assert.equal(walks, 1, 'o/a is answered from its kept reading');
  await ins('o/a', 4);                                     // its own new row still refreshes it
  await readLiveChanges(db, 'o/a');
  assert.equal(walks, 2);
});

test('LIVE-PENDING-INDEX-1: the per-repository pending count reads the partial index, not every row of the repository', async () => {
  const db = makeDb();
  const seen = []; const prep = db.prepare.bind(db);
  db.prepare = sql => { seen.push(sql); return prep(sql); };
  await readLiveChanges(db, 'o/a');
  const sql = seen.find(s => /COUNT\(\*\)/.test(s) && /substance IS NULL/.test(s) && /repo = \?/.test(s));
  assert.ok(sql, 'the per-repository pending count ran');
  const plan = db.raw.prepare('EXPLAIN QUERY PLAN ' + sql).all('o/a').map(r => r.detail).join(' ');
  assert.match(plan, /live_changes_pending/);           // the planner alone picks live_changes_repo_merged and walks the repository (401 rows live)
});
