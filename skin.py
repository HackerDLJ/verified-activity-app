"""Restyle the cards of our own profile README for light mode.

The cards come from GitSkins with a pale light theme. Each uses a handful of colours, so a stronger theme is a matter of
swapping those. Only the cards listed here can be fetched: this is not a way to reach any other address.
"""

from __future__ import annotations

import re
import urllib.request

HOME = "https://www.gitskins.com/api/section/"
LIMIT = 600_000
LOGIN, OWNER, VERSION = "HackerDLJ", "username=hackerdlj", "v=2026-12-22b"
AVATAR = ("avatar=https%3A%2F%2Favatars.githubusercontent.com%2Fu%2F205523419%3Fu%3D"
          "d994fa618cb89b290236f8dfb5070fa4f9a545cb%26v%3D4")

# White cards with near-black text and GitHub's own greens, deep enough to stand out.
PAPER = {"f3faf4": "#ffffff", "cfe5d3": "#c5ced8", "e2efe4": "#e6eaef", "a8e2b4": "#a6ebb6", "5cc47a": "#4ac26b",
         "1f9d4c": "#1a7f37", "0d6b32": "#0a4f22", "0b1e10": "#0d1117", "557a5e": "#57606a"}
# A deep green banner with white pixels, made from the dark version, whose picture isn't turned inside out.
BANNER = {"0a140d": "url(#sk)", "1a2e1f": "#0a4f22", "112016": "#ffffff1c", "0e4429": "#2f9a50", "07592e": "#45ad63",
          "006d32": "#5fc27b", "138a3a": "#86d99b", "26a641": "#b4f1c2", "30bd4a": "#dcf9e3", "39d353": "#ffffff",
          "eef8f0": "#ffffff", "8fb09a": "#cdf3d6"}
# Our own badge on white, in the same colours.
BADGE = {"0d1117": "#ffffff", "171e27": "#eef1f4", "0e1319": "#e4e9ee", "11161d": "#eaedf1", "141a22": "#f3f5f7",
         "28313d": "#cdd5dd", "30363d": "#c5ced8", "f0f6fc": "#0d1117", "a9b3bf": "#57606a",
         "26a641": "#1f883d", "39d353": "#2da44e", "2ea043": "#1a7f37", "4ae168": "#37b35a", "d6ffe0": "#0a4f22",
         "9e6a03": "#9a6700", "d29922": "#bf8700", "bb8009": "#9a6700", "e3b341": "#bf8700", "fff3cf": "#633c01",
         "ff7b72": "#cf222e", "ffe3e0": "#82071e", "c9d1d9": "#424a53"}
SHEEN = ('<defs><linearGradient id="sk" x2="1" y2="1"><stop stop-color="#1f8f42"/><stop offset=".55" '
         'stop-color="#13702f"/><stop offset="1" stop-color="#0a4f22"/></linearGradient></defs>')

CARDS = {
    "header": ("grid-header", f"title=Developer&{AVATAR}", BANNER),
    "about": ("grid-about", "", PAPER),
    "stats": ("grid-stats", "", PAPER),
    "langs": ("grid-langs", "", PAPER),
    "streak": ("grid-streak", "", PAPER),
    "projects": ("grid-projects", "", PAPER),
    "card-0": ("grid-card", "i=0&r=100-Hacking-Tools", PAPER),
    "card-1": ("grid-card", "i=1&r=100-AI-Tools-You-Can-t-Ignore", PAPER),
    "card-2": ("grid-card", "i=2&r=LULER", PAPER),
    "card-3": ("grid-card", "i=3&r=Lonely-christmas", PAPER),
    "footer": ("grid-footer", "", BANNER),
}


def address(name: str) -> str:
    section, extra, theme = CARDS[name]
    return HOME + section + "?" + "&".join(filter(None, (OWNER, extra, f"mode={'dark' if theme is BANNER else 'light'}",
                                                          VERSION)))


def restyle(picture: str, theme: dict[str, str]) -> str:
    picture = re.sub(r"#([0-9a-fA-F]{6})\b", lambda m: theme.get(m[1].lower(), m[0]), picture)
    return re.sub(r"(<svg\b[^>]*>)", lambda m: m[1] + SHEEN, picture, count=1) if theme is BANNER else picture


def card(name: str) -> str:
    call = urllib.request.Request(address(name), headers={"User-Agent": "verified-activity"})
    with urllib.request.urlopen(call, timeout=12) as response:
        page = response.read(LIMIT + 1).decode("utf-8", "replace")
    if len(page) > LIMIT or not page.lstrip().startswith("<svg"):
        raise ValueError("not a card")
    return restyle(page, CARDS[name][2])
