# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""Four regulators from Ashby's journal that the slow loop lacked (ASHBY-CONCEPTS-1, RESEARCH-IN-CODE-1). Each is a pure function the tick calls.

anticipate   (journal pp. 5845, 6328, 6347) A regulator that acts only on the error is one disturbance behind. A variable still inside its limits
             whose recent readings project it outside them within the horizon is treated as out, so the slow loop can act before the breach.
habituation  (pp. 4524, 5512, 5674) A disturbance repeated without consequence should draw less and less response. When the last steps on a
             variable were all reverted and the reading never moved, the loop waits longer before each further step (patience doubles, capped).
situation /  (p. 6165) Adaptations to recurring situations need separate channels, so adapting to one does not overwrite another. A kept step is
recall       stored with the situation it was kept in (which other variables were out); when that situation recurs, the kept value is tried first.
chain        (pp. 4539, 4700, 4904) A process with transition probabilities runs to its absorbing states. Item status transitions are read as a
             Markov chain: states that absorb but are not on the allowed list, and the expected transitions to closure, become readings.
"""
from __future__ import annotations
import json
from pathlib import Path

HORIZON = 3       # ticks ahead an anticipation looks
LEAST = 4         # measured readings an anticipation needs
HABIT = 3         # reverted steps with no movement before a variable is habituated
TERMINAL = ("closed",)


def _slope(ys):
    n = len(ys)
    mx, my = (n - 1) / 2, sum(ys) / n
    den = sum((i - mx) ** 2 for i in range(n))
    return sum((i - mx) * (y - my) for i, y in enumerate(ys)) / den if den else 0.0


def anticipate(values, lo=None, hi=None, horizon=HORIZON, least=LEAST) -> float | None:
    """The projected value `horizon` ticks ahead when it leaves [lo, hi] while the latest reading is inside; None otherwise."""
    ys = [float(v) for v in values if isinstance(v, (int, float))][-8:]
    if len(ys) < least:
        return None
    cur, out = ys[-1], lambda y: (lo is not None and y < lo) or (hi is not None and y > hi)
    if any(out(y) for y in ys[-least:]):  # only a run that has been inside its limits is projected; a recovery is not a trend
        return None
    proj = cur + _slope(ys) * horizon
    return round(proj, 4) if (lo is not None and proj < lo) or (hi is not None and proj > hi) else None


def habituation(steps, verdicts, last=HABIT, cap=4, eps=1e-9) -> int:
    """How much the response has decayed: 1 normally; 2, then up to `cap`, once the last `last` settled steps on a variable were all reverted and
    the reading they were taken at never moved. The tick multiplies its patience by this, so the same unanswered disturbance is answered less often."""
    done = [s for s in steps if s["id"] in verdicts]
    run = 0
    for s in reversed(done):
        if verdicts[s["id"]] != "reverted" or not isinstance(s.get("value"), (int, float)) or abs(s["value"] - done[-1]["value"]) > eps:
            break
        run += 1
    return 1 if run < last else min(cap, 2 ** (run - last + 1))


def situation(out_keys) -> str:
    """The channel a kept value belongs to: the sorted set of other variables out of limits at the time ('calm' when none)."""
    return "|".join(sorted(out_keys)) or "calm"


def recall(rows, var, idx, sit):
    """The value of ladder step `idx` last kept for `var` in situation `sit`, or None."""
    kept = {r["step_id"] for r in rows if r.get("ev") == "verdict" and r.get("verdict") == "kept"}
    for r in reversed(rows):
        if r.get("ev") == "step" and r.get("var") == var and r.get("idx") == idx and r.get("situation") == sit and r["id"] in kept and "after" in r:
            return r["after"]
    return None


def chain(rows) -> dict:
    """Item status transitions as an absorbing Markov chain. Each item's events in time order are its path from 'new'; a state that no item has
    left is absorbing. Returns transition probabilities, absorbing states, those not in TERMINAL, and expected transitions from 'new' to closure."""
    by = {}
    for r in sorted(rows, key=lambda r: r.get("at", "")):
        if r.get("id") and r.get("event"):
            by.setdefault(r["id"], ["new"]).append(r["event"])
    counts = {}
    for path in by.values():
        for a, b in zip(path, path[1:]):
            counts.setdefault(a, {}).setdefault(b, 0)
            counts[a][b] += 1
    states = sorted({s for p in by.values() for s in p})
    P = {a: {b: n / sum(nx.values()) for b, n in nx.items()} for a, nx in counts.items()}
    absorbing = [s for s in states if s not in P]
    # expected steps to absorption t = (I - Q)^-1 1, solved by Gauss-Jordan on the transient states
    tr = [s for s in states if s in P]
    n = len(tr)
    A = [[(1.0 if i == j else 0.0) - P[tr[i]].get(tr[j], 0.0) for j in range(n)] + [1.0] for i in range(n)]
    try:
        for c in range(n):
            p = max(range(c, n), key=lambda r: abs(A[r][c]))
            if abs(A[p][c]) < 1e-12:
                raise ZeroDivisionError
            A[c], A[p] = A[p], A[c]
            A[c] = [x / A[c][c] for x in A[c]]
            for r in range(n):
                if r != c:
                    A[r] = [x - A[r][c] * y for x, y in zip(A[r], A[c])]
        t = {tr[i]: A[i][n] for i in range(n)}
    except ZeroDivisionError:  # a closed cycle with no exit: closure is never expected
        t = {}
    return {"items": len(by), "states": states, "P": P, "absorbing": absorbing, "absorbing_unlisted": [s for s in absorbing if s not in TERMINAL],
            "expected_to_absorb": round(t["new"], 3) if "new" in t else None}


def chain_readings(root) -> dict:
    p = Path(root) / "ops/issue-lifecycle.jsonl"
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []
    if not rows:
        return {"item_absorbing_unlisted": None, "item_expected_transitions": None}
    c = chain(rows)
    return {"item_absorbing_unlisted": len(c["absorbing_unlisted"]), "item_expected_transitions": c["expected_to_absorb"]}
