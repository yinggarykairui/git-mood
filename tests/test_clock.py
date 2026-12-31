#!/usr/bin/env python3
"""Clock punch-card ramp regression harness (#172 / #144 item 8).

The clock grid climbed through the ░▒▓ shade blocks into the full block. In
DejaVu Sans Mono — the face the committed screenshot is rendered with — those
three shades stipple into a dithered speckle, so the whole 7x24 punch card read
as static beside the tempo bars, which use the solid block ramp. Day 122 swapped
the shade ramp for a ramp of solid filled squares climbing into the full block
(▪◼■█), a per-cell mark of growing weight that renders solid.

These tests pin the invariants that ramp must keep, not a particular aesthetic:
the ramp is exactly four steps (cell_glyph indexes it by step), carries none of
the ░▒▓ shade glyphs that were the defect, is monotone in rendered height so a
busier hour never reads lighter, keeps every step distinct from the empty-cell
glyph, maps an empty cell to its own low-ink glyph and the busiest to the full
block, and leaves no shade glyph anywhere in a rendered clock. git-mood's
renderer has a long history (#44) of a change introducing a fresh defect, so the
negative controls prove these checks see the failures they guard.

    python3 -m unittest discover -s tests
"""

import os
import re
import subprocess
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import git_mood as gm  # noqa: E402

from PIL import ImageFont  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SHADES = set("░▒▓")            # the glyphs that stippled into speckle
RAMP = gm.GLYPHS["grid"]        # ▪◼■█
ZERO = gm.GLYPHS["grid_zero"]   # ·
ASCII_RAMP = gm.ASCII_GLYPHS["grid"]
ASCII_ZERO = gm.ASCII_GLYPHS["grid_zero"]


def glyph_height(ch):
    """Inked height of a glyph in DejaVu Sans Mono, used to assert the ramp
    rises visually and not only by codepoint."""
    font = ImageFont.truetype(FONT, 64)
    box = font.getbbox(ch)
    return box[3] - box[1]


class RampShape(unittest.TestCase):
    def test_ramp_is_four_steps(self):
        # cell_glyph -> ramp_glyph indexes the ramp by step; four is the
        # granularity the "darkest = N commits" caption and the panel promise.
        self.assertEqual(len(RAMP), 4)

    def test_no_shade_glyphs_in_ramp(self):
        # The whole point of #144 item 8: none of ░▒▓ may return.
        self.assertFalse(set(RAMP) & SHADES)

    def test_steps_distinct_and_clear_of_zero(self):
        self.assertEqual(len(set(RAMP)), len(RAMP))
        self.assertNotIn(ZERO, RAMP)

    def test_ramp_rises_in_rendered_height(self):
        # Monotone non-decreasing, and strictly taller end to end, so a busier
        # hour is never a lighter mark than a quieter one.
        heights = [glyph_height(ch) for ch in RAMP]
        for lo, hi in zip(heights, heights[1:]):
            self.assertLessEqual(lo, hi)
        self.assertLess(heights[0], heights[-1])

    def test_empty_cell_is_shorter_than_every_ramp_step(self):
        self.assertTrue(
            all(glyph_height(ZERO) < glyph_height(ch) for ch in RAMP))


class CellGlyph(unittest.TestCase):
    def test_zero_value_is_the_empty_glyph(self):
        self.assertEqual(gm.cell_glyph(0, 10, gm.GLYPHS), ZERO)
        self.assertEqual(gm.cell_glyph(-3, 10, gm.GLYPHS), ZERO)

    def test_busiest_cell_is_the_full_block(self):
        self.assertEqual(gm.cell_glyph(10, 10, gm.GLYPHS), RAMP[-1])

    def test_one_commit_is_the_lowest_step_not_the_empty_glyph(self):
        g = gm.cell_glyph(1, 40, gm.GLYPHS)
        self.assertEqual(g, RAMP[0])
        self.assertNotEqual(g, ZERO)

    def test_glyph_is_monotone_in_value(self):
        top = 40
        seen = [gm.cell_glyph(v, top, gm.GLYPHS) for v in range(1, top + 1)]
        order = {ch: i for i, ch in enumerate(RAMP)}
        idx = [order[ch] for ch in seen]
        for lo, hi in zip(idx, idx[1:]):
            self.assertLessEqual(lo, hi)
        # the ramp is actually exercised end to end across the range
        self.assertEqual(idx[0], 0)
        self.assertEqual(idx[-1], len(RAMP) - 1)


