# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
"""ASHBY anticipation (Q-ASHBY-anticipation): act on the cause of a coming breach, not on the breach.

A regulator that waits for the error is always one disturbance behind. Given the recent readings of an essential variable, fit a straight line and report
in how many readings it will cross its bound. Registry.anticipate() fires the same step-change menu early, with a prediction the later reading scores.
"""


def time_to_breach(readings, lo=float("-inf"), hi=float("inf")):
    """Readings spaced one tick apart, oldest first. Returns ticks until the fitted line leaves [lo, hi]; 0 if already out, None if flat or heading in."""
    n = len(readings)
    if n < 3:
        return None  # two points are not a trend
    last = readings[-1]
    if last < lo or last > hi:
        return 0.0
    xm, ym = (n - 1) / 2, sum(readings) / n
    den = sum((i - xm) ** 2 for i in range(n))
    slope = sum((i - xm) * (y - ym) for i, y in enumerate(readings)) / den
    if slope == 0:
        return None
    bound = hi if slope > 0 else lo
    if bound in (float("inf"), float("-inf")):
        return None
    ahead = (bound - (ym + slope * (n - 1 - xm))) / slope
    return max(0.0, ahead)
