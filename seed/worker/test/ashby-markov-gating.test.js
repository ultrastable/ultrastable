// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
// ASHBY-MARKOV-LIVE-1 and ASHBY-GATING-LIVE-1: the two Ashby concepts run in the tick, not only in the register.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeDb } from './d1shim.js';
import { chainOf, gateRecall, dwellStuck } from '../src/ashby.js';
import { itemChain, atMs } from '../src/chain.js';
import { goalsStep, knobValues, situationOf } from '../src/goals.js';
import { METRICS } from '../src/tick.js';
import { recheckLimit, RECHECK_DEFAULT } from '../src/doer.js';

const H = { a: ['open', 'claimed', 'verified'], b: ['open', 'claimed', 'verified'], c: ['open', 'parked'], d: ['open', 'open', 'claimed', 'verified'] };

test('the chain names the state items never leave and calls it stuck unless it is an allowed end', () => {
  const c = chainOf(H, ['verified']);
  assert.deepEqual(c.transitions.open, { claimed: 3, parked: 1, open: 1 });
  assert.deepEqual(c.absorbing, ['parked', 'verified']);
  assert.deepEqual(c.stuck, ['parked']);
  assert.deepEqual(c.stuck_items, { parked: ['c'] });
});

test('expected steps count only the items that close; a trap is not read as zero steps', () => {
  const e = chainOf(H, ['verified']).expected;
  assert.equal(e.claimed, 1);
  assert.equal(e.open, 2);
  assert.equal(e.parked, null);
});

test('a state that items later leave is not absorbing, so a released item is not stuck', () => {
  const c = chainOf({ x: ['open', 'parked', 'released', 'verified'], y: ['open', 'parked'] }, ['verified']);
  assert.deepEqual(c.stuck, []);
});

test('ASHBY-CHAIN-DWELL-1: a state others leave can still hold one item; a stay past the chain\'s own 90th-percentile stay is stuck', () => {
  const h = 3600e3, now = Date.parse('2026-12-05T00:00:00Z'), t = Date.parse('2026-12-01T00:00:00Z');
  const timed = { a: [['parked', t], ['verified', t + h]], b: [['parked', t], ['verified', t + 2 * h]],
    long: [['failed', t], ['parked', now - 3 * 86400e3]], short: [['parked', now - 0.5 * h]], v: [['parked', t], ['verified', t + h]] };
  const r = dwellStuck(timed, ['verified'], now);
  assert.equal(r.limit_ms.parked, 86400e3);  // stays of 1-2 h, floored at a day
  assert.deepEqual(r.stuck_items, { parked: ['long'] });
  assert.deepEqual(chainOf(Object.fromEntries(Object.entries(timed).map(([k, v]) => [k, v.map(x => x[0])])), ['verified']).stuck, []);  // the pooled chain alone sees none
});

test('a state no item ever left counts any stay, however short', () => {
  const now = Date.parse('2026-12-05T00:00:00Z');
  const r = dwellStuck({ x: [['open', now - 120e3], ['limbo', now - 60e3]] }, ['verified'], now);
  assert.equal(r.limit_ms.limbo, null);
  assert.deepEqual(r.stuck_items, { limbo: ['x'] });
});

test('both formats the Worker writes `at` in read as the same UTC instant', () => {
  assert.equal(atMs('2026-12-01 10:00:00'), atMs('2026-12-01T10:00:00.000Z'));
  assert.ok(Number.isNaN(atMs('')));
});

const seedItems = (db, rows) => {
  for (const [id, status] of rows) db.raw.prepare(`INSERT INTO items (id, title, owner_role, done_check, status) VALUES (?, ?, 'executor', 'probe', ?)`).run(id, id, status);
};
const outcome = (db, id, result, at) => db.raw.prepare(`INSERT INTO outcomes (item_id, surface, action_class, result, at) VALUES (?, 'work_tracker', 'execute', ?, ?)`).run(id, result, at);