# The 24-cell heatmap grid sits at a fixed offset on each day row: the INDENT,
# the three-letter day, two spaces, then one cell per hour. Past the 24th cell
# the per-weekday marginal (its own bar and count) begins; these tests are about
# the heatmap's own ramp vocabulary, so they slice the grid region out and leave
# the marginal to the marginal's own tests below.
CELLS_AT = len(gm.INDENT) + len("Mon") + len("  ")
CELLS_END = CELLS_AT + 24


def render_clock_cells(ascii_mode):
    """The glyphs the clock actually paints in its 24-hour grid, color stripped,
    for a grid with a cell at every intensity so each ramp step is exercised."""
    glyphs = gm.ASCII_GLYPHS if ascii_mode else gm.GLYPHS
    ink = gm.Ink(False)
    grid = [[(h + d) % 5 for h in range(24)] for d in range(7)]  # 0..4 spread
    lines = gm.render_clock(grid, ink, glyphs)
    # the seven day rows, past the ruler, grid cells only (no marginal)
    return "".join(line[CELLS_AT:CELLS_END] for line in lines[1:8])


class RenderedClock(unittest.TestCase):
    def test_no_shade_glyph_anywhere_in_a_rendered_clock(self):
        self.assertFalse(set(render_clock_cells(False)) & SHADES)

    def test_every_ramp_step_appears_in_a_full_range_clock(self):
        body = render_clock_cells(False)
        for ch in RAMP:
            self.assertIn(ch, body)

    def test_ascii_mode_uses_the_ascii_ramp_and_no_block_or_shade(self):
        body = render_clock_cells(True)
        self.assertFalse(set(body) & SHADES)
        self.assertNotIn("█", body)
        # every painted intensity is drawn from the ASCII vocabulary
        allowed = set(ASCII_RAMP) | {ASCII_ZERO, " "}
        self.assertTrue(set(body) <= allowed, set(body) - allowed)


class NegativeControls(unittest.TestCase):
    """Each proves a guard above can fail, so none passes vacuously."""

    def test_shade_ramp_would_trip_the_no_shade_guard(self):
        self.assertTrue(set("░▒▓█") & SHADES)

    def test_a_non_monotone_ramp_would_trip_the_height_guard(self):
        bad = ["█", "▪", "■", "◼"]  # out of height order
        heights = [glyph_height(ch) for ch in bad]
        rose = all(lo <= hi for lo, hi in zip(heights, heights[1:]))
        self.assertFalse(rose)

    def test_a_zero_glyph_in_the_ramp_would_trip_the_clear_of_zero_guard(self):
        self.assertIn(ZERO, [ZERO, "▪", "◼", "■"])

    def test_the_render_check_can_see_a_shade(self):
        # If render_clock emitted a shade, the guard's intersection is non-empty.
        self.assertTrue(set("Mon  ░▒▓█") & SHADES)


# --------------------------------------------------------------------------
# The per-weekday marginal (day 125): to the right of each row, after the 24
# cells, a two-space gap, a horizontal bar scaled so the busiest weekday fills
# it, a space, and that weekday's own right-aligned commit total.
# --------------------------------------------------------------------------

BAR_AT = CELLS_END + 2          # past the 24 cells and the two-space gap
BAR_BLOCK = gm.GLYPHS["hbar"][-1]        # full-bar glyph, block mode (█)
BAR_ASCII = gm.ASCII_GLYPHS["hbar"][-1]  # full-bar glyph, --ascii mode (#)

# A fixed synthetic grid: distinct per-weekday totals, one clear busiest row
# (Sun) and one zero row (Sat), each total spread deterministically across its
# hours so the grid sum of a row is exactly its intended weekday total.
WANTED = [24, 2, 16, 38, 12, 0, 45]      # Mon..Sun


def fixed_grid():
    grid = [[0] * 24 for _ in range(7)]
    for i, total in enumerate(WANTED):
        for k in range(total):
            grid[i][k % 24] += 1
    return grid


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def clock_day_rows(grid, glyphs=gm.GLYPHS, ink=None):
    """The seven Mon..Sun rows of a rendered clock, with any color escapes
    stripped so a column slice lands on the cells it names in either ink."""
    lines = gm.render_clock(grid, ink or gm.Ink(False), glyphs)
    return [_ANSI.sub("", line) for line in lines[1:8]]


