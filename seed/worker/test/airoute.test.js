// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) 2026 Rowan Brad Quni-Gudzinas. Non-commercial use free; commercial use requires a license. See LICENSE.
import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { routeChat } from '../src/airoute.js';

const d1 = () => { const db = new DatabaseSync(':memory:'); const w = s => ({ bind: (...a) => ({ run: async () => { db.prepare(s).run(...a); return {}; }, first: async () => db.prepare(s).get(...a) || null, all: async () => ({ results: db.prepare(s).all(...a) }) }), run: async () => { db.exec(s); return {}; }, first: async () => db.prepare(s).get() || null, all: async () => ({ results: db.prepare(s).all() }) }); return { prepare: w }; };

test('a chat is routed, cached on repeat, and a Worker with no DB still answers', async () => {
  let n = 0; const AI = { run: async () => { n++; return { response: 'hello there' }; } };
  const env = { DB: d1(), AI }, a = { kind: 'k', models: [{ model: 'm1' }], messages: [{ role: 'system', content: 's' }, { role: 'user', content: 'hi' }] };
  const r1 = await routeChat(env, a), r2 = await routeChat(env, a);
  assert.equal(r1.text, 'hello there'); assert.equal(r1.routed, true); assert.equal(r2.cached, true); assert.equal(n, 1, 'the repeat never reached the model');
  const r3 = await routeChat(env, { ...a, cache: false }); assert.equal(r3.cached, false); assert.equal(n, 2);
  const r4 = await routeChat({ AI }, a); assert.equal(r4.routed, false); assert.equal(r4.text, 'hello there');
});

// AIROUTER-REPROBE-1: a free model whose lifetime pass rate fell under free_give_up is retried when nothing else is left, so the router recovers.
test('router re-probes a dropped free model instead of failing for good', async () => {
  const { createRouter, ensure } = await import('../src/airouter.js');
  const db = d1(); await ensure(db);
  await db.prepare(`INSERT INTO airouter_stats (kind,model,calls,passes,usd) VALUES ('k','m1',20,0,0)`).run();
  const r = createRouter({ db, ai: { run: async () => ({ response: 'fine again' }) }, models: [{ id: 'm1', model: 'm1', tier: 'free' }] });
  const out = await r.call({ kind: 'k', prompt: 'hi', cache: false });
  assert.equal(out.text, 'fine again');
});

// AIROUTER-NO-RUN-1: a call refused before any model ran costs no neurons, and a model the platform reports as deprecated is retired and not called again.
test('a deprecated model is retired after one refusal and charged nothing; the next model answers', async () => {
  const { createRouter, ensure, RETIRE_MS } = await import('../src/airouter.js');
  const db = d1(); await ensure(db);
  let t = Date.parse('2026-11-20T12:00:00Z'); const seen = [];
  const ai = { run: async model => { seen.push(model); if (model === 'gone') throw new Error('5028: gone was deprecated on 2026-11-20. See the model catalog.'); return { response: 'answer' }; } };
  const r = createRouter({ db, ai, now: () => t, models: [{ id: 'a', model: 'gone', tier: 'free', neurons_out: 0.01 }, { id: 'b', model: 'live', tier: 'free' }] });
  assert.equal((await r.call({ kind: 'k', prompt: 'one '.repeat(400), cache: false })).model, 'live');
  const row = await db.prepare(`SELECT neurons, ok FROM airouter_calls WHERE model='gone'`).first();
  assert.equal(row.neurons, 0, 'no model ran, so nothing is charged'); assert.equal(row.ok, 0);
  assert.ok(await db.prepare(`SELECT 1 x FROM airouter_retired WHERE model='gone'`).first());
  seen.length = 0; await r.call({ kind: 'k', prompt: 'two', cache: false });
  assert.deepEqual(seen, ['live'], 'the retired model is not called again');
  t += RETIRE_MS + 1000; seen.length = 0; await r.call({ kind: 'k', prompt: 'three', cache: false });
  assert.equal(seen[0], 'gone', 'after the window it is probed again, in case the report was wrong');
});

