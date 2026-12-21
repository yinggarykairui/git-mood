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


def render_clock_cells(ascii_mode):
    """The glyphs the clock actually paints, color stripped, for a grid with a
    cell at every intensity so each ramp step is exercised."""
    glyphs = gm.ASCII_GLYPHS if ascii_mode else gm.GLYPHS
    ink = gm.Ink(False)
    grid = [[(h + d) % 5 for h in range(24)] for d in range(7)]  # 0..4 spread
    lines = gm.render_clock(grid, ink, glyphs)
    body = "".join(lines[1:8])  # the seven day rows, past the ruler
    return body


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
        cells = body.replace("Mon", "").replace("Tue", "").replace("Wed", "")
        cells = cells.replace("Thu", "").replace("Fri", "").replace("Sat", "")
        cells = cells.replace("Sun", "")
        self.assertTrue(set(cells) <= allowed, set(cells) - allowed)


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


if __name__ == "__main__":
    unittest.main()