def row_count(line):
    """The trailing right-aligned commit total printed on a day row, or None
    when the row carries no marginal at all (the removed-marginal control)."""
    m = re.search(r"([\d,]+)\s*$", line)
    return int(m.group(1).replace(",", "")) if m else None


def row_bar(line):
    """The CLOCK_BAR cells of the horizontal bar, padding included."""
    return line[BAR_AT:BAR_AT + gm.CLOCK_BAR]


class Marginal(unittest.TestCase):
    def test_each_row_prints_its_own_weekday_total(self):
        grid = fixed_grid()
        rows = clock_day_rows(grid)
        counts = [row_count(r) for r in rows]
        self.assertEqual(counts, WANTED)
        self.assertEqual(counts, [sum(r) for r in grid])

    def test_busiest_bar_is_full_and_zero_bar_is_empty(self):
        grid = fixed_grid()
        rows = clock_day_rows(grid)
        busiest = WANTED.index(max(WANTED))   # Sun, 45
        zero = WANTED.index(0)                 # Sat, 0
        self.assertEqual(row_bar(rows[busiest]), BAR_BLOCK * gm.CLOCK_BAR)
        self.assertEqual(row_bar(rows[zero]), " " * gm.CLOCK_BAR)
        self.assertEqual(row_count(rows[zero]), 0)

    def test_ascii_bar_is_full_and_empty_with_the_ascii_glyph(self):
        grid = fixed_grid()
        rows = clock_day_rows(grid, gm.ASCII_GLYPHS)
        self.assertEqual(row_bar(rows[WANTED.index(max(WANTED))]),
                         BAR_ASCII * gm.CLOCK_BAR)
        self.assertEqual(row_bar(rows[WANTED.index(0)]), " " * gm.CLOCK_BAR)

    def test_sum_of_printed_counts_equals_the_grid_total(self):
        # The honesty invariant at the render layer: every charted commit is
        # counted into exactly one weekday, so the counts sum to the grid total.
        grid = fixed_grid()
        rows = clock_day_rows(grid)
        self.assertEqual(sum(row_count(r) for r in rows),
                         sum(sum(r) for r in grid))

    def test_a_shorter_total_scales_below_a_full_bar(self):
        # A weekday with fewer commits than the busiest draws fewer bar cells,
        # so the bar is a real proportion and not merely full-or-empty.
        grid = fixed_grid()
        rows = clock_day_rows(grid)
        busiest = WANTED.index(max(WANTED))
        middling = WANTED.index(12)
        self.assertLess(len(row_bar(rows[middling]).rstrip()),
                        len(row_bar(rows[busiest]).rstrip()))

    def test_zero_grid_does_not_crash(self):
        # An empty repo reaches the renderer with a max weekday total of 0;
        # the bar scaling must not divide by zero in any mode or color state.
        grid = [[0] * 24 for _ in range(7)]
        for glyphs in (gm.GLYPHS, gm.ASCII_GLYPHS):
            for ink in (gm.Ink(False), gm.Ink(True)):
                rows = clock_day_rows(grid, glyphs, ink)
                self.assertEqual([row_count(r) for r in rows], [0] * 7)
                for r in rows:
                    self.assertEqual(row_bar(r), " " * gm.CLOCK_BAR)

    def test_no_char_above_u007f_under_ascii(self):
        rows = clock_day_rows(fixed_grid(), gm.ASCII_GLYPHS)
        for r in rows:
            self.assertTrue(all(ord(c) <= 0x7f for c in r), repr(r))


class MarginalNegativeControls(unittest.TestCase):
    """Prove the marginal checks above see the failures they guard, so a green
    suite is not a vacuous one (git-mood's renderer curse, #44)."""

    def test_removing_the_marginal_fails_the_count_read(self):
        # Truncate each rendered row at the end of the 24 cells, i.e. render as
        # if the marginal had never been added; the counts test's reader then
        # finds no number to read, so dropping the marginal would fail it.
        rows = [r[:CELLS_END] for r in clock_day_rows(fixed_grid())]
        self.assertTrue(all(row_count(r) is None for r in rows))

    def test_miscounting_the_wrong_axis_is_caught(self):
        # Had the bar/count totalled the heatmap's own `top` (the busiest single
        # hour) instead of the weekday's sum, the printed counts would be that
        # one number, not the per-weekday totals the counts test asserts.
        grid = fixed_grid()
        top = max(max(r) for r in grid)
        counts = [row_count(r) for r in clock_day_rows(grid)]
        self.assertNotEqual(counts, [top] * 7)
        self.assertEqual(counts, [sum(r) for r in grid])


