"""Fetch a profile README the way GitHub renders it, to show it beside the badge."""

from __future__ import annotations

import re
import urllib.error
import urllib.request

LIMIT = 600_000


def rendered(token: str, login: str) -> str:
    """GitHub's own rendering, which it has already cleaned. Empty if there's nothing sensible to show."""
    call = urllib.request.Request(f"https://api.github.com/repos/{login}/{login}/readme", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github.html", "User-Agent": "verified-activity"})
    try:
        with urllib.request.urlopen(call, timeout=15) as response:
            page = response.read(LIMIT + 1)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return ""
        raise
    return page.decode("utf-8", "replace") if len(page) <= LIMIT else ""


def without_badge(page: str, login: str, host: str) -> str:
    """Take our badge out, as the page already shows it, and keep the dark version of themed pictures."""
    badge = rf"<img\b[^<>]*//{re.escape(host)}/badge/{re.escape(login)}\.svg[^<>]*>"
    page = re.sub(rf"<a\b[^<>]*>\s*{badge}\s*</a>|{badge}", "", page, flags=re.I)
    page = re.sub(r"<(p|div)\b[^<>]*>\s*</\1>", "", page, flags=re.I)
    return re.sub(r"<source\b[^<>]*prefers-color-scheme:\s*light[^<>]*>", "", page, flags=re.I)
