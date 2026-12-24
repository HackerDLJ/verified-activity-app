"""Verified Activity: the GitHub App web service."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import lru_cache
from urllib.parse import urlencode

from flask import Flask, Response, abort, redirect, render_template, request, session, url_for
from markupsafe import Markup
from verified_activity.analysis import Report
from verified_activity.github import GitHubError
from verified_activity.render import badge_svg

import readme_page
import signin
import skin
from github_app import GitHubApp, NotInstalled, NotShared, key_fingerprint
from profile_readme import CannotEdit, starter
from squares import grid_word

app = Flask(__name__, static_folder="public", static_url_path="")
# Sessions only hold a username. The key is derived so there is one less secret to set up.
_seed = os.environ.get("GITHUB_CLIENT_SECRET", "")
app.secret_key = hashlib.sha256(b"session:" + _seed.encode()).digest() if _seed else secrets.token_bytes(32)
app.config.update(SESSION_COOKIE_NAME="__Host-va", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True,
                  SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                  MAX_CONTENT_LENGTH=2_000_000)
app.register_blueprint(signin.bp)
log = logging.getLogger("verified-activity")
logging.basicConfig(level=logging.INFO)

USERNAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
# GitHub keeps its own copy of a badge for five minutes and may go on using it if we're slow or down. Vercel answers
# from its copy straight away and works out the new score behind the scenes, so nobody waits for it.
BADGE = "public, max-age=300, stale-while-revalidate=3600, stale-if-error=86400"
BADGE_CDN = "public, s-maxage=300, stale-while-revalidate=86400"
PATIENCE = 4  # seconds a badge may take before we send a placeholder instead of leaving a broken picture
REPORT = "public, max-age=0, s-maxage=300"
BRIEF = "public, max-age=0, s-maxage=60"
WAIT = "public, max-age=0, s-maxage=5"
PRIVATE = "private, no-store"
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "style-src-attr 'unsafe-inline'; img-src 'self'; frame-src 'self'; form-action 'self'; "
                               "base-uri 'none'; frame-ancestors 'none'",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}
recent: dict[tuple[str, str], tuple[float, tuple]] = {}  # public results only, for a minute or two
last_good: dict[tuple[str, str], tuple[float, Report]] = {}  # keeps a badge up while GitHub is briefly down
SAID = {
    "added": "Your badge is on your profile. Your score and report are now public.",
    "created": "Your profile README is live, with your badge in it. Your score and report are now public.",
    "has readme": "You already have a profile README, so we left it exactly as it is.",
    "missing": "You don't have a profile repository yet. Create it first, then come back here.",
    "private": "Your profile repository is private. Make it public on GitHub, then try again.",
    "switched": "Done. Your profile now shows one live badge, in the same place. Your score and report are public.",
    "themed": "Done. Your badge now matches GitHub's light and dark mode, in the same place.",
    "already": "Your badge is already on your profile, so nothing was added.",
    "removed": "Your badge is off your profile. Your report is private again within a few minutes.",
    "no access": "The app can't reach your profile repository. Allow it in the app's settings, then try again.",
    "no readme": "You don't have a profile README yet.",
    "changed": "Your README changed while we were saving, so nothing was edited. Please try again.",
    "by hand": "We couldn't edit your README safely, so we left it alone. Please change it by hand.",
    "refused": "GitHub didn't accept the change, so nothing was edited. Please try again or do it by hand.",
}
visits: dict[str, list[float]] = {}
workers = ThreadPoolExecutor(8)


@lru_cache(maxsize=1)
def service() -> GitHubApp:
    return GitHubApp(os.environ["GITHUB_APP_ID"], os.environ["GITHUB_PRIVATE_KEY"], os.environ.get("EXCLUDE_REPOS", ""))


@app.context_processor
def links():
    slug = os.environ.get("GITHUB_APP_SLUG")
    install_url = f"https://github.com/apps/{slug}/installations/new" if slug else None
    return {"grid_word": grid_word, "install_url": install_url, "can_sign_in": signin.enabled(),
            "base": request.url_root.replace("http://", "https://", 1).rstrip("/")}


@app.after_request
def harden(response: Response) -> Response:
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    return response


@app.before_request
def slow_down():
    """Limit how fast one address can look people up. Badges are left out, as GitHub's image proxy shares addresses."""
    if request.endpoint not in ("report_page", "badge_page", "readme", "me", "share",
                                "signin.login", "signin.callback"):
        return None
    now, address = time.monotonic(), request.headers.get("X-Real-IP", request.remote_addr or "")
    if len(visits) > 5000:
        visits.clear()
    hits = visits[address] = [t for t in visits.get(address, []) if now - t < 60]
    if len(hits) >= 30:
        return problem("Too many requests", "Please wait a minute and try again.", 429)
    hits.append(now)
    return None


