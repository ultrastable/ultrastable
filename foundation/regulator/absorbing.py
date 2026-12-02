# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
"""ASHBY Markov chain (Q-ASHBY-markov): read item statuses as a chain and find the states items cannot leave.

Given each item's ordered status history, count transitions, name the absorbing states (items enter and never leave) and, for a chain whose absorbing
states are all allowed, the expected ticks from each other state to absorption. An absorbing state that is not allowed is where work gets stuck.
"""
from collections import Counter, defaultdict


def transitions(histories):
    """histories: {item: [status, ...]} oldest first. Returns {state: {next_state: count}}; a repeated status counts as staying."""
    t = defaultdict(Counter)
    for states in histories.values():
        for a, b in zip(states, states[1:]):
            t[a][b] += 1
    return {a: dict(c) for a, c in t.items()}


def absorbing(histories, allowed=()):
    """States that items reach and never leave (the last status of some item, with every observed exit from it being itself).
    Returns {"absorbing": [...], "stuck": [...]} where stuck are the absorbing states not on `allowed`."""
    t = transitions(histories)
    last = {s[-1] for s in histories.values() if s}
    ab = sorted(s for s in last if all(b == s for b in t.get(s, {})))
    return {"absorbing": ab, "stuck": [s for s in ab if s not in set(allowed)]}


def expected_ticks(histories, allowed, sweeps=500):
    """Expected steps from each non-absorbing state to an allowed absorbing state, by value iteration on observed transition probabilities.
    A state whose items never reach one is returned as None."""
    t = transitions(histories)
    goal = set(allowed)
    states = set(t) | {b for c in t.values() for b in c}
    e = {s: 0.0 if s in goal else 0.0 for s in states}
    for _ in range(sweeps):
        for s in states:
            if s in goal or s not in t:
                continue
            n = sum(t[s].values())
            e[s] = 1 + sum(c / n * e.get(b, 0.0) for b, c in t[s].items() if b != s) / max(1e-9, 1 - t[s].get(s, 0) / n) if t[s].get(s, 0) < n else float("inf")
    reach = set(goal)
    grew = True
    while grew:
        grew = False
        for s, c in t.items():
            if s not in reach and any(b in reach for b in c):
                reach.add(s)
                grew = True
    return {s: (round(e[s], 2) if s in reach and e[s] != float("inf") else None) for s in sorted(states) if s not in goal}