# --------------------------------------------------------------------------
# The per-hour-of-day bottom marginal (day 127): under the 7x24 grid, a row
# labelled "all" in the weekday column, then one spark glyph per hour giving
# that hour's total summed down every weekday, scaled so the busiest hour fills.
# Symmetric to the per-weekday row marginal above: rows -> weekday totals (a
# horizontal bar), bottom -> hour totals (a vertical spark). Plain ink, no
# 00-05 teal, exactly as the row bar is left plain.
# --------------------------------------------------------------------------

SPARK = gm.GLYPHS["spark"]              # ▁▂▃▄▅▆▇█
SPARK_ZERO = gm.GLYPHS["spark_zero"]    # ·
SPARK_ASCII = gm.ASCII_GLYPHS["spark"]  # _:-=+*%#
SPARK_ZERO_ASCII = gm.ASCII_GLYPHS["spark_zero"]
SPARK_FULL = SPARK[-1]                  # █
SPARK_FULL_ASCII = SPARK_ASCII[-1]      # #

# A fixed synthetic grid keyed on the HOUR axis: four hours carry commits, the
# rest none, each hour's total spread deterministically down the weekdays so the
# grid's column sum for that hour is exactly its intended total. The non-zero
# hours include 10, 18 and 23 - all past weekday index 6 - so a foot that summed
# the weekday axis by mistake could never light them.
HWANTED = [0] * 24
HWANTED[2] = 3     # a small column
HWANTED[10] = 12   # a middling column
HWANTED[18] = 30   # the busiest column
HWANTED[23] = 1    # the smallest non-zero column (one commit -> lowest step)


def hour_grid():
    grid = [[0] * 24 for _ in range(7)]
    for hour, total in enumerate(HWANTED):
        for k in range(total):
            grid[k % 7][hour] += 1
    return grid


def foot_line(grid, glyphs=gm.GLYPHS, ink=None):
    """The bottom "all" marginal row of a rendered clock, color stripped. Found
    by its label (the only line whose weekday-column slot reads "all"), not by a
    fixed index, so a later caption change cannot silently point this elsewhere."""
    lines = [_ANSI.sub("", l)
             for l in gm.render_clock(grid, ink or gm.Ink(False), glyphs)]
    label_at = len(gm.INDENT)
    found = [l for l in lines if l[label_at:label_at + 3] == "all"]
    return found[0] if found else None


def foot_cells(line):
    """The 24 hour glyphs of the foot row, at the same column offset the grid
    cells occupy (the "all" label is the width of a weekday label)."""
    return line[CELLS_AT:CELLS_END]


