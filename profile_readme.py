"""Put the badge on someone's profile README, or take it off, when they press the button."""

from __future__ import annotations

import base64
import html
import json
import re
import urllib.error
import urllib.request
from typing import NamedTuple

START, END = "<!-- verified-activity:start -->", "<!-- verified-activity:end -->"
BLOCK = re.compile(rf"(?:\r?\n)*{re.escape(START)}.*?{re.escape(END)}(?:\r?\n)*", re.S)
# Text that GitHub shows as code or hides. A badge in here is an example, not a badge.
UNSEEN = re.compile(r"^(`{3,}+|~{3,}+)[^\n]*+\n.*?(?:^\1|\Z)|<!--.*?(?:-->|\Z)|(?<!`)`[^`\n]++`(?!`)", re.S | re.M)


class CannotEdit(Exception):
    """The README was left untouched. The message is a short reason used to pick what to tell the person."""


class Badge(NamedTuple):
    """Where one badge sits in the text, including the link and theme switch around it."""
    start: int
    end: int
    image: tuple[int, int]
    link: tuple[int, int] | None
    live: bool  # served by this app, rather than drawn by the Action
    picture: tuple[int, int]  # the image by itself, as Markdown or as a tag
    themed: bool  # already inside a <picture>, so it can have a version for each theme


def badge_line(login: str, host: str) -> str:
    image = f'<img src="https://{host}/badge/{login}.svg" alt="Verified Activity">'
    return f'<a href="https://{host}/report/{login}">{for_both(image, login, host)}</a>'


def for_both(image: str, login: str, host: str) -> str:
    """The badge with a version for GitHub's light mode. Anywhere else, the image itself is shown."""
    return ('<picture><source media="(prefers-color-scheme: light)" '
            f'srcset="https://{host}/light/{login}.svg">{image}</picture>')


def _addresses(login: str, host: str) -> tuple[str, str]:
    """Patterns for this person's badge from the app, and from the Action. Other people's badges don't match."""
    who, more = re.escape(login), r"""(?:\?[^\s"'<>)]*)?"""
    drawn = (rf"(?:https?://(?:raw\.githubusercontent\.com|(?:www\.)?github\.com)/{who}/|\.{{0,2}}/)?"
             rf"(?:[\w.-]+/)*verified-activity\.svg{more}")
    return rf"https?://{re.escape(host)}/badge/{who}\.svg{more}", drawn


def _visible(text: str) -> str:
    return UNSEEN.sub(lambda m: re.sub(r"[^\r\n]", " ", m[0]), text)


def find_badges(text: str, login: str, host: str) -> list[Badge]:
    """Every Verified Activity badge this person already shows, wherever it came from."""
    live, drawn = _addresses(login, host)
    seen, found = _visible(text), []
    either = f"(?P<url>(?P<live>{live})|{drawn})"
    for image, before, after in (
        (rf"""!\[[^\]\n]{{0,300}}\]\(\s*{either}(?:\s+["'][^"'\n]*["'])?\s*\)""",
         r"\[\s*$", r"""\s*\]\(\s*(?P<to>[^\s)]*)(?:\s+["'][^"'\n]*["'])?\s*\)"""),
        (rf"""<img\b[^<>]*?\ssrc\s*=\s*(?P<q>["']?){either}(?P=q)(?=[\s/>])[^<>]*>""",
         r"""<a\b[^<>]*?\shref\s*=\s*(?P<q>["'])(?P<to>[^"'<>]*)(?P=q)[^<>]*>\s*$""", r"\s*</a>"),
    ):
        for m in re.finditer(image, seen, re.I):
            start, end, link, themed = m.start(), m.end(), None, False
            near = max(0, start - 1500)
            opened = re.search(r"<picture\b[^<>]*>\s*(?:<source\b[^<>]*>\s*)*$", seen[near:start], re.I)
            if opened and (closed := re.compile(r"\s*</picture>", re.I).match(seen, end)):
                start, end, themed = near + opened.start(), closed.end(), True
            left, right = re.search(before, seen[near:start], re.I), re.compile(after, re.I).match(seen, end)
            if left and right:
                link = right.span("to") if "to" in right.groupdict() else tuple(near + i for i in left.span("to"))
                start, end = near + left.start(), right.end()
            found.append(Badge(start, end, m.span("url"), link, bool(m["live"]), m.span(), themed))
    return sorted(found)


def _cut(text: str, badge: Badge) -> str:
    """Take one badge out, along with its line if nothing else is on it."""
    start, end = badge.start, badge.end
    line, stop = text.rfind("\n", 0, start) + 1, text.find("\n", end)
    stop = len(text) if stop < 0 else stop + 1
    if not (text[line:start] + text[end:stop]).strip():
        start, end = line, stop
    return text[:start] + text[end:]


def _switch(text: str, badge: Badge, login: str, host: str) -> str:
    """Point an existing badge at the live one. Its place, size and layout stay as they were."""
    spans = [(badge.image, f"https://{host}/badge/{login}.svg")]
    if badge.link:
        spans.append((badge.link, f"https://{host}/report/{login}"))
    light = _addresses(login, host)[1].replace("activity", "activity-light")  # the Action's own light version
    spans += [(m.span(1), f"https://{host}/light/{login}.svg") for m in re.compile(
        rf"""\ssrcset\s*=\s*["']?({light})(?=["'\s>])""", re.I).finditer(text, badge.start, badge.end)]
    for (start, end), url in sorted(spans, reverse=True):
        text = text[:start] + url + text[end:]
    return text


