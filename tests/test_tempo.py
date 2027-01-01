#!/usr/bin/env python3
"""Tempo bar-chart regression harness (#166 item 7 / #144 item 7).

The tempo panel was one sparkline row dwarfed by three or four caption lines.
Day 118 redrew it as a short vertical bar chart (`TEMPO_ROWS` rows). These
tests pin the invariants that redraw must keep, not its exact glyphs: the chart
is a fixed number of rows, bar height rises with the week's commit count, a
peak week fills the full height, an empty week reads as a baseline dot rather
than vanishing, every row stays inside 80 cells at the scales real repositories
reach, and `--ascii` draws with the ASCII ramp and no block glyphs. git-mood's
renderer has a long history (#44) of a logic change introducing a fresh defect,
so the negative controls below prove these checks can see the failures they
guard rather than passing vacuously.

    python3 -m unittest discover -s tests
"""

import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import git_mood as gm  # noqa: E402


BLOCKS = set(gm.GLYPHS["spark"])          # ▁▂▃▄▅▆▇█
ZERO = gm.GLYPHS["spark_zero"]            # ·
ASCII_RAMP = set(gm.ASCII_GLYPHS["spark"])
ASCII_ZERO = gm.ASCII_GLYPHS["spark_zero"]
START = date(2026, 1, 5)                  # a Monday
TODAY = date(2026, 12, 17)


def cols(values):
    """spark_bars reads only each column's third field (the commit count)."""
    return [(0, 1, v) for v in values]


def icols(values):
    """One-week columns with *real* first-week indices. longest_quiet reads
    the first field (cols() zeroes it, which spark_bars does not care about),
    so its tests build columns this way: column i is week i."""
    return [(i, 1, v) for i, v in enumerate(values)]


def filled_cells(column_chars, zero):
    """How many of a single column's cells carry a bar, counted bottom-up.
    A blank space and the low-ink zero glyph are not bars."""
    return sum(1 for ch in column_chars if ch != " " and ch != zero)


def column_strip(rows, index):
    """The glyphs of one column, top row first."""
    return [row[index] if index < len(row) else " " for row in rows]


class SparkBarShape(unittest.TestCase):
    def test_row_count_is_tempo_rows(self):
        rows = gm.spark_bars(cols([1, 5, 27, 3]), 27, gm.TEMPO_ROWS, gm.GLYPHS)
        self.assertEqual(len(rows), gm.TEMPO_ROWS)

    def test_peak_column_fills_full_height(self):
        # The week equal to `top` reaches every row; its top cell is a bar.
        values = [1, 5, 27, 3]
        rows = gm.spark_bars(cols(values), 27, gm.TEMPO_ROWS, gm.GLYPHS)
        peak_index = values.index(27)
        strip = column_strip(rows, peak_index)
        self.assertEqual(filled_cells(strip, ZERO), gm.TEMPO_ROWS)
        self.assertIn(strip[0], BLOCKS)   # the top row of the peak is a bar

    def test_height_is_monotonic_in_value(self):
        values = [0, 1, 2, 4, 8, 13, 20, 27]
        rows = gm.spark_bars(cols(values), max(values), gm.TEMPO_ROWS,
                             gm.GLYPHS)
        heights = [filled_cells(column_strip(rows, i), ZERO)
                   for i in range(len(values))]
        for lo, hi in zip(heights, heights[1:]):
            self.assertLessEqual(lo, hi, "height fell as commits rose: %r"
                                 % heights)
        self.assertEqual(heights[0], 0)          # the empty week has no bar
        self.assertGreaterEqual(heights[1], 1)   # a one-commit week shows one

    def test_any_commit_shows_at_least_one_step(self):
        # A single commit against a towering peak still draws a bar, never
        # nothing: the one-row panel's own rule, carried up.
        rows = gm.spark_bars(cols([1, 10000]), 10000, gm.TEMPO_ROWS, gm.GLYPHS)
        self.assertGreaterEqual(filled_cells(column_strip(rows, 0), ZERO), 1)

    def test_empty_week_is_a_baseline_dot(self):
        rows = gm.spark_bars(cols([0, 5, 0, 9]), 9, gm.TEMPO_ROWS, gm.GLYPHS)
        baseline = rows[-1]
        self.assertEqual(baseline[0], ZERO)   # leading empty week -> dot
        self.assertEqual(baseline[2], ZERO)   # interior lull -> dot
        # and nothing but blanks sits above an empty interior week
        for row in rows[:-1]:
            self.assertEqual(row[2] if 2 < len(row) else " ", " ")

    def test_single_column_renders_full_height(self):
        rows = gm.spark_bars(cols([19]), 19, gm.TEMPO_ROWS, gm.GLYPHS)
        self.assertEqual(len(rows), gm.TEMPO_ROWS)
        self.assertEqual(filled_cells(column_strip(rows, 0), ZERO),
                         gm.TEMPO_ROWS)

    def test_rows_are_right_trimmed(self):
        # A short newest column leaves blank cells above it; those are trimmed,
        # so no row carries trailing spaces. (A trailing empty *week* keeps its
        # baseline dot, which is not whitespace.)
        rows = gm.spark_bars(cols([27, 1]), 27, gm.TEMPO_ROWS, gm.GLYPHS)
        for row in rows:
            self.assertEqual(row, row.rstrip(" "),
                             "row has trailing spaces: %r" % row)


