#!/usr/bin/env python3
"""Argument-hint regression harness (#148 -> #133 items 4 and 6).

Two judgement-call residuals day 080 deferred and day 105 took:

- Item 4: `--ansi` must not be advised as `--ascii`. difflib ranks them
  letter-closest (0.667) with no sense that the two flags mean opposite
  things, so `nearest_option` suppresses that one pair and the typed token
  falls through to the generic `--help` tail. A genuine misspelling
  (`--colr` -> `--color`) must still be advised: the suppression is the pair,
  not the feature.
- Item 6: `git-mood help` (when no `./help` directory exists) must add a
  `did you mean --help?` line, attached in the branch that has just proved
  `help` is not a real directory -- so a real `./help` is charted, never
  shadowed.

Stdlib `unittest`, zero dependencies:

    python3 -m unittest discover -s tests

The negative controls below prove the tests can see the failures they pin,
rather than passing vacuously.
"""

import difflib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import git_mood as gm  # noqa: E402


class MisleadingSuggestionSuppressed(unittest.TestCase):
    """Item 4: the `--ansi` -> `--ascii` antonym suggestion is gone, and only
    it."""

    def test_ansi_gets_no_suggestion(self):
        self.assertIsNone(gm.nearest_option("--ansi"))

    def test_genuine_misspelling_still_advised(self):
        # The suppression is the one pair, not the suggestion machinery.
        self.assertEqual(gm.nearest_option("--colr"), "--color")
        self.assertEqual(gm.nearest_option("--wekes"), "--weeks")

    def test_prefix_and_valid_stems_unaffected(self):
        # Unambiguous prefixes still resolve; a real flag's own stem is
        # unchanged (parse_args guards `near != flag`, not nearest_option).
        self.assertEqual(gm.nearest_option("--co"), "--color")
        self.assertEqual(gm.nearest_option("--ascii"), "--ascii")

    def test_suppression_does_real_work(self):
        # Negative control: without the MISLEADING_NEAR guard, difflib's
        # letter-closest match for `ansi` IS `ascii`, so the suppression is
        # not passing vacuously. If difflib ever stops ranking it this way,
        # this control fails loudly and the guard can be revisited.
        stems = [opt[2:] for opt in gm.LONG_OPTIONS]
        near = difflib.get_close_matches("ansi", stems, 2, 0.6)
        self.assertTrue(near, "difflib found no near match for 'ansi'")
        self.assertEqual(near[0], "ascii")
        self.assertEqual(gm.MISLEADING_NEAR.get("ansi"), "ascii")


class HelpSubcommandHint(unittest.TestCase):
    """Item 6: a missing path named `help` carries a `--help` hint; any other
    missing path does not; a real directory is never touched by the hint."""

    def _missing(self, name):
        """The path `name` does not exist here, so check_directory raises."""
        self.assertFalse(os.path.exists(name))
        with self.assertRaises(gm.EnvProblem) as caught:
            gm.check_directory(name)
        return caught.exception

    def test_missing_help_path_advises_dash_dash_help(self):
        exc = self._missing("help")
        self.assertIn("no such directory: help", str(exc))
        self.assertEqual(exc.advice, "did you mean --help?")

    def test_other_missing_path_has_no_hint(self):
        # Negative control: the hint is scoped to the `help` token, so an
        # ordinary missing directory must not grow a --help advice line.
        exc = self._missing("definitely-not-here-xyz")
        self.assertIsNone(exc.advice)

    def test_real_help_directory_is_not_shadowed(self):
        # os.stat succeeds on a real ./help, so check_directory raises nothing
        # and the hint branch is never reached -- the directory charts.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            helpdir = os.path.join(tmp, "help")
            os.mkdir(helpdir)
            try:
                gm.check_directory(helpdir, label="help")
            except gm.EnvProblem as exc:  # pragma: no cover - would be a bug
                self.fail("a real ./help was shadowed: %s" % exc)

    def test_envproblem_advice_defaults_none(self):
        # Every pre-existing raise passes no advice; the field must stay
        # optional so no other environment error grows a stray second line.
        self.assertIsNone(gm.EnvProblem("no git").advice)


if __name__ == "__main__":
    unittest.main()