def with_theme(text: str, login: str, host: str) -> str:
    """Give the one badge that's there a light version. Its place, size, text and link stay as they were."""
    badges = find_badges(text, login, host)
    if len(badges) != 1 or badges[0].themed:
        return text
    badge = badges[0]
    start, end = badge.picture
    image, before, after = text[start:end], "", ""
    if image.startswith("!["):  # GitHub only switches between tags, so Markdown has to become one
        words = html.escape(html.unescape(image[2:image.index("](")]))
        image = f'<img src="{text[slice(*badge.image)]}" alt="{words}">'
        if badge.link:
            start, end = badge.start, badge.end
            before, after = f'<a href="{text[slice(*badge.link)]}">', "</a>"
    return text[:start] + before + for_both(image, login, host) + after + text[end:]


def with_one_badge(text: str, login: str, host: str) -> str:
    """Make sure exactly one badge is shown, in both themes: switch the one that's there, or add one at the end."""
    badges = find_badges(text, login, host)
    if len(badges) == 1 and badges[0].live:
        return with_theme(text, login, host)
    if len(badges) > 1:  # the copy we added ourselves goes first, so the one the person placed stays put
        rest = without_badge(text)
        text, badges = (rest, found) if (found := find_badges(rest, login, host)) else (text, badges)
    if not badges:
        return with_badge(text, badge_line(login, host))
    for extra in reversed(badges[1:]):
        text = _cut(text, extra)
    return with_theme(_switch(text, badges[0], login, host), login, host)


def with_badge(text: str, line: str) -> str:
    """Add the badge at the end, leaving everything else exactly as it was."""
    end = "\r\n" if "\r\n" in text else "\n"
    gap = "" if not text else end if text.endswith(("\n", "\r\n")) else end * 2
    return f"{text}{gap}{START}{end}{line}{end}{END}{end}"


def without_badge(text: str) -> str:
    end = "\r\n" if "\r\n" in text else "\n"
    return BLOCK.sub(lambda m: end if m.end() == len(text) or m.start() == 0 else end * 2, text, count=1)


def starter(login: str, host: str) -> str:
    """The whole README for someone who has none: their username, the badge and two buttons."""
    site = f"https://{host}"
    badge = for_both(f'<img src="{site}/badge/{login}.svg" width="520" alt="Verified Activity badge">', login, host)
    return f"""<h1 align="center">{login}</h1>

{START}
<p align="center"><img src="{site}/art/top.svg" width="100%" alt=""></p>

<p align="center">
<a href="{site}/report/{login}">{badge}</a>
</p>

<p align="center">See what's behind my green squares.</p>

<p align="center">
<a href="{site}/report/{login}"><img src="{site}/art/report.svg" height="52" alt="See the full report"></a>
<a href="{site}/get"><picture><source media="(prefers-color-scheme: light)" srcset="{site}/art/get-light.svg">\
<img src="{site}/art/get.svg" height="52" alt="Get your own badge"></picture></a>
</p>

<p align="center"><img src="{site}/art/bottom.svg" width="100%" alt=""></p>
{END}
"""


def create(token: str, login: str, host: str) -> str:
    """Write the first README.md. Without a ``sha``, GitHub refuses if the file already exists."""
    put(token, f"https://api.github.com/repos/{login}/{login}/contents/README.md", {
        "message": "Create my profile README", "content": base64.b64encode(starter(login, host).encode()).decode()})
    return "created"


def put(token: str, url: str, body: dict) -> None:
    request = urllib.request.Request(url, method="PUT", data=json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "Content-Type": "application/json", "User-Agent": "verified-activity"})
    try:
        urllib.request.urlopen(request, timeout=20).close()
    except urllib.error.HTTPError as err:
        raise CannotEdit("changed" if err.code in (409, 422) else "refused") from err


def _hidden_copy(text: str, login: str, host: str) -> bool:
    """A badge written as a theme variant or a reference link, which we can spot but not safely edit."""
    live, drawn = _addresses(login, host)
    lead = r"""srcset\s*=\s*["']?|^[ \t]*\[[^\]\n]{1,300}\]:[ \t]*<?"""
    return bool(re.search(rf"(?:{lead})(?:{live}|{drawn})", _visible(text), re.I | re.M))


def edit(token: str, login: str, host: str, readme: dict, add: bool) -> str:
    """Write one file: README.md in the person's own profile repository. Returns what happened."""
    if readme.get("path") != "README.md":
        raise CannotEdit("by hand")
    if readme.get("encoding") != "base64" or (readme.get("size") and not readme.get("content")):
        raise CannotEdit("by hand")  # too large for GitHub to send, so saving would wipe it
    try:
        text = base64.b64decode(readme["content"]).decode("utf-8")
    except UnicodeDecodeError as err:
        raise CannotEdit("by hand") from err
    present, before = f"//{host}/badge/{login}.svg".lower(), find_badges(text, login, host)
    if add:
        new = with_one_badge(text, login, host)
        done = "added" if not before else "themed" if len(before) == 1 and before[0].live else "switched"
    else:
        new, done = without_badge(text), "removed"
        for badge in reversed([b for b in find_badges(new, login, host) if b.live]):
            new = _cut(new, badge)
    after = find_badges(new, login, host)
    if (present in new.lower()) != add or (add and (len(after) != 1 or _hidden_copy(new, login, host))):
        raise CannotEdit("by hand")  # written in a way we can't read for sure, so we don't guess
    if new == text:
        return "already" if add else "removed"
    put(token, f"https://api.github.com/repos/{login}/{login}/contents/README.md", {
        "message": {"added": "Add activity badge", "switched": "Keep one live activity badge",
                    "themed": "Match the activity badge to light and dark mode"}.get(
            done, "Remove activity badge"),
        "content": base64.b64encode(new.encode()).decode(), "sha": readme["sha"]})
    return done