def problem(title: str, text: str, status: int):
    return render_template("error.html", title=title, text=text), status, {"Cache-Control": "no-store"}


@app.errorhandler(404)
def missing(_):
    return problem("Page not found", "That address doesn't lead anywhere.", 404)


@app.errorhandler(500)
def broken(_):
    return problem("Something went wrong", "Try again in a minute.", 500)


def public_lookup(user: str, host: str) -> tuple[str, Report | None, str]:
    """A short memory in front of ``lookup``, so repeat visits can't be used to hammer GitHub."""
    key, now = (user.lower(), host), time.monotonic()
    if key in recent and recent[key][0] > now:
        return recent[key][1]
    if len(recent) > 1000:
        recent.clear()
    result = lookup(user, host)
    recent[key] = (now + (120 if result[2] == "ok" else 30), result)
    return result


def lookup(user: str, host: str | None) -> tuple[str, Report | None, str]:
    """Without a host, this is the owner looking at their own result."""
    public = host is not None
    if not USERNAME.fullmatch(user):
        return user, None, "not found"
    try:
        login, report = service().check(user, host)
        return login, report, "ok"
    except NotShared:
        return user, None, "private"
    except NotInstalled:
        # In public, look the same as "private" so nobody can tell who has installed the app.
        return user, None, "private" if public else "not installed"
    except (GitHubError, KeyError, ValueError, OSError) as err:
        log.error("check failed: %s", type(err).__name__)
        return user, None, "unavailable"


@app.get("/")
def home():
    viewer = session.get("user")
    response = app.make_response(render_template("home.html", viewer=viewer,
                                                 signin_failed=request.args.get("signin") == "failed"))
    if viewer:
        response.headers["Cache-Control"] = PRIVATE
    return response


@app.get("/badge/<user>.svg")
@app.get("/live/<user>.svg", endpoint="live")  # for our own pages, so browsers don't mix the picture up with the page
def badge(user: str):
    if request.query_string and USERNAME.fullmatch(user):
        return redirect(url_for(request.endpoint, user=user), 301)  # extra parameters would only dodge the cache
    return drawn(user)


@app.get("/light/<user>.svg")
def light_badge(user: str):
    """The same badge for GitHub's light mode."""
    if request.query_string and USERNAME.fullmatch(user):
        return redirect(url_for("light_badge", user=user), 301)
    return drawn(user, skin.BADGE)


def drawn(user: str, theme: dict | None = None):
    try:
        _, report, state = workers.submit(public_lookup, user, request.host).result(PATIENCE)
    except TimeoutError:
        report, state = None, "updating"  # the check carries on, so the next request finds it ready
    key, now = (user.lower(), request.host), time.monotonic()
    if state == "ok":
        if len(last_good) > 1000:
            last_good.clear()
        last_good[key] = now + 3600, report
    elif state in ("unavailable", "updating") and last_good.get(key, (0, None))[0] > now:
        report = last_good[key][1]
    else:
        last_good.pop(key, None)
    # Image proxies hide non-200 responses, so problems are shown inside the badge.
    picture = badge_svg(report or Report(None, state, 0))
    response = Response(skin.restyle(picture, theme) if theme else picture, mimetype="image/svg+xml")
    response.headers["Cache-Control"] = BADGE if state == "ok" else WAIT if state == "updating" else BRIEF
    if state == "ok":
        response.headers["Vercel-CDN-Cache-Control"] = BADGE_CDN
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return response


