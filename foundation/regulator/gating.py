# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
"""ASHBY gating (Q-ASHBY-gating): one knob, one value per recurring situation.

A knob that holds a single value overwrites what it learned for one situation when it adapts to another. Gated holds a value per situation, so
adapting to `ci-red` leaves what was learned for `deploy` alone. A situation never seen falls back to the default.
"""


class Gated:
    def __init__(self, default):
        self.default, self.by_situation = default, {}

    def get(self, situation):
        return self.by_situation.get(situation, self.default)

    def set(self, situation, value):
        """Adapt for one situation only. Returns the value it replaced."""
        old = self.get(situation)
        self.by_situation[situation] = value
        return old