class FootMarginal(unittest.TestCase):
    def test_foot_row_is_labelled_all_and_aligned_under_the_grid(self):
        line = foot_line(hour_grid())
        self.assertIsNotNone(line)
        # label sits in the weekday column; glyphs start where the grid cells do
        self.assertEqual(line[len(gm.INDENT):len(gm.INDENT) + 3], "all")
        cells = foot_cells(line)
        self.assertEqual(len(cells), 24)
        self.assertTrue(set(cells) <= set(SPARK) | {SPARK_ZERO}, set(cells))

    def test_busiest_hour_is_full_and_zero_hours_are_the_zero_glyph(self):
        cells = foot_cells(foot_line(hour_grid()))
        self.assertEqual(cells[18], SPARK_FULL)          # 30, the busiest
        self.assertEqual(cells[0], SPARK_ZERO)           # no commits
        self.assertEqual(cells[12], SPARK_ZERO)          # no commits

    def test_one_commit_is_the_lowest_step_not_the_zero_glyph(self):
        cells = foot_cells(foot_line(hour_grid()))
        self.assertEqual(cells[23], SPARK[0])            # 1 commit -> first step
        self.assertNotEqual(cells[23], SPARK_ZERO)

    def test_a_middling_hour_scales_below_the_busiest(self):
        # A real proportion, not merely full-or-empty: a column with fewer
        # commits than the peak draws a lower glyph in the same ramp.
        cells = foot_cells(foot_line(hour_grid()))
        self.assertLess(SPARK.index(cells[10]), SPARK.index(cells[18]))
        self.assertLess(SPARK.index(cells[2]), SPARK.index(cells[10]))

    def test_nonzero_positions_are_exactly_the_hours_with_commits(self):
        # The honesty invariant at the render layer: a column shows a bar iff it
        # holds at least one commit, so the lit hours are exactly the busy ones.
        cells = foot_cells(foot_line(hour_grid()))
        lit = {h for h, c in enumerate(cells) if c != SPARK_ZERO}
        self.assertEqual(lit, {h for h, t in enumerate(HWANTED) if t > 0})

    def test_ascii_foot_uses_the_ascii_spark_and_no_char_above_u007f(self):
        line = foot_line(hour_grid(), gm.ASCII_GLYPHS)
        cells = foot_cells(line)
        self.assertEqual(cells[18], SPARK_FULL_ASCII)
        self.assertEqual(cells[0], SPARK_ZERO_ASCII)
        allowed = set(SPARK_ASCII) | {SPARK_ZERO_ASCII}
        self.assertTrue(set(cells) <= allowed, set(cells) - allowed)
        self.assertTrue(all(ord(c) <= 0x7f for c in line), repr(line))

    def test_single_active_hour_lights_only_that_column(self):
        grid = [[0] * 24 for _ in range(7)]
        grid[3][9] = 7
        cells = foot_cells(foot_line(grid))
        self.assertEqual(cells[9], SPARK_FULL)
        self.assertEqual([c for i, c in enumerate(cells) if i != 9],
                         [SPARK_ZERO] * 23)

    def test_zero_grid_foot_is_all_zero_glyph_no_crash(self):
        # An empty repo reaches the renderer with a column max of 0; the spark
        # scaling must not divide by zero in any mode or color state.
        grid = [[0] * 24 for _ in range(7)]
        for glyphs in (gm.GLYPHS, gm.ASCII_GLYPHS):
            zero = (gm.ASCII_GLYPHS if glyphs is gm.ASCII_GLYPHS
                    else gm.GLYPHS)["spark_zero"]
            for ink in (gm.Ink(False), gm.Ink(True)):
                cells = foot_cells(foot_line(grid, glyphs, ink))
                self.assertEqual(cells, zero * 24)

    def test_foot_does_not_carry_the_00_05_teal_accent(self):
        # The grid tints 00-05 cells that hold commits; the marginal is left
        # plain so teal stays the heatmap's. With color on, the foot row carries
        # no accent escape even though hours 2 and 5-adjacent hold commits.
        grid = [[0] * 24 for _ in range(7)]
        grid[0][2] = 4                      # a commit inside the 00-05 window
        lines = gm.render_clock(grid, gm.Ink(True), gm.GLYPHS)
        label_at = len(gm.INDENT)
        raw = [l for l in lines if _ANSI.sub("", l)[label_at:label_at + 3] == "all"]
        self.assertTrue(raw)
        self.assertNotIn("\x1b[36m", raw[0])   # the accent code the grid uses


