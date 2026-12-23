"""Draw short words and numbers as contribution-graph squares."""

from __future__ import annotations

from html import escape

from markupsafe import Markup

FONT = {
    "0": "01110 10001 10001 10001 10001 10001 01110", "1": "010 110 010 010 010 010 111",
    "2": "01110 10001 00001 00110 01000 10000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "10010 10010 10010 11111 00010 00010 00010", "5": "11111 10000 10000 11110 00001 00001 11110",
    "6": "01110 10000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00010 00100 00100 00100",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00001 01110",
    "C": "01111 10000 10000 10000 10000 10000 01111", "O": "01110 10001 10001 10001 10001 10001 01110",
    "N": "10001 11001 11001 10101 10011 10011 10001", "E": "11111 10000 10000 11110 10000 10000 11111",
    "T": "11111 00100 00100 00100 00100 00100 00100", "D": "11110 10001 10001 10001 10001 10001 11110",
    "V": "10001 10001 10001 10001 01010 01010 00100", "R": "11110 10001 10001 11110 10100 10010 10001",
    "I": "111 010 010 010 010 010 111", "F": "11111 10000 10000 11110 10000 10000 10000",
}
SHADES = {
    "green": ("#26a641", "#39d353", "#2ea043", "#4ae168"),
    "amber": ("#9e6a03", "#d29922", "#bb8009", "#e3b341"),
    "red": ("#da3633", "#f85149", "#c93c37", "#ff7b72"),
}
PAD, CELL, STEP = 2, 20, 25


def squares(text: str, colour: str = "green", label: str | None = None) -> Markup:
    """An accessible inline SVG of ``text``; unknown characters are skipped."""
    glyphs = [FONT[ch].split() for ch in text.upper() if ch in FONT]
    lines = ["0".join(glyph[row] for glyph in glyphs) for row in range(7)]
    columns = len(lines[0]) + 2 * PAD
    shades, cells = SHADES[colour], []
    for col in range(columns):
        for row in range(7):
            on = PAD <= col < columns - PAD and lines[row][col - PAD] == "1"
            fill = shades[(col * 7 + row * 5 + col * row) % 4] if on else "#161b22"
            extra = f' class="on" style="animation-delay:{col * 16}ms"' if on else ""
            cells.append(f'<rect x="{col * STEP}" y="{row * STEP}" width="{CELL}" height="{CELL}" rx="4" '
                         f'fill="{fill}"{extra}/>')
    width, height = columns * STEP - 5, 7 * STEP - 5
    return Markup(f'<svg class="squares" viewBox="0 0 {width} {height}" style="max-width:{width}px" role="img" '
                  f'aria-label="{escape(label or text)}">{"".join(cells)}</svg>')


def grid_word(text: str, colour: str = "green", label: str | None = None,
              max_step: int = 18, reserve: int = 0) -> Markup:
    """A word that field.js draws on the page's own grid. The SVG inside is the fallback without JavaScript."""
    glyphs = [FONT[ch].split() for ch in text.upper() if ch in FONT]
    rows = ",".join("0".join(glyph[row] for glyph in glyphs) for row in range(7))
    return Markup(f'<div class="word" data-rows="{rows}" data-tone="{colour}" data-max="{max_step}" '
                  f'data-reserve="{reserve}">{squares(text, colour, label)}</div>')
