# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import unittest

from foundation.regulator import absorbing
from foundation.regulator.gating import Gated

H = {"a": ["open", "claimed", "done"], "b": ["open", "claimed", "done"], "c": ["open", "blocked"], "d": ["open", "open", "claimed", "done"]}


class Markov(unittest.TestCase):
    def test_transitions_count_each_step(self):
        t = absorbing.transitions(H)
        self.assertEqual(t["open"], {"claimed": 3, "blocked": 1, "open": 1})

    def test_a_state_items_cannot_leave_is_stuck_unless_allowed(self):
        self.assertEqual(absorbing.absorbing(H, allowed=["done"]), {"absorbing": ["blocked", "done"], "stuck": ["blocked"]})

    def test_expected_ticks_reach_the_allowed_state(self):
        e = absorbing.expected_ticks(H, ["done"])
        self.assertEqual(e["claimed"], 1.0)
        self.assertGreater(e["open"], 1.0)
        self.assertIsNone(e["blocked"])


class Gating(unittest.TestCase):
    def test_adapting_one_situation_leaves_another_alone(self):
        g = Gated(10)
        g.set("ci-red", 3)
        self.assertEqual((g.get("ci-red"), g.get("deploy")), (3, 10))
        g.set("deploy", 7)
        self.assertEqual(g.get("ci-red"), 3)


if __name__ == "__main__":
    unittest.main()
