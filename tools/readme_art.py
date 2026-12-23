"""Draws the pictures in the README the app can create, and the icons in the dock on the home page.

Run it again after changing a colour or a word.
"""
from math import sin
from pathlib import Path

OUT = Path(__file__).parent.parent / "public" / "art"
STEP, COLUMNS, ROWS = 12, 70, 6
GREENS = ("#0e4429", "#006d32", "#26a641", "#39d353")
BRIGHT = ("#26a641", "#39d353", "#2ea043", "#4ae168")
# Plain everyday pictures of our own rather than any company's logo.
ICONS = {
    "branch": "XXX...XXX XXX...XXX .X.....X. .X.....X. .XX..XXX. .XXXXX... .X....... XXX...... XXX......",
    "work": "..XXXXX.. ..X...X.. XXXXXXXXX XXXXXXXXX XXX...XXX XXXXXXXXX XXXXXXXXX XXXXXXXXX",
    "camera": "...XXX... XXXXXXXXX XXX...XXX XX..X..XX XX.XXX.XX XX..X..XX XXX...XXX XXXXXXXXX",
    "play": "XX...... XXXX.... XXXXXX.. XXXXXXXX XXXXXX.. XXXX.... XX......",
}


def grain(a: int, b: int) -> float:
    n = sin(a * 127.1 + b * 311.7) * 43758.5453
    return n - int(n // 1)


def wave(top: bool) -> str:
    """A band of squares, the same on both sides of the middle, that breathes slowly."""
    columns = []
    for column in range(COLUMNS):
        along = min(column, COLUMNS - 1 - column)
        depth = ROWS * (.72 + .28 * sin(along / 3.1) + .14 * sin(along / 1.3))
        cells = ""
        for row in range(ROWS):
            near, speck = 1 - row / max(depth, .1), grain(row + 1, along + 1)
            if near <= 0 or speck > .82 * near ** .5:
                continue
            y = (row if top else ROWS - 1 - row) * STEP
            green = GREENS[min(3, int((near * .6 + speck * .5) * 3.6))]
            cells += (f'<rect x="{column * STEP}" y="{y}" width="9.6" height="9.6" rx="2" fill="{green}" '
                      f'fill-opacity="{.35 + near * .6:.2f}"/>')
        if cells:
            columns.append(f'<g style="animation-delay:-{along * .28:.2f}s">{cells}</g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{COLUMNS * STEP}" height="{ROWS * STEP}" '
            f'viewBox="0 0 {COLUMNS * STEP} {ROWS * STEP}"><style>g{{animation:b 7s ease-in-out infinite}}'
            '@keyframes b{50%{opacity:.35}}@media(prefers-reduced-motion:reduce){g{animation:none}}</style>'
            f'{"".join(columns)}</svg>\n')


def button(text: str, width: int, solid: bool) -> str:
    fill, line, ink = ("#238636", "#2ea043", "#ffffff") if solid else ("#161b22", "#30363d", "#e6edf3")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width + 8}" height="52" '
            f'viewBox="-4 -4 {width + 8} 52" role="img" aria-label="{text}">'
            f'<rect x=".5" y=".5" width="{width - 1}" height="43" rx="8" fill="{fill}" '
            f'stroke="{line}"/><text x="{width / 2}" y="27.5" text-anchor="middle" fill="{ink}" font-size="16" '
            'font-weight="600" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif">'
            f'{text}</text></svg>\n')


def icon(name: str) -> str:
    rows = ICONS[name].split()
    left, top = (9 - len(rows[0])) / 2, (9 - len(rows)) / 2
    cells = "".join(f'<rect x="{(left + x) * 10 + .6:g}" y="{(top + y) * 10 + .6:g}" width="8.8" height="8.8" rx="2" '
                    f'fill="{BRIGHT[(x * 7 + y * 5 + x * y) % 4]}"/>'
                    for y, row in enumerate(rows) for x, cell in enumerate(row) if cell == "X")
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="90" height="90" viewBox="0 0 90 90">{cells}</svg>\n'


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, art in {"top": wave(True), "bottom": wave(False), "report": button("See the full report", 192, True),
                      "get": button("Get your own badge", 192, False)}.items():
        (OUT / f"{name}.svg").write_text(art)
    for name in ICONS:
        (OUT / f"{name}.svg").write_text(icon(name))