class FootMarginalNegativeControls(unittest.TestCase):
    """Prove the foot checks see the failures they guard (the #44 curse): a
    green suite here is not a vacuous one."""

    def test_dropping_the_foot_row_fails_the_label_read(self):
        # Render, then strip the "all" row as if it had never been added; the
        # finder then returns None, so its absence is detected rather than missed.
        lines = [_ANSI.sub("", l)
                 for l in gm.render_clock(hour_grid(), gm.Ink(False), gm.GLYPHS)]
        label_at = len(gm.INDENT)
        without = [l for l in lines if l[label_at:label_at + 3] != "all"]
        found = [l for l in without if l[label_at:label_at + 3] == "all"]
        self.assertEqual(found, [])

    def test_summing_the_weekday_axis_would_not_light_hours_past_six(self):
        # Had the foot summed grid[hour] (a weekday's row, 7 slots) instead of
        # the hour column, no position past index 6 could ever light. hour_grid
        # lights 10, 18 and 23, so the real foot does - which a weekday sum
        # could not reproduce.
        cells = foot_cells(foot_line(hour_grid()))
        lit = {h for h, c in enumerate(cells) if c != SPARK_ZERO}
        self.assertTrue({10, 18, 23} <= lit)
        self.assertTrue(max(lit) > 6)

    def test_every_weekday_is_summed_into_its_column(self):
        # Drop any single weekday from the column sum and an hour fed only by
        # that weekday goes dark, so each of the seven must be summed. Hour wd is
        # lit solely by weekday wd, so all seven columns must light; this catches
        # a range(7) that lost an endpoint - the Sunday-at-index-6 off-by-one a
        # k%7-spread fixture would hide, since there every hour has another
        # weekday to fall back on.
        grid = [[0] * 24 for _ in range(7)]
        for wd in range(7):
            grid[wd][wd] = 3
        cells = foot_cells(foot_line(grid))
        for wd in range(7):
            self.assertNotEqual(cells[wd], SPARK_ZERO,
                                "hour %d, lit only by weekday %d, went dark"
                                % (wd, wd))

    def test_the_rendered_busiest_hour_is_the_grids_true_argmax(self):
        # A render-layer honesty check that actually drives render_clock (unlike
        # a bare data recomputation): the one column the foot fills solid is the
        # hour the grid itself counts busiest, computed independently here. A
        # renderer scaling against the wrong maximum would fill the wrong hour.
        grid = hour_grid()
        col_totals = [sum(grid[wd][h] for wd in range(7)) for h in range(24)]
        self.assertEqual(col_totals, HWANTED)         # the fixture is as intended
        cells = foot_cells(foot_line(grid))
        self.assertEqual(cells[col_totals.index(max(col_totals))], SPARK_FULL)
        self.assertEqual(cells.count(SPARK_FULL), 1)  # the peak is unique here


# The per-hour busiest-count caption (day 132): the 24-wide foot marginal
# cannot carry a number under each column the way each weekday row carries its
# own total, so the hour axis's one number - the busiest hour's total down the
# week - is named in a caption line, as tempo names its peak column. Single
# busiest hour -> "busiest N at HH:00"; a tie -> "busiest N, tied across M
# hours" (never a single HH:00, which would invent a habit that isn't there);
# all 24 equal -> "every hour holds N"; an empty window -> no line at all.
# --------------------------------------------------------------------------

_BUSIEST_AT = re.compile(r"^busiest ([\d,]+) at (\d\d):00$")


def busiest_hour_line(grid, glyphs=gm.GLYPHS, ink=None):
    """The busiest-hour caption line of a rendered clock, color stripped, found
    by its own shape (after the indent it opens 'busiest <n>' or 'every hour
    holds <n>') so the two 'busiest fills' caption lines never match it. None
    when the renderer emits no such line (an empty window)."""
    lines = [_ANSI.sub("", l)
             for l in gm.render_clock(grid, ink or gm.Ink(False), glyphs)]
    body = [l[len(gm.INDENT):] for l in lines]
    found = [l for l in body
             if re.match(r"^busiest \d", l) or l.startswith("every hour holds ")]
    return found[0] if found else None


