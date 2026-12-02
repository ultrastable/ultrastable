# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""PROSE-1 and the lesson `no-template-leaks`: published papers and page data carry no template or placeholder text."""
import unittest
from pathlib import Path
from foundation import prose
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _repo import scratch  # noqa: E402


def _root(text: str) -> Path:
    d = scratch()
    (d / "research/papers").mkdir(parents=True)
    (d / "research/papers/a.md").write_text(text, encoding="utf-8")
    return d


class Leaks(unittest.TestCase):
    def test_template_leak_is_caught(self):
        errs = prose.check(_root("## Executive summary\n\nThis paper reads {study_title} for builders of autonomous systems.\n"))
        self.assertTrue(any("template or placeholder" in e for e in errs))

    def test_undefined_nan_and_todo_are_caught(self):
        for bad in ("The share reads undefined across the window.", "The share reads NaN across the window.", "TODO write this section."):
            self.assertTrue(prose.check(_root(bad)), bad)

    def test_page_data_is_checked_too(self):
        d = _root("A clean paper with nothing in it that looks like a template at all.\n")
        (d / "site").mkdir()
        (d / "site/research-data.js").write_text('export default {"title": "[object Object]"};\n', encoding="utf-8")
        self.assertTrue(any("research-data.js" in e for e in prose.check(d)))

    def test_a_code_span_or_link_is_not_a_leak(self):
        self.assertEqual(prose.leaks("Run `echo {x}` or see https://example.org/{id} for the record."), [])

    def test_published_papers_pass(self):
        self.assertEqual(prose.check(), [])


if __name__ == "__main__":
    unittest.main()
