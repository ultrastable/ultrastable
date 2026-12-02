# SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
# Copyright (c) Ultrastable
"""QUOTA-METER-3: on an Actions runner each `foundation NAME` command prints the API quota left when it ends, and nowhere else."""
import contextlib, io, unittest
from unittest import mock

from foundation import __main__ as cli

ON = {"GITHUB_ACTIONS": "true", "GH_TOKEN": "t", "GITHUB_WORKFLOW": "executor"}


class QuotaAfter(unittest.TestCase):
    def _call(self, env, run):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            return cli.quota_after("ciwatch", run, env), err.getvalue()

    def test_prints_what_is_left_on_a_runner(self):
        left, err = self._call(ON, lambda *a, **k: mock.Mock(returncode=0, stdout="412\n"))
        self.assertEqual(left, "412")
        self.assertIn("ciwatch: QUOTA-METER-3: 412 API calls left after foundation ciwatch", err)

    def test_the_command_the_workflow_started_still_prints(self):
        import os
        self.assertEqual(self._call({**ON, "FOUNDATION_NESTED": str(os.getpid())}, lambda *a, **k: mock.Mock(returncode=0, stdout="7\n"))[0], "7")

    def test_an_unreadable_quota_is_unread_and_an_error_never_escapes(self):
        self.assertEqual(self._call(ON, lambda *a, **k: mock.Mock(returncode=1, stdout=""))[0], "unread")
        def boom(*a, **k):
            raise OSError("no gh")
        self.assertEqual(self._call(ON, boom)[0], "unread")

    def test_silent_off_the_runner_without_a_token_and_in_the_test_workflow(self):
        called = []
        run = lambda *a, **k: called.append(1) or mock.Mock(returncode=0, stdout="1\n")
        for env in ({}, {"GITHUB_ACTIONS": "true"}, {**ON, "GITHUB_WORKFLOW": "checks"}, {**ON, "FOUNDATION_NESTED": "1"}):
            left, err = self._call(env, run)
            self.assertIsNone(left); self.assertEqual(err, "")
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