@app.get("/skin/<name>.svg")
def light_card(name: str):
    """The cards of our own profile README, in stronger colours for light mode. Nothing else can be asked for."""
    if name == "badge":
        return redirect(url_for("light_badge", user=skin.LOGIN), 301)
    if name not in skin.CARDS:
        abort(404)
    try:
        response = Response(skin.card(name), mimetype="image/svg+xml")
    except (OSError, ValueError) as err:
        log.warning("card failed: %s", type(err).__name__)
        response = redirect(skin.address(name))         # the plain card is better than none
        response.headers["Cache-Control"] = "public, max-age=60"
        return response
    response.headers["Cache-Control"] = "public, max-age=1800, stale-while-revalidate=86400, stale-if-error=86400"
    response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=1800, stale-while-revalidate=86400"
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return response


@app.get("/preview.svg")
def preview():
    """What a badge looks like. It says so, and it carries nobody's name."""
    response = Response(badge_svg(Report(100, "preview", 0)), mimetype="image/svg+xml")
    response.headers["Cache-Control"] = "public, max-age=3600, s-maxage=86400"
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    return response


@app.get("/badge/<user>")
def badge_page(user: str):
    """Where vercel.json sends people who open the image itself."""
    if not USERNAME.fullmatch(user):
        return missing(None)
    if request.query_string:
        return redirect(url_for("badge_page", user=user), 301)
    found, cache = True, BRIEF
    try:
        user, cache = service().person(user, request.host), REPORT
    except (NotInstalled, NotShared):
        found = False  # the same page for both, so nobody can tell who has the app but keeps it private
    except (GitHubError, KeyError, ValueError, OSError):
        pass  # GitHub is down, so let the badge speak for itself
    response = app.make_response((render_template("badge.html", user=user, found=found),
                                  200 if found else 404))
    response.headers["Cache-Control"] = cache
    return response


@app.get("/get")
def get_badge():
    """Where the button in people's READMEs leads."""
    return render_template("badge.html", user=None, found=False), 200, {"Cache-Control": REPORT}


@app.get("/readme/<user>")
@app.get("/readme/<user>/full", defaults={"full": True})
def readme(user: str, full: bool = False):
    """Someone's README for the frame on our pages. Scripts can't run in it, and it only loads GitHub's own images."""
    if not USERNAME.fullmatch(user):
        return missing(None)
    if request.query_string:
        return redirect(request.path, 301)
    page, status, cache = "", 404, BRIEF
    try:
        user, page = service().readme(user, request.host, full)
        status, cache = 200, REPORT
    except (GitHubError, NotInstalled, NotShared, KeyError, ValueError, OSError):
        pass
    response = app.make_response((render_template("readme.html", user=user, page=page), status))
    response.headers["Cache-Control"] = cache
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'self'; img-src 'self' https://*.githubusercontent.com https://github.com; "
        "base-uri https://github.com; form-action 'none'; frame-ancestors 'self'; "
        "sandbox allow-same-origin allow-popups allow-popups-to-escape-sandbox")
    return response


@app.get("/report")
def find_report():
    """Where the username form on the home page lands."""
    user = request.args.get("user", "").strip().removeprefix("@")
    if not USERNAME.fullmatch(user):
        return render_template("home.html", entered=user[:60], problem="That doesn't look like a GitHub username."), 400
    return redirect(url_for("report_page", user=user))


@app.get("/report/<user>")
def report_page(user: str):
    if request.query_string and USERNAME.fullmatch(user):
        return redirect(url_for("report_page", user=user), 301)
    login, report, state = public_lookup(user, request.host)
    status = {"ok": 200, "unavailable": 503}.get(state, 404)
    response = app.make_response((render_template("report.html", user=login, report=report, state=state), status))
    response.headers["Cache-Control"] = REPORT if state == "ok" else BRIEF
    return response


