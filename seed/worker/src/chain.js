// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
// ASHBY-MARKOV-LIVE-1: the Markov chain over work items, read from D1 every tick. Each item's outcome rows (oldest first, by row id, because
// `at` is written in two text formats) form its state history; chainOf() in ashby.js names the states items enter and never leave. An open item
// whose last outcome is such a state, and not an allowed end, is stuck. The count is the builtin metric items_stuck_absorbing, which the core goal
// core.close.stuck holds at 0: while it is off target with no knob to move it, the goal loop files its own item and closes it when the count
// returns to 0 (goals.js). An item parked behind the owner gate (blocker "owner-only: ...") waits by design with its default in effect, so it is
// not counted. The python twin is foundation/regulator/absorbing.py.
import { chainOf } from './ashby.js';

export const ALLOWED_ENDS = ['verified', 'superseded'];
export const WINDOW_DAYS = 30, ROW_LIMIT = 5000;
const CLOSED = "('done', 'superseded', 'cancelled')", GATED = 'owner-only:%';

export async function itemChain(db, now = Date.now(), { days = WINDOW_DAYS, limit = ROW_LIMIT, allowed = ALLOWED_ENDS } = {}) {
  const since = new Date(now - days * 86400e3).toISOString().slice(0, 10);
  const rows = (await db.prepare(`SELECT item_id, result FROM outcomes WHERE item_id IS NOT NULL AND substr(at, 1, 10) >= ? ORDER BY id DESC LIMIT ?`).bind(since, limit).all()).results || [];
  const hist = {};
  for (const r of rows.reverse()) (hist[r.item_id] ||= []).push(r.result);
  const c = chainOf(hist, allowed);
  const open = new Set(((await db.prepare(`SELECT id FROM items WHERE status NOT IN ${CLOSED} AND (blocker IS NULL OR blocker NOT LIKE ?)`).bind(GATED).all()).results || []).map(r => r.id));
  const stuck = {}; let n = 0;
  for (const [s, ids] of Object.entries(c.stuck_items)) { const o = ids.filter(id => open.has(id)); if (o.length) { stuck[s] = o.slice(0, 20); n += o.length; } }
  return { n, stuck, absorbing: c.absorbing, expected: c.expected, items: Object.keys(hist).length, rows: rows.length };
}
