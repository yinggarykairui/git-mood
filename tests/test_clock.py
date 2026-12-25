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