test('the tick metric counts open items stuck in an absorbing state, from D1 rows in insertion order', async () => {
  const db = makeDb(), now = Date.parse('2026-12-02T06:00:00Z');
  seedItems(db, [['A', 'done'], ['B', 'blocked'], ['C', 'open'], ['D', 'done']]);
  // `at` written in both formats the Worker uses; order comes from the row id, not the text.
  outcome(db, 'A', 'failed', '2026-12-01 10:00:00'); outcome(db, 'A', 'verified', '2026-12-01T11:00:00Z');
  outcome(db, 'B', 'failed', '2026-12-01T10:00:00Z'); outcome(db, 'B', 'parked', '2026-12-01 12:00:00');
  outcome(db, 'C', 'failed', '2026-12-01T10:00:00Z'); outcome(db, 'C', 'verified', '2026-12-01T11:00:00Z');
  outcome(db, 'D', 'parked', '2026-12-01T09:00:00Z');  // parked too, but the item is done: not counted
  outcome(db, 'OLD', 'parked', '2026-10-01T09:00:00Z');  // outside the 30-day window
  outcome(db, 'E', 'parked', '2026-11-20T09:00:00Z'); outcome(db, 'E', 'verified', '2026-11-20T10:00:00Z');  // parked is left once, after an hour
  outcome(db, 'F', 'failed', '2026-11-25T09:00:00Z'); outcome(db, 'F', 'parked', '2026-11-26T09:00:00Z');   // and F has rested in it since
  seedItems(db, [['E', 'done'], ['F', 'blocked']]);
  const r = await itemChain(db, now);
  assert.deepEqual(r.absorbing, ['verified']);
  assert.deepEqual(r.stuck, { parked: ['F'] });  // B parked 18 h ago, inside a day; F six days ago
  assert.equal(r.n, 1);
  assert.equal(r.limit_h.parked, 24);
  assert.equal(await METRICS.items_stuck_absorbing(db, now), 1);
});

test('an item parked behind the owner gate waits by design and is not counted as stuck', async () => {
  const db = makeDb(), now = Date.parse('2026-12-02T06:00:00Z');
  seedItems(db, [['G', 'blocked'], ['P', 'blocked']]);
  db.raw.prepare(`UPDATE items SET blocker='owner-only: identity-bound step (sign); gate GATE-OWNER-ITEMS, default in effect' WHERE id='G'`).run();
  db.raw.prepare(`UPDATE items SET blocker='probe-gated: closes when selfaudit:x is green' WHERE id='P'`).run();
  outcome(db, 'G', 'parked', '2026-12-01T09:00:00Z'); outcome(db, 'P', 'parked', '2026-12-01T09:00:00Z');
  const r = await itemChain(db, now);
  assert.deepEqual(r.stuck, { parked: ['P'] });
  assert.equal(r.n, 1);
});

test('the metric reads 0, never throws, on an empty ledger', async () => {
  assert.equal(await METRICS.items_stuck_absorbing(makeDb(), Date.now()), 0);
});

test('every builtin goal in seed/autonomy/goals.json names a metric the tick has, including core.close.stuck', () => {
  const cfg = JSON.parse(readFileSync(new URL('../../autonomy/goals.json', import.meta.url), 'utf8'));
  const g = cfg.goals.find(x => x.id === 'core.close.stuck');
  assert.ok(g, 'core.close.stuck is a core goal');
  assert.deepEqual([g.spec, g.op, g.target], ['items_stuck_absorbing', '<=', 0]);
  for (const x of cfg.goals.filter(x => x.source === 'builtin')) assert.ok(METRICS[x.spec], `${x.id} names ${x.spec}, which METRICS lacks`);
  const k = cfg.knobs.find(x => x.goal_id === 'core.close.stuck');
  assert.ok(k, 'core.close.stuck has a knob');
  assert.equal(k.config_path, 'doer.recheck_per_tick');
});