class AsciiMode(unittest.TestCase):
    def test_ascii_uses_only_the_ascii_ramp(self):
        rows = gm.spark_bars(cols([0, 1, 5, 27, 3]), 27, gm.TEMPO_ROWS,
                             gm.ASCII_GLYPHS)
        allowed = ASCII_RAMP | {ASCII_ZERO, " "}
        for row in rows:
            for ch in row:
                self.assertIn(ch, allowed, "ascii row drew %r" % ch)
            for ch in row:
                self.assertNotIn(ch, BLOCKS, "ascii row drew a block glyph")


class WidthBound(unittest.TestCase):
    # Weekly arrays across the scales render_tempo meets: a flat repo, a spiky
    # one, the 52-column cap, a repo that buckets past the cap, and five-digit
    # weekly counts that stretch the captions.
    WEEKLIES = [
        [0] * 26,
        [3] * 26,
        [0, 1, 2, 5, 0, 0, 13, 27, 4, 1, 0, 9] + [0] * 14,
        list(range(52)),
        list(range(130)),                       # buckets: size 3, a short lead
        [99999, 1, 40000, 250, 0, 7] + [12345] * 20,
    ]

    def test_every_tempo_line_within_80_cells(self):
        for g in (gm.GLYPHS, gm.ASCII_GLYPHS):
            for weekly in self.WEEKLIES:
                for clamped in (0, 4):
                    lines = gm.render_tempo(weekly, START, clamped, TODAY,
                                            gm.Ink(False), g)
                    for line in lines:
                        self.assertLessEqual(
                            gm.display_width(line), 80,
                            "tempo line %r is %d cells (clamped=%d)"
                            % (line, gm.display_width(line), clamped))

    def test_bar_block_is_tempo_rows_tall(self):
        # render_tempo's first TEMPO_ROWS lines are the chart; the captions
        # follow. The top line carries the "tempo" gutter label.
        lines = gm.render_tempo([0, 1, 5, 27, 3], START, 0, TODAY,
                                gm.Ink(False), gm.GLYPHS)
        self.assertTrue(lines[0].startswith("tempo"))
        self.assertIn("commits/week", lines[gm.TEMPO_ROWS])
        self.assertTrue(any("peak" in line for line in lines))

    def test_bar_rows_align_under_the_gutter(self):
        # The top bar row carries the "tempo" gutter label; the rows below it
        # indent to the same column, so the chart stands as one block. If the
        # label width and the indent width ever diverged, row 0 would misalign
        # against the rest with no other test catching it (#166 critic nit 4,
        # the silent-misalign class #44 favors).
        self.assertEqual(gm.GUTTER, len(gm.INDENT))
        for weekly in ([0, 1, 5, 27, 3], [19], list(range(60))):
            lines = gm.render_tempo(weekly, START, 0, TODAY, gm.Ink(False),
                                    gm.GLYPHS)
            # Row 0 carries the label; rows below indent to the same column.
            self.assertEqual(lines[0][:gm.GUTTER], "tempo".ljust(gm.GUTTER))
            for row in lines[1:gm.TEMPO_ROWS]:
                self.assertTrue(row.startswith(gm.INDENT),
                                "bar row does not indent to the gutter: %r"
                                % row)
            # The chart's leftmost column sits at string index GUTTER. The
            # baseline row always has a bar or a dot there (an empty oldest
            # week is a dot, not a blank), so it pins where column 0 lands.
            baseline = lines[gm.TEMPO_ROWS - 1]
            self.assertNotEqual(baseline[gm.GUTTER:gm.GUTTER + 1], " ",
                                "chart column 0 is not at the gutter: %r"
                                % baseline)

    def test_reachable_shapes_have_no_trailing_whitespace(self):
        # Every weekly a repository can reach (>=1 commit, so top>=1) renders
        # chart rows that end on a bar or a baseline dot, never on padding
        # (#166 critic nit 1). The all-zero window is unreachable from the CLI
        # -- render_tempo runs only past the >=1-commit guards -- so it is not
        # asserted here; WidthBound exercises it for width alone.
        for g in (gm.GLYPHS, gm.ASCII_GLYPHS):
            for weekly in WidthBound.WEEKLIES:
                if sum(weekly) == 0:
                    continue
                lines = gm.render_tempo(weekly, START, 0, TODAY, gm.Ink(False),
                                        g)
                for row in lines[:gm.TEMPO_ROWS]:
                    self.assertEqual(row, row.rstrip(" "),
                                     "chart row has trailing padding: %r"
                                     % row)