@app.get("/me")
def me():
    """The signed-in person's own report. Never cached, never visible to anyone else."""
    user = session.get("user")
    if not user:
        return redirect("/login" if signin.enabled() else "/")
    login, report, state = lookup(user, None)
    sharing = {}
    if state == "ok":
        try:
            sharing = service().sharing(login, request.host)
        except (GitHubError, NotInstalled, KeyError, OSError):
            pass
    if sharing and not sharing["has_readme"]:
        new = starter(login, request.host)
        sharing["draft"] = Markup(readme_page.dark(new).replace(f"/badge/{login}.svg", "/preview.svg"))
        sharing["editor_url"] = f"https://github.com/{login}/{login}/new/main?" + urlencode(
            {"filename": "README.md", "value": new})
    response = app.make_response(render_template("report.html", user=login, report=report, state=state,
                                                 owner=True, form=session.get("form", ""),
                                                 said=SAID.get(session.pop("said", "")), **sharing))
    response.headers["Cache-Control"] = PRIVATE
    return response


@app.post("/share")
def share():
    """The signed-in person pressed the button to add or remove their own badge."""
    user, form = session.get("user"), session.get("form", "")
    if not user or not form or not hmac.compare_digest(form.encode(), request.form.get("form", "").encode()):
        return problem("Please sign in again", "Nothing was changed.", 403)
    do = request.form.get("do")
    try:
        session["said"] = service().share(user, request.host, do if do in ("add", "create") else "remove")
    except CannotEdit as err:
        session["said"] = str(err)
    except (GitHubError, NotInstalled, KeyError, ValueError, OSError) as err:
        log.error("share failed: %s", type(err).__name__)
        session["said"] = "refused"
    recent.clear()
    last_good.clear()
    return redirect("/me", 303)


@app.get("/installed")
def installed():
    # GitHub adds an installation_id here. It can be faked, so it is ignored.
    return render_template("installed.html")


@app.get("/privacy")
def privacy():
    return render_template("privacy.html")


@app.get("/terms")
def terms():
    return render_template("terms.html")


@app.get("/support")
def support():
    return render_template("support.html")


@app.get("/health")
def health():
    ready = all(os.environ.get(k) for k in ("GITHUB_APP_ID", "GITHUB_PRIVATE_KEY", "GITHUB_WEBHOOK_SECRET"))
    if not ready:
        return {"status": "not configured"}, 503
    try:  # shows which key is in use, so an old one can be deleted safely
        return {"status": "ok", "key": key_fingerprint(os.environ["GITHUB_PRIVATE_KEY"])[:8]}
    except ValueError:
        return {"status": "private key is not readable"}, 503


@app.post("/webhook")
def webhook():
    # The app and its Marketplace listing each have their own webhook, so each can have its own secret.
    secrets_set = filter(None, map(os.environ.get, ("GITHUB_WEBHOOK_SECRET", "MARKETPLACE_WEBHOOK_SECRET")))
    given, body = request.headers.get("X-Hub-Signature-256", "").encode(), request.get_data()
    if not any(hmac.compare_digest(b"sha256=" + hmac.new(s.strip().encode(), body, hashlib.sha256).hexdigest().encode(),
                                   given) for s in secrets_set):
        return {"error": "bad signature"}, 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return {"error": "bad payload"}, 400
    event, action = request.headers.get("X-GitHub-Event", ""), payload.get("action", "")
    if event == "marketplace_purchase":
        plan = (payload.get("marketplace_purchase") or {}).get("plan") or {}
        # One free plan and no stored accounts, so recording the change is all that is needed.
        log.info("marketplace %s plan=%s", action, plan.get("name", "unknown"))
    elif event == "installation":
        log.info("installation %s", action)
    return {"ok": True}
