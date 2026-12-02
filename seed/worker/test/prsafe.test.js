// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) 2026 Rowan Brad Quni-Gudzinas. Non-commercial use free; commercial use requires a license. See LICENSE.
// RED-CLOSE-1: a red head is closed with its head pinned, never cleared; running or green checks keep the PR open.
import test from 'node:test';
import assert from 'node:assert/strict';
import { safeClose } from '../src/prsafe.js';

const world = runs => {
  const calls = [], refs = {};
  const call = async (m, p, b) => {
    calls.push(m + ' ' + p);
    if (m === 'GET' && p.endsWith('/pulls/7')) return { ok: true, json: { state: 'open', mergeable: true, mergeable_state: 'blocked', head: { sha: 'abcdef1234567' }, labels: [{ name: 'ci-failed' }] } };
    if (p.includes('/check-runs')) return { ok: true, json: { check_runs: runs } };
    if (p.includes('/compare/')) return { ok: true, json: { ahead_by: 2 } };
    if (m === 'POST' && p.endsWith('/git/refs')) { refs[b.ref] = b.sha; return { ok: true }; }
    if (p.includes('/git/ref/archive/')) return { ok: true, json: { object: { sha: refs['refs/archive/' + p.split('/git/ref/archive/')[1]] } } };
    return { ok: true, json: {} };
  };
  return { call, calls };
};
const nap = async () => {};

test('a finished red head is pinned and closed, its label is not cleared', async () => {
  const w = world([{ status: 'completed', conclusion: 'failure' }]);
  const r = await safeClose(w.call, 'o/r', 7, 'red', nap);
  assert.equal(r.closed, true);
  assert.ok(!w.calls.some(c => c.startsWith('DELETE')));
  assert.ok(!w.calls.some(c => c.endsWith('/update-branch')));
});
test('running or green checks keep the PR open', async () => {
  for (const runs of [[{ name: 'a', status: 'in_progress' }, { name: 'b', status: 'completed', conclusion: 'failure' }], [{ status: 'completed', conclusion: 'success' }]]) {
    assert.equal((await safeClose(world(runs).call, 'o/r', 7, 'x', nap)).closed, false);
  }
});
test('a stale draft failure beside a later green run of the same name is not red', async () => {
  const runs = [{ name: 'checks', status: 'completed', conclusion: 'failure', started_at: '2026-12-01T21:07:00Z' }, { name: 'checks', status: 'completed', conclusion: 'success', started_at: '2026-12-01T21:20:00Z' }];
  assert.equal((await safeClose(world(runs).call, 'o/r', 7, 'x', nap)).closed, false);
});
test('an unreadable check read changes nothing (RED-UNREAD-1)', async () => {
  const w = world([]);
  const call = async (m, p, b) => (p.includes('/check-runs') ? (w.calls.push(m + ' ' + p), { ok: false, status: 403 }) : w.call(m, p, b));
  const r = await safeClose(call, 'o/r', 7, 'x', nap);
  assert.equal(r.closed, false);
  assert.match(r.reason, /unreadable/);
  assert.ok(!w.calls.some(c => /^(DELETE|PUT|PATCH)/.test(c)));
});