class QuietStretch(unittest.TestCase):
    """The tempo panel names its longest *interior* lull - the quiet the
    sparkline draws as blank columns but, before this, never counted. Interior
    only: a leading run (the window opens before the work) and a trailing run
    (the dormant tag and the streaks "current" line own that) are not named.
    """

    def quiet_line(self, weekly, clamped=0, g=None):
        lines = gm.render_tempo(weekly, START, clamped, TODAY, gm.Ink(False),
                                g or gm.GLYPHS)
        found = [ln for ln in lines if "quiet stretch" in ln]
        self.assertLessEqual(len(found), 1, "more than one quiet line: %r"
                             % found)
        return found[0].strip() if found else None

    def test_interior_lull_is_named_with_its_start_week(self):
        # busy, three empty weeks, busy: the run begins at week 2.
        line = self.quiet_line([5, 2, 0, 0, 0, 7, 3] + [1] * 19)
        when = (START + timedelta(days=7 * 2)).isoformat()
        self.assertEqual(line, "longest quiet stretch 3 weeks from %s" % when)

    def test_leading_run_is_not_named(self):
        # Empty weeks before the first commit are the window opening early,
        # not a lull. No interior column precedes them.
        self.assertIsNone(self.quiet_line([0, 0, 0, 0, 5, 2, 7] + [1] * 19))

    def test_trailing_run_is_not_named(self):
        # Empty weeks after the last commit are "quiet now" - the dormant tag
        # and the streaks current line already say so.
        self.assertIsNone(self.quiet_line([5, 2, 7, 3] + [0] * 22))

    def test_one_week_interior_gap_is_gated_out(self):
        # A lone interior empty week is ordinary cadence, not a stretch.
        self.assertIsNone(self.quiet_line([5, 0, 7] + [1] * 23))

    def test_tie_drops_the_start_date(self):
        # Two interior runs of equal longest length: no single week to point
        # at, so the length prints without a date (as the peak caption does).
        line = self.quiet_line([5, 0, 0, 7, 3, 0, 0, 9] + [1] * 18)
        self.assertEqual(line, "longest quiet stretch 2 weeks")
        self.assertNotIn("from", line)

    def test_fully_busy_repo_has_no_quiet_line(self):
        self.assertIsNone(self.quiet_line([3] * 26))

    def test_the_longest_of_several_lulls_wins(self):
        # A 2-week interior lull (weeks 1-2) and a longer 4-week one (weeks
        # 4-7): the 4-week run is named, at its own start week, not the
        # earlier run's.
        line = self.quiet_line([5, 0, 0, 6, 0, 0, 0, 0, 7] + [1] * 17)
        when = (START + timedelta(days=7 * 4)).isoformat()
        self.assertEqual(line, "longest quiet stretch 4 weeks from %s" % when)

    def test_quiet_line_stays_within_80_cells(self):
        # A long interior lull with a date, at color and ascii, both bound.
        for g in (gm.GLYPHS, gm.ASCII_GLYPHS):
            weekly = [9] + [0] * 300 + [9] + [1] * 30
            lines = gm.render_tempo(weekly, START, 0, TODAY, gm.Ink(False), g)
            for line in lines:
                self.assertLessEqual(gm.display_width(line), 80, line)
            self.assertTrue(any("quiet stretch" in ln for ln in lines))

    def test_helper_interior_predicate_over_buckets(self):
        # longest_quiet reads the drawn columns, so at size>1 an empty column
        # is >=2 empty weeks and its week count sums the spans. Here weeks 6-14
        # (three size-3 columns) are the interior lull -> 9 weeks from week 6.
        weekly = [0] + [3, 4, 5] + [0] * 12 + [6, 7] + [0] * 111
        cols_ = gm.bucket_columns(weekly, 3)
        self.assertEqual(gm.longest_quiet(cols_), (9, 6, 1))


