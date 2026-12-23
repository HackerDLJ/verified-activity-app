"""Sign in with GitHub, used only to show people their own private report."""

from __future__ import annotations

import json
import os
import secrets
import urllib.request
from urllib.parse import urlencode

from flask import Blueprint, abort, redirect, request, session, url_for
from verified_activity.github import Client, GitHubError

bp = Blueprint("signin", __name__)


def enabled() -> bool:
    return bool(os.environ.get("GITHUB_CLIENT_ID") and os.environ.get("GITHUB_CLIENT_SECRET"))


def exchange(code: str) -> str:
    """Swap the one-time code for a token, read the username, and forget the token."""
    body = urlencode({"client_id": os.environ["GITHUB_CLIENT_ID"], "client_secret": os.environ["GITHUB_CLIENT_SECRET"],
                      "code": code}).encode()
    call = urllib.request.Request("https://github.com/login/oauth/access_token", data=body,
                                  headers={"Accept": "application/json", "User-Agent": "verified-activity"})
    with urllib.request.urlopen(call, timeout=15) as response:
        token = json.load(response).get("access_token")
    if not token:
        raise GitHubError("sign-in code was not accepted")
    return Client(token).get("user")["login"]


@bp.get("/login")
def login():
    if not enabled():
        abort(404)
    session.clear()
    session["state"] = secrets.token_urlsafe(32)
    query = urlencode({"client_id": os.environ["GITHUB_CLIENT_ID"], "state": session["state"],
                       "redirect_uri": url_for("signin.callback", _external=True, _scheme="https")})
    return redirect(f"https://github.com/login/oauth/authorize?{query}")


@bp.get("/callback")
def callback():
    expected, code = session.pop("state", ""), request.args.get("code", "")
    if not enabled() or not expected or not code or \
            not secrets.compare_digest(expected.encode(), request.args.get("state", "").encode()):
        return redirect("/")
    try:
        user = exchange(code)
    except (GitHubError, OSError, ValueError, KeyError):
        return redirect("/?signin=failed")
    session.clear()
    session["user"] = user
    return redirect("/me")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect("/")
