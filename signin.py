"""Sign in with GitHub, used only to show people their own private report."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import urllib.request
from urllib.parse import urlencode

from flask import Blueprint, abort, redirect, request, session, url_for
from verified_activity.github import Client, GitHubError

bp = Blueprint("signin", __name__)
log = logging.getLogger("verified-activity")


def enabled() -> bool:
    return bool(os.environ.get("GITHUB_CLIENT_ID") and os.environ.get("GITHUB_CLIENT_SECRET"))


def cancel(token: str) -> None:
    """Ask GitHub to revoke the token. Best effort: it is never stored either way."""
    client_id = os.environ["GITHUB_CLIENT_ID"]
    basic = base64.b64encode(f"{client_id}:{os.environ['GITHUB_CLIENT_SECRET']}".encode()).decode()
    call = urllib.request.Request(f"https://api.github.com/applications/{client_id}/token", method="DELETE",
                                  data=json.dumps({"access_token": token}).encode(),
                                  headers={"Authorization": f"Basic {basic}", "Accept": "application/vnd.github+json",
                                           "Content-Type": "application/json", "User-Agent": "verified-activity"})
    try:
        urllib.request.urlopen(call, timeout=10).close()
    except OSError as err:
        log.warning("token was not revoked: %s", type(err).__name__)


def exchange(code: str, verifier: str) -> str:
    """Swap the one-time code for a token, read the username, and cancel the token."""
    body = urlencode({"client_id": os.environ["GITHUB_CLIENT_ID"], "client_secret": os.environ["GITHUB_CLIENT_SECRET"],
                      "code": code, "code_verifier": verifier}).encode()
    call = urllib.request.Request("https://github.com/login/oauth/access_token", data=body,
                                  headers={"Accept": "application/json", "User-Agent": "verified-activity"})
    with urllib.request.urlopen(call, timeout=15) as response:
        token = json.load(response).get("access_token")
    if not token:
        raise GitHubError("sign-in code was not accepted")
    try:
        return Client(token).get("user")["login"]
    finally:
        cancel(token)


@bp.get("/login")
def login():
    if not enabled():
        abort(404)
    # Whoever is signed in stays signed in until the new sign-in works, so cancelling changes nothing.
    session["state"], session["verifier"] = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(session["verifier"].encode()).digest()).rstrip(b"=").decode()
    query = {"client_id": os.environ["GITHUB_CLIENT_ID"], "state": session["state"],
             "code_challenge": challenge, "code_challenge_method": "S256",
             "redirect_uri": url_for("signin.callback", _external=True, _scheme="https")}
    if "choose" in request.args:
        query["prompt"] = "select_account"  # GitHub shows its account picker, even with one account signed in
    return redirect(f"https://github.com/login/oauth/authorize?{urlencode(query)}")


@bp.get("/callback")
def callback():
    expected, verifier = session.pop("state", ""), session.pop("verifier", "")
    code = request.args.get("code", "")
    if not enabled() or not expected or not code or \
            not secrets.compare_digest(expected.encode(), request.args.get("state", "").encode()):
        return redirect("/")
    try:
        user = exchange(code, verifier)
    except (GitHubError, OSError, ValueError, KeyError):
        return redirect("/?signin=failed")
    session.clear()
    session["user"], session["form"] = user, secrets.token_urlsafe(24)
    return redirect("/me")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect("/")
