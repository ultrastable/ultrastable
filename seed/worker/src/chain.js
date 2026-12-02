// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
// ASHBY-MARKOV-LIVE-1: the Markov chain over work items, read from D1 every tick. Each item's outcome rows (oldest first, by row id, because
// `at` is written in two text formats) form its state history; chainOf() in ashby.js names the states items enter and never leave. An open item
// whose last outcome is such a state, and not an allowed end, is stuck. The count is the builtin metric items_stuck_absorbing, which the core goal
// core.close.stuck holds at 0: while it is off target with no knob to move it, the goal loop files its own item and closes it when the count
// returns to 0 (goals.js). An item parked behind the owner gate (blocker "owner-only: ...") waits by design with its default in effect, so it is
// not counted. ASHBY-CHAIN-DWELL-1: a state items leave on average can still hold one item for good (live on 2026-12-02: 0 absorbing states, 266
// open items resting in parked or failed), so an item is also stuck when its current stay outlasts the chain's own 90th-percentile stay in that
// state (dwellStuck in ashby.js, at least a day). The python twin is foundation/regulator/absorbing.py.
import { chainOf, dwellStuck } from './ashby.js';

export const ALLOWED_ENDS = ['verified', 'superseded'];
export const WINDOW_DAYS = 30, ROW_LIMIT = 5000;
const CLOSED = "('done', 'superseded', 'cancelled')", GATED = 'owner-only:%';

// `at` is written as '2026-12-01 10:00:00' (SQLite datetime) and as ISO 2026-12-01T10:00:00.000Z; both are UTC.
export function atMs(at) { const t = String(at || ''); return Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(t) ? t : t.replace(' ', 'T') + 'Z'); }

export async function itemChain(db, now = Date.now(), { days = WINDOW_DAYS, limit = ROW_LIMIT, allowed = ALLOWED_ENDS } = {}) {
  const since = new Date(now - days * 86400e3).toISOString().slice(0, 10);
  const rows = (await db.prepare(`SELECT item_id, result, at FROM outcomes WHERE item_id IS NOT NULL AND substr(at, 1, 10) >= ? ORDER BY id DESC LIMIT ?`).bind(since, limit).all()).results || [];
  const hist = {}, timed = {};
  for (const r of rows.reverse()) { (hist[r.item_id] ||= []).push(r.result); (timed[r.item_id] ||= []).push([r.result, atMs(r.at)]); }
  const c = chainOf(hist, allowed), d = dwellStuck(timed, allowed, now);
  const open = new Set(((await db.prepare(`SELECT id FROM items WHERE status NOT IN ${CLOSED} AND (blocker IS NULL OR blocker NOT LIKE ?)`).bind(GATED).all()).results || []).map(r => r.id));
  const stuck = {}; let n = 0;
  for (const [s, ids] of Object.entries(d.stuck_items)) { const o = ids.filter(id => open.has(id)); if (o.length) { stuck[s] = o.slice(0, 20); n += o.length; } }
  return { n, stuck, absorbing: c.absorbing, expected: c.expected, limit_h: Object.fromEntries(Object.entries(d.limit_ms).map(([k, v]) => [k, v === null ? null : Math.round(v / 36e5)])), items: Object.keys(hist).length, rows: rows.length };
}