class NegativeControls(unittest.TestCase):
    """A green suite above means these checks ran, not that they are vacuous."""

    def test_interior_predicate_is_not_vacuous(self):
        # longest_quiet must return None for leading/trailing/none and a real
        # run for an interior lull, or QuietStretch above would pass by always
        # seeing None. (#44: prove the check can see what it guards.)
        self.assertIsNone(gm.longest_quiet(icols([0, 0, 5, 3, 1])))  # leading
        self.assertIsNone(gm.longest_quiet(icols([5, 3, 1, 0, 0])))  # trailing
        self.assertIsNone(gm.longest_quiet(icols([5, 5, 5])))        # no gap
        self.assertEqual(gm.longest_quiet(icols([5, 0, 0, 5])),
                         (2, 1, 1))                                  # interior

    def test_one_week_gap_is_seen_by_the_helper_and_gated_by_the_caption(self):
        # The helper reports the 1-week interior run (so it is not blind); the
        # >=2 gate in render_tempo is what suppresses the line. Remove the gate
        # and the caption would appear - this pins where the suppression lives.
        self.assertEqual(gm.longest_quiet(icols([5, 0, 7, 1])), (1, 1, 1))

    def test_filled_cells_ignores_blanks_and_zero_glyph(self):
        self.assertEqual(filled_cells(["█", " ", ZERO, "▂"], ZERO), 2)

    def test_monotonic_detector_would_fire(self):
        bad = [3, 1, 2]
        fell = any(lo > hi for lo, hi in zip(bad, bad[1:]))
        self.assertTrue(fell)

    def test_width_detector_would_fire(self):
        self.assertGreater(gm.display_width("x" * 81), 80)

    def test_block_glyphs_are_not_in_the_ascii_ramp(self):
        self.assertFalse(BLOCKS & ASCII_RAMP)


if __name__ == "__main__":
    unittest.main()
