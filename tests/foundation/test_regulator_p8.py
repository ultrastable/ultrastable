# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
import io, sqlite3, unittest
from unittest import mock

from foundation.regulator.audit import next_rate, should_audit
from foundation.regulator import cli


class Audit(unittest.TestCase):
    def test_protected_always_audited(self):
        self.assertTrue(should_audit("c1", ["seed/autonomy/x.json"], ["seed/autonomy/"], 0.0))

    def test_sampling_is_deterministic_and_rate_bounded(self):
        a = [should_audit(f"c{i}", ["a.py"], [], 0.2) for i in range(2000)]
        self.assertEqual(a, [should_audit(f"c{i}", ["a.py"], [], 0.2) for i in range(2000)])
        self.assertTrue(0.12 < sum(a) / 2000 < 0.28)
        self.assertFalse(any(should_audit(f"c{i}", ["a.py"], [], 0.0) for i in range(200)))

    def test_rate_escalates_on_defect_and_decays(self):
        self.assertEqual(next_rate(0.4, True), 0.8)
        self.assertEqual(next_rate(0.8, True), 1.0)
        self.assertEqual(next_rate(0.05, False), 0.05)
        self.assertEqual(next_rate(0.4, False), 0.2)


class Schema(unittest.TestCase):
    def test_schema_output_builds_the_ledger(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            cli.main(["schema"])
        db = sqlite3.connect(":memory:"); db.executescript(out.getvalue())
        names = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        self.assertTrue({"token_log", "conclusion", "step_change", "file_state"} <= names)


if __name__ == "__main__":
    unittest.main()


class AnticipationHabituation(unittest.TestCase):
    def test_trend_predicts_breach_before_it_happens(self):
        from foundation.regulator.anticipate import time_to_breach
        self.assertAlmostEqual(time_to_breach([1, 2, 3, 4], hi=10), 6.0, places=1)
        self.assertIsNone(time_to_breach([5, 5, 5, 5], hi=10))
        self.assertIsNone(time_to_breach([1, 2], hi=10))
        self.assertEqual(time_to_breach([1, 2, 30], hi=10), 0.0)

    def test_registry_names_the_variable_before_the_bound(self):
        from foundation.regulator import Store, EssentialVariable, Registry
        r = Registry(Store(), [EssentialVariable("lat", hi=10)])
        for v in (6, 7, 8, 9):
            r.record("global", "lat", v)
        self.assertEqual(r.anticipate(horizon=3)[0]["ev"], "lat")
        self.assertEqual(r.step(), [])  # still in bounds: nothing fired, only named

    def test_same_breach_unchanged_stops_drawing_responses(self):
        from foundation.regulator import Store, EssentialVariable, Registry
        r = Registry(Store(), [EssentialVariable("err", hi=1)])
        fired = 0
        for _ in range(8):
            r.record("global", "err", 5)
            fired += len(r.step())
        self.assertEqual(fired, 3)
        r.record("global", "err", 6)  # a changed value is new information
        self.assertEqual(len(r.step()), 1)
