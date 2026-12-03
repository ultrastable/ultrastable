// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) 2026 Rowan Brad Quni-Gudzinas. Non-commercial use free; commercial use requires a license. See LICENSE.
// PR-NEVER-LOSE-1 (2026-11-27): automation never discards unmerged work. PR #2615 was closed on a stale `conflict` reading although its branch merged cleanly with main.
// Every Worker closer of an unmerged pull request goes through safeClose: read it again live (a null `mergeable` is retried, and still unknown is NOT a conflict),
// never close a mergeable one, try GitHub's update-branch once, and pin the head under refs/archive/pr-<n>-<sha7> (read back) before the close.
// Twin of foundation/prsafe.py. `call(method, path, body)` returns { ok, status, json }.
export const MERGEABLE_STATES = ['clean', 'unstable', 'behind', 'has_hooks', 'blocked', 'draft'];
export const verdict = d => {
  if (!d || d.state !== 'open') return 'closed';
  const ms = String(d.mergeable_state || 'unknown').toLowerCase();
  if (d.mergeable === false || ms === 'dirty') return 'conflict';
  if (d.mergeable === true || MERGEABLE_STATES.includes(ms)) return 'mergeable';
  return 'unknown';
};
export async function livePr(call, repo, n, tries = 4, sleep = ms => new Promise(r => setTimeout(r, ms))) {
  let d = (await call('GET', `/repos/${repo}/pulls/${n}`)).json;
  for (let i = 1; i < tries && d && d.state === 'open' && d.mergeable == null && ['', 'unknown'].includes(String(d.mergeable_state || '').toLowerCase()); i++) { await sleep(1500); d = (await call('GET', `/repos/${repo}/pulls/${n}`)).json; }
  return d;
}
export async function pinHead(call, repo, n, sha) {
  const name = `pr-${n}-${String(sha).slice(0, 7)}`;
  const c = await call('POST', `/repos/${repo}/git/refs`, { ref: `refs/archive/${name}`, sha });
  if (!c.ok && c.status !== 422) return null;  // 422: the ref already exists
  const g = await call('GET', `/repos/${repo}/git/ref/archive/${name}`);
  return g.ok && g.json && g.json.object && g.json.object.sha === sha ? `refs/archive/${name}` : null;
}
export async function inMain(call, repo, sha, base = 'main') {
  const c = await call('GET', `/repos/${repo}/compare/${base}...${sha}`);
  return Boolean(c.ok && c.json && c.json.ahead_by === 0);  // unreadable is not carried
}
// RED-CLOSE-1: true when the head's checks have all finished and one failed. Still running is false; unreadable is null (RED-UNREAD-1).
export async function redHead(call, repo, sha) {
  if (!sha) return false;
  const r = await call('GET', `/repos/${repo}/commits/${sha}/check-runs?per_page=100`);
  if (!r.ok) return null;
  const last = new Map();  // the newest run of each name decides: a draft's `checks` run fails on purpose and stays listed beside the real one
  for (const c of [...((r.ok && r.json && r.json.check_runs) || [])].sort((x, y) => String(x.started_at || '').localeCompare(String(y.started_at || '')) || (x.id || 0) - (y.id || 0))) last.set(c.name, c);
  const runs = [...last.values()];
  if (!runs.length || runs.some(c => c.status !== 'completed')) return false;
  return runs.some(c => ['failure', 'timed_out', 'action_required'].includes(c.conclusion));
}
// -> { closed, reason, ref }. Never throws on a refusal.
// RED-CLOSE-1 (2026-12-01): a red PR reads "mergeable" (state blocked); clearing its ci-failed label restarted the bound's clock every pass (#2895 open and red 77 h).
export async function safeClose(call, repo, n, why, sleep) {
  const d = await livePr(call, repo, n, 4, sleep);
  const v = verdict(d);
  if (v === 'closed') return { closed: false, reason: 'already closed' };
  const red = v !== 'conflict' && await redHead(call, repo, d.head && d.head.sha);
  // RED-UNREAD-1 (2026-12-01): a check read that failed on a spent API quota was read as "not red" and ci-failed came off three red PRs. Unread changes nothing.
  if (red === null) return { closed: false, reason: `checks unreadable: not closed (${why}); labels left as they are` };
  if (v !== 'conflict' && !red) {  // mergeable or unknown: a stale label or a not-yet-computed state is not a conflict
    for (const lab of ['conflict', 'ci-failed']) if ((d.labels || []).some(l => l.name === lab)) await call('DELETE', `/repos/${repo}/issues/${n}/labels/${lab}`);
    return { closed: false, reason: `${v}: not closed (${why})` };
  }
  const u = red ? { ok: false } : await call('PUT', `/repos/${repo}/pulls/${n}/update-branch`);
  if (u.ok) return { closed: false, reason: 'refreshed from main; re-read next pass' };
  const sha = d.head && d.head.sha;
  if (!sha) return { closed: false, reason: 'head sha unreadable' };
  const ref = (await inMain(call, repo, sha)) ? null : await pinHead(call, repo, n, sha);
  if (!ref && !(await inMain(call, repo, sha))) return { closed: false, reason: 'head not pinned, not closed' };
  await call('POST', `/repos/${repo}/issues/${n}/comments`, { body: `PR-NEVER-LOSE-1: closing after ${why}. Head ${sha.slice(0, 10)} is pinned at ${ref || 'main (already contained)'}; the queue item carries it onto current main.` });
  const c = await call('PATCH', `/repos/${repo}/pulls/${n}`, { state: 'closed' });
  return c.ok ? { closed: true, reason: why, ref, sha } : { closed: false, reason: `close ${c.status}` };
}
