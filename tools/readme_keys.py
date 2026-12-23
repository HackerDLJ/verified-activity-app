# ruff: noqa: E501
"""Draw the keyboard for a GitHub README: one picture for each key, so that each can be a link of its own.

GitHub allows no sound, script or hover there, so the keys press themselves in turn. Set side by side with no space
between them, the pictures make one board. Needs the same as keycap.py: python tools/readme_keys.py FOLDER
"""

import sys
from base64 import b64encode
from io import BytesIO
from pathlib import Path

import numpy as np
from keycap import DEEP, FINE, GRAPHITE, GREEN, ICON, ROOM, SCALE, WHITE, keycap, raised
from PIL import Image

X = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1.4 -1.4 26.8 26.8" fill="#3fb950"><path d="M18.24 2.25h3.31l-7.23 '
     '8.26 8.5 11.24h-6.65l-5.22-6.82-5.96 6.82H1.68l7.73-8.84L1.25 2.25h6.83l4.71 6.23zm-1.16 17.52h1.83L7.08 4.13H5.12z'
     '"/></svg>')
KEYS = ("github", "x", "linkedin", "instagram", "youtube", "email")
KEY, GAP, SIDE = 62, 2, 25               # a key, the space between two, and the case at either end
TALL, TOP = 98, 18                       # the whole picture, and where the keys start
# Cap, icon, then the case: its rim from top to bottom, the thin line inside that, the frame, the tray and its shade.
# On white, the tray is pale so that the hairline some screens leave between two pictures can't be seen.
THEMES = {"dark": (GRAPHITE, GREEN, "#59626e", "#363d46", "#0c0f13", "#2b3138", "#20252b", "#0a0c0f", .95),
          "light": (WHITE, DEEP, "#ffffff", "#8d99a6", "#9ba6b1", "#f3f5f7", "#d3dae1", "#a9b4bf", .42)}
TURN = 7                                 # seconds for one round of presses


def uri(picture, **options):
    held = BytesIO()
    picture.save(held, "WEBP", method=6, **options)
    return "data:image/webp;base64," + b64encode(held.getvalue()).decode()


def board(wide, line, tray):
    """The case, drawn whole in every picture so that light and shadow run on from one to the next.

    At some screen scales a picture's edge falls between two pixels and turns out half see-through. Painting the large
    parts several times over fills that in, so no line shows where two pictures meet.
    """
    def slab(grow, corner, fill, extra=""):
        x, y, w, h = 19 - grow, TOP - 6 - grow, wide - 38 + 2 * grow, KEY + 12 + 2 * grow
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{corner}" fill="{fill}" {extra}/>'
    return (slab(10.2, 27, "#000", 'opacity=".22" transform="translate(0 1.3)"') + slab(10.2, 27, "url(#r)")
            + slab(8.6, 25.6, line) + slab(8, 25, "url(#b)") * 4 + slab(0, 17, tray) * 4 + slab(0, 17, "url(#d)"))


def draw(i, icon, cap, wide, rim, foot, line, frame, base, tray, dim):
    left = 0 if i == 0 else SIDE - GAP / 2 + i * (KEY + GAP)
    right = wide if i == len(KEYS) - 1 else SIDE - GAP / 2 + (i + 1) * (KEY + GAP)
    x, start = SIDE + i * (KEY + GAP), .6 + i * .3
    at = [round(100 * (start + t) / TURN, 2) for t in (0, .05, .12, .24, .34)]
    side = (ICON + 2 * ROOM) * KEY / 62
    inset = (KEY - side) / 2
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left:g} 0 {right - left:g} {TALL}" width="{right - left:g}" height="{TALL}" preserveAspectRatio="none">
<style>.k{{transform-box:fill-box;transform-origin:50% 50%;animation:k {TURN}s infinite}}.n{{opacity:0;animation:n {TURN}s infinite}}
@keyframes k{{0%,{at[0]}%,{at[4]}%{{transform:none}}{at[1]}%,{at[2]}%{{transform:scale(.915)}}{at[3]}%{{transform:scale(1.012)}}}}
@keyframes n{{0%,{at[0]}%,{at[3]}%{{opacity:0}}{at[1]}%,{at[2]}%{{opacity:.34}}}}
@media (prefers-reduced-motion:reduce){{.k,.n{{animation:none}}}}</style>
<defs><linearGradient id="r" x2="0" y2="1"><stop stop-color="{rim}"/><stop offset="1" stop-color="{foot}"/></linearGradient>
<linearGradient id="b" x2="0" y2="1"><stop stop-color="{frame}"/><stop offset="1" stop-color="{base}"/></linearGradient>
<linearGradient id="d" x2="0" y2="1"><stop stop-opacity="{dim}"/><stop offset=".16" stop-opacity="0"/></linearGradient></defs>
{board(wide, line, tray)}
<g class="k"><image x="{x}" y="{TOP}" width="{KEY}" height="{KEY}" href="{cap}"/>
<image x="{x + inset:g}" y="{TOP + inset:g}" width="{side:g}" height="{side:g}" href="{icon}"/>
<rect class="n" x="{x + .5}" y="{TOP + .5}" width="{KEY - 1}" height="{KEY - 1}" rx="13"/></g>
</svg>
'''


def main(folder):
    from playwright.sync_api import sync_playwright
    caps = {name: uri(keycap(theme[0], shade=.62 if name == "light" else 1), quality=92) for name, theme in THEMES.items()}
    wide, side = 2 * SIDE + len(KEYS) * (KEY + GAP) - GAP, ICON + 2 * ROOM
    with sync_playwright() as p:
        page = p.chromium.launch(channel="chrome").new_page(viewport={"width": side, "height": side},
                                                            device_scale_factor=SCALE * FINE)
        for i, name in enumerate(KEYS):
            svg = X if name == "x" else Path(f"public/art/{name}.svg").read_text()
            page.set_content(f'<body style="margin:{ROOM}px">' + svg.replace("<svg", f'<svg width="{ICON}" height="{ICON}"', 1))
            shot = Image.open(BytesIO(page.screenshot(omit_background=True)))
            for mode, (_, green, *case) in THEMES.items():
                place = folder if mode == "dark" else folder / mode
                place.mkdir(parents=True, exist_ok=True)
                icon = raised(np.asarray(shot.getchannel("A"), float) / 255, green)
                (place / f"{name}.svg").write_text(draw(i, uri(icon, quality=95), caps[mode], wide, *case))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
