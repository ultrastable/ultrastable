# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
import unittest
from foundation import ledger
class Bound(unittest.TestCase):  # LEDGER-BOUND-1
    def test_an_oversize_ledger_keeps_its_newest_whole_rows(self):
        old = "".join(f'{{"n": {i}}}\n' for i in range(1000))
        out = ledger.merged_text(old, '{"n": 1000}\n', "ops/x.jsonl") if len(old) <= ledger.MAX_LEDGER_BYTES else None
        self.assertTrue(out.endswith('{"n": 1000}\n'))
        cut = ledger.bound(old, 200)
        self.assertLessEqual(len(cut), 200); self.assertTrue(cut.endswith('{"n": 999}\n')); self.assertTrue(cut.startswith('{"n"'))
    def test_a_small_ledger_is_untouched_and_an_unchanged_oversize_one_is_shrunk(self):
        self.assertEqual(ledger.bound("a\nb\n"), "a\nb\n")
        big = "x" * 100 + "\n"
        ledger.MAX_LEDGER_BYTES, keep = 250, ledger.MAX_LEDGER_BYTES
        try: self.assertLessEqual(len(ledger.merged_text(big * 5, "", "ops/y.jsonl")), 250)
        finally: ledger.MAX_LEDGER_BYTES = keep
if __name__ == "__main__": unittest.main()