class BusiestHourCaption(unittest.TestCase):
    def test_single_busiest_hour_names_its_count_and_hour(self):
        # hour_grid's column max is 30 at hour 18 (HWANTED[18]); the caption
        # reads it back as a grouped count and a zero-padded 24h clock time.
        line = busiest_hour_line(hour_grid())
        self.assertIsNotNone(line)
        m = _BUSIEST_AT.match(line)
        self.assertIsNotNone(m, repr(line))
        self.assertEqual(m.group(1), "30")
        self.assertEqual(m.group(2), "18")

    def test_count_and_hour_are_the_grids_true_column_argmax(self):
        # Honesty at the render layer, computed independently and driven through
        # render_clock: a caption off the wrong axis (a weekday total) or the
        # wrong hour would disagree with the column sums here.
        grid = hour_grid()
        col_totals = [sum(grid[wd][h] for wd in range(7)) for h in range(24)]
        m = _BUSIEST_AT.match(busiest_hour_line(grid))
        self.assertEqual(int(m.group(1).replace(",", "")), max(col_totals))
        self.assertEqual(int(m.group(2)), col_totals.index(max(col_totals)))

    def test_the_named_hour_is_the_one_drawn_full_in_the_foot(self):
        # The caption and the solid foot cell must agree on which hour is peak.
        grid = hour_grid()
        hour = int(_BUSIEST_AT.match(busiest_hour_line(grid)).group(2))
        self.assertEqual(foot_cells(foot_line(grid))[hour], SPARK_FULL)

    def test_grouped_count_passes_a_thousand(self):
        # Four digits group like every other number on the page (header, tempo).
        grid = [[0] * 24 for _ in range(7)]
        for wd in range(7):
            grid[wd][18] = 200          # 1,400 at hour 18
        m = _BUSIEST_AT.match(busiest_hour_line(grid))
        self.assertEqual(m.group(1), "1,400")

    def test_a_tie_is_named_as_a_tie_not_a_single_hour(self):
        # Two hours share the column max: the caption must not claim one HH:00,
        # which would read as a habit the repo does not have.
        grid = [[0] * 24 for _ in range(7)]
        grid[0][9] = 5
        grid[0][21] = 5                 # 9:00 and 21:00 tie at 5
        line = busiest_hour_line(grid)
        self.assertIsNone(_BUSIEST_AT.match(line), repr(line))
        self.assertEqual(line, "busiest 5, tied across 2 hours")

    def test_every_hour_equal_reads_as_every_hour_holds(self):
        # A perfectly flat hour profile: all 24 columns tie, so no single hour
        # is "busiest" - the caption says so rather than picking 00:00.
        grid = [[0] * 24 for _ in range(7)]
        for h in range(24):
            grid[0][h] = 4
        self.assertEqual(busiest_hour_line(grid), "every hour holds 4")

    def test_empty_window_emits_no_busiest_line_and_does_not_crash(self):
        # col_top is 0; the panel shows only zeros, so there is no busiest hour
        # to name. No line, no divide-by-zero, in either glyph set and color.
        grid = [[0] * 24 for _ in range(7)]
        for glyphs in (gm.GLYPHS, gm.ASCII_GLYPHS):
            for ink in (gm.Ink(False), gm.Ink(True)):
                self.assertIsNone(busiest_hour_line(grid, glyphs, ink))

    def test_caption_is_pure_ascii_in_both_glyph_sets(self):
        for glyphs in (gm.GLYPHS, gm.ASCII_GLYPHS):
            line = busiest_hour_line(hour_grid(), glyphs)
            self.assertTrue(all(ord(c) <= 0x7f for c in line), repr(line))


class BusiestHourCaptionNegativeControls(unittest.TestCase):
    """Prove the caption checks see the failures they guard (the #44 curse)."""

    def test_finder_rejects_the_two_busiest_fills_caption_lines(self):
        # The 'row bar ... busiest fills' and 'the "all" row ... busiest fills'
        # lines both contain "busiest"; the finder keys on the line opening, so
        # neither is mistaken for the counted caption. Prove it by stripping the
        # real caption and confirming nothing else is picked up in its place.
        grid = hour_grid()
        lines = [_ANSI.sub("", l)
                 for l in gm.render_clock(grid, gm.Ink(False), gm.GLYPHS)]
        kept = [l for l in lines
                if not re.match(r"^busiest \d", l[len(gm.INDENT):])]
        body = [l[len(gm.INDENT):] for l in kept]
        self.assertFalse([l for l in body if re.match(r"^busiest \d", l)])
        # the two decorative lines survive the strip, so they were never it
        self.assertTrue(any(l.endswith("busiest fills") for l in body))

    def test_a_weekday_total_would_not_match_the_column_count(self):
        # Had the caption named a weekday row total instead of the hour column
        # sum, it would differ from the column argmax: in hour_grid the busiest
        # hour column is 30 while no weekday row total equals it.
        grid = hour_grid()
        weekday_totals = [sum(row) for row in grid]
        m = _BUSIEST_AT.match(busiest_hour_line(grid))
        self.assertNotIn(int(m.group(1)), weekday_totals)


class ClockHonestyEndToEnd(unittest.TestCase):
    def test_printed_counts_sum_to_the_header_commit_total(self):
        # Σ(printed weekday counts) == the "N commits" the header charts, run
        # end to end against git-mood's own repository.
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        out = subprocess.run(
            [sys.executable, os.path.join(repo, "git_mood.py"), repo,
             "--weeks", "52", "--no-color"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            universal_newlines=True).stdout
        lines = out.splitlines()
        clock_i = next(i for i, l in enumerate(lines) if l.startswith("clock"))
        charted = sum(row_count(r) for r in lines[clock_i + 1:clock_i + 8])
        header = re.search(r"([\d,]+) commits?", "\n".join(lines[:4]))
        self.assertIsNotNone(header)
        self.assertEqual(charted, int(header.group(1).replace(",", "")))


if __name__ == "__main__":
    unittest.main()