test('a stuck count above 0 raises the recheck cap, and the doer reads the cap the goal loop set', async () => {
  const real = JSON.parse(readFileSync(new URL('../../autonomy/goals.json', import.meta.url), 'utf8'));
  const cfg = { control: { achieve_after: 3, stale_days: 14 }, goals: [{ ...real.goals.find(x => x.id === 'core.close.stuck'), parent_id: null }],
    knobs: [real.knobs.find(x => x.id === 'core.doer.recheck')] };
  const db = makeDb(), now = Date.parse('2026-12-02T06:00:00Z');
  assert.equal(await recheckLimit(db, {}), RECHECK_DEFAULT);  // no knob row yet: the default
  const r = await goalsStep(db, { now, nowIso: new Date(now).toISOString(), config: {} }, cfg, { builtins: { items_stuck_absorbing: async () => 5 } });
  assert.deepEqual(r.adjusted, [{ knob: 'core.doer.recheck', old: 20, new: 30, goal: 'core.close.stuck' }]);
  assert.equal(await recheckLimit(db, {}), 30);
});

test('gateRecall moves only knobs that learned a different value for a new situation', () => {
  const stored = [{ knob_id: 'k', situation: 'lean', value: 2 }, { knob_id: 'k', situation: 'normal', value: 4 }];
  assert.deepEqual(gateRecall('lean', 'normal', [{ id: 'k', value: 4 }, { id: 'j', value: 2 }], stored), [{ id: 'k', from: 4, to: 2 }]);
  assert.deepEqual(gateRecall('lean', 'lean', [{ id: 'k', value: 4 }], stored), []);
});

test('situationOf reads lean from a cost breach or a shed free tier', () => {
  assert.equal(situationOf({}), 'normal');
  assert.equal(situationOf({ costBreach: { over: true } }), 'lean');
  assert.equal(situationOf({ freeTier: { level: 'shed' } }), 'lean');
});

test('adapting a knob while lean does not overwrite what it learned while normal: each situation gets its own value back', async () => {
  const Hr = 3600e3, t0 = Date.parse('2026-11-18T00:00:00Z');
  let val = 0.2; const builtins = { x: async () => val };
  const cfg = { control: { achieve_after: 3, stale_days: 14 }, goals: [{ id: 'core.t', level: 'target', statement: 'x high', source: 'builtin', spec: 'x', op: '>=', target: 0.5 }],
    knobs: [{ id: 'core.k', goal_id: 'core.t', what: 'k', config_path: 'pace.idle_runs', value: 4, min: 1, max: 6, step: 1, effect: -1, cooldown_h: 1, review_h: 1 }] };
  const db = makeDb();
  const step = (now, extra = {}) => goalsStep(db, { now, nowIso: new Date(now).toISOString(), config: {}, ...extra }, cfg, { builtins });
  const k = async () => (await knobValues(db, 'core'))['core.k'].value;
  const normal = await step(t0);
  assert.equal(normal.adjusted[0].new, 3);  // learned under normal
  assert.equal(await k(), 3);
  // The free tier runs short. Nothing was learned for lean yet, so the knob keeps 3; then the goal is met and nothing moves.
  val = 0.9;
  const lean1 = await step(t0 + 5 * Hr, { costBreach: { over: true } });
  assert.equal(lean1.gated, undefined);
  db.raw.prepare(`UPDATE goal_knobs SET value=1 WHERE id='core.k'`).run();  // what the lean pass ends on (as if adapted there)
  await step(t0 + 6 * Hr, { costBreach: { over: true } });
  // Back to normal: the value learned under normal returns, not the lean one.
  const back = await step(t0 + 7 * Hr);
  assert.deepEqual(back.gated, { situation: 'normal', moves: [{ id: 'core.k', from: 1, to: 3 }] });
  assert.equal(await k(), 3);
  // Lean again: the lean value returns.
  const again = await step(t0 + 8 * Hr, { costBreach: { over: true } });
  assert.deepEqual(again.gated, { situation: 'lean', moves: [{ id: 'core.k', from: 3, to: 1 }] });
  assert.equal(await k(), 1);
  assert.equal(db.raw.prepare(`SELECT COUNT(*) n FROM audit_log WHERE kind='goal.gate'`).get().n, 2);
});
