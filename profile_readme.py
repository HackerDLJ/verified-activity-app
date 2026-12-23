"""Put the badge on someone's profile README, or take it off, when they press the button."""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request

START, END = "<!-- verified-activity:start -->", "<!-- verified-activity:end -->"
BLOCK = re.compile(rf"(?:\r?\n)*{re.escape(START)}.*?{re.escape(END)}(?:\r?\n)*", re.S)


class CannotEdit(Exception):
    """The README was left untouched. The message is a short reason used to pick what to tell the person."""


def badge_line(login: str, host: str) -> str:
    return f"[![Verified Activity](https://{host}/badge/{login}.svg)](https://{host}/report/{login})"


def with_badge(text: str, line: str) -> str:
    """Add the badge at the end, leaving everything else exactly as it was."""
    end = "\r\n" if "\r\n" in text else "\n"
    gap = "" if not text else end if text.endswith(("\n", "\r\n")) else end * 2
    return f"{text}{gap}{START}{end}{line}{end}{END}{end}"


def without_badge(text: str) -> str:
    end = "\r\n" if "\r\n" in text else "\n"
    return BLOCK.sub(lambda m: end if m.end() == len(text) or m.start() == 0 else end * 2, text, count=1)


def put(token: str, url: str, body: dict) -> None:
    request = urllib.request.Request(url, method="PUT", data=json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "Content-Type": "application/json", "User-Agent": "verified-activity"})
    try:
        urllib.request.urlopen(request, timeout=20).close()
    except urllib.error.HTTPError as err:
        raise CannotEdit("changed" if err.code == 409 else "refused") from err


def edit(token: str, login: str, host: str, readme: dict, add: bool) -> None:
    """Write one file: README.md in the person's own profile repository."""
    if readme.get("path") != "README.md":
        raise CannotEdit("by hand")
    if readme.get("encoding") != "base64" or (readme.get("size") and not readme.get("content")):
        raise CannotEdit("by hand")  # too large for GitHub to send, so saving would wipe it
    try:
        text = base64.b64decode(readme["content"]).decode("utf-8")
    except UnicodeDecodeError as err:
        raise CannotEdit("by hand") from err
    present = f"//{host}/badge/{login}.svg".lower()
    if (present in text.lower()) == add:
        return
    new = with_badge(text, badge_line(login, host)) if add else without_badge(text)
    if (present in new.lower()) != add:
        raise CannotEdit("by hand")  # it was pasted in by hand, so we don't guess what to remove
    put(token, f"https://api.github.com/repos/{login}/{login}/contents/README.md", {
        "message": "Add activity badge" if add else "Remove activity badge",
        "content": base64.b64encode(new.encode()).decode(), "sha": readme["sha"]})