test('a governor refusal is charged nothing; a model that answered badly still is', async () => {
  const { createRouter, ensure } = await import('../src/airouter.js');
  const db = d1(); await ensure(db);
  const ai = { run: async model => { if (model === 'refused') throw new Error('AI budget: lean mode allows one model call per tick'); return { response: '' }; } };
  const r = createRouter({ db, ai, models: [{ id: 'a', model: 'refused', tier: 'free' }, { id: 'b', model: 'empty', tier: 'free' }] });
  await assert.rejects(() => r.call({ kind: 'k', prompt: 'p '.repeat(500), cache: false }), /no model passed/);
  assert.equal((await db.prepare(`SELECT neurons FROM airouter_calls WHERE model='refused'`).first()).neurons, 0);
  assert.ok((await db.prepare(`SELECT neurons FROM airouter_calls WHERE model='empty'`).first()).neurons > 0);
});

// READ-BUDGET-12: where the database has the org key-value table, the day's neuron total is kept with a mark, so an ask reads one row and the
// calls logged since. A database without that table gets the full sum, as before.
test('the day total equals the sum over the call log whoever wrote it; it is kept in org where org exists and summed in full where it does not', async () => {
  const { createRouter, ensure } = await import('../src/airouter.js');
  const mk = (withOrg) => {
    const raw = new DatabaseSync(':memory:'); const seen = [];
    const st = s => { let a = []; const o = { bind: (...x) => { a = x; return o; }, run: async () => { raw.prepare(s).run(...a); return {}; }, first: async () => { seen.push(s); return raw.prepare(s).get(...a) || null; }, all: async () => ({ results: raw.prepare(s).all(...a) }) }; return o; };
    if (withOrg) raw.exec('CREATE TABLE org (key TEXT PRIMARY KEY, value TEXT NOT NULL)');
    return { raw, seen, db: { prepare: st, exec: async s => raw.exec(s) } };
  };
  const t = Date.parse('2026-12-01T16:00:00Z'), ai = { run: async () => ({ response: 'x' }) }, models = [{ id: 'm', model: 'm', tier: 'free' }];
  const fill = raw => { const log = (at, tier, n) => raw.prepare("INSERT INTO airouter_calls (at,kind,model,tier,neurons,usd,ok) VALUES (?,'k','m',?,?,0,1)").run(at, tier, n);
    log(t - 86400e3, 'free', 999); for (let i = 0; i < 40; i++) log(t - 1000 + i, 'free', 10); log(t - 500, 'paid', 77); return log; };

  const a = mk(true); await ensure(a.db); const log = fill(a.raw);
  const r = createRouter({ db: a.db, ai, models, now: () => t });
  assert.equal((await r.report()).neurons_today, 400, 'yesterday and paid calls are not today\'s free neurons');
  log(t, 'free', 5); log(t, 'paid', 3);  // written by another isolate after the mark was set
  a.seen.length = 0;
  assert.equal((await r.report()).neurons_today, 405);
  const delta = a.seen.find(s => /FROM airouter_calls WHERE id>\?1/.test(s));
  assert.ok(delta, 'the second read asks only for calls after the mark');
  assert.ok(!a.seen.some(s => /neurons/.test(s) && /FROM airouter_calls WHERE at>=/.test(s)), 'and does not sum the day\'s neurons again');
  assert.match(a.raw.prepare('EXPLAIN QUERY PLAN ' + delta.replaceAll('?1', '41')).all().map(x => x.detail).join(' | '), /SEARCH airouter_calls USING INTEGER PRIMARY KEY \(rowid>/);
  assert.deepEqual(a.raw.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'airouter_%' ORDER BY name").all().map(x => x.name), ['airouter_cache', 'airouter_calls', 'airouter_retired', 'airouter_stats'], 'no table is added');
  assert.equal((await createRouter({ db: a.db, ai, models, now: () => t + 86400e3 }).report()).neurons_today, 0, 'the next day starts from zero');
  a.raw.prepare("UPDATE org SET value='not json' WHERE key='airouter_neurons_day'").run();
  assert.equal((await r.report()).neurons_today, 405, 'a row that does not parse is replaced from the call log');
  a.raw.prepare("UPDATE org SET value=? WHERE key='airouter_neurons_day'").run(JSON.stringify({ day: '2026-12-01', neurons: 'x', last_id: 1 }));
  assert.equal((await r.report()).neurons_today, 405, 'a row with a bad total is replaced from the call log');

  const b = mk(false); await ensure(b.db); fill(b.raw);
  assert.equal((await createRouter({ db: b.db, ai, models, now: () => t }).report()).neurons_today, 400, 'with no org table the day is summed in full');
});
