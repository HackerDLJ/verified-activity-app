"""Tests with a fake GitHub. No network and no real credentials."""
import base64
import hashlib
import hmac
import io
import json
import os
import sys
import time
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(Path(__file__).parent.parent))
from verified_activity.github import GitHubError  # noqa: E402

import app as web  # noqa: E402
from github_app import GitHubApp, SteadyClient  # noqa: E402
from profile_readme import CannotEdit, edit, find_badges, with_one_badge  # noqa: E402
from squares import grid_word, squares  # noqa: E402

RSA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = RSA.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode()


class FakeGitHub:
    """Stands in for verified_activity.github.Client."""
    calls: list = []
    broken = False
    shared = True
    allowed: dict = {"metadata": "read"}
    readme = None
    repo = "ready"
    selection = "all"

    def __init__(self, token):
        self.token = token

    def _request(self, url, body=None):
        self.calls.append((url, body))
        return {"token": "installation-token"}

    def graphql(self, query, variables):
        raise GitHubError("no calendar")

    def get(self, path):
        self.calls.append((path, self.token))
        if path.endswith("/installation"):
            jwt.decode(self.token, RSA.public_key(), algorithms=["RS256"])
            if "/gone/" in path:
                return {"id": 2, "suspended_at": "2026-01-01T00:00:00Z", "account": {"login": "gone"}}
            if "/luke/" not in path.lower():
                raise GitHubError("not found or no access (404): x")
            return {"id": 1, "suspended_at": None, "account": {"login": "Luke"}, "permissions": self.allowed,
                    "repository_selection": self.selection}
        if path.startswith("installation/repositories"):
            repo = {"private": False, "fork": False, "pushed_at": "2026-01-01"}
            return {"repositories": [{**repo, "full_name": "Luke/app"}, {**repo, "full_name": "Luke/Frozen"},
                                     {**repo, "full_name": "Luke/secret", "private": True},
                                     {**repo, "full_name": "Luke/forked", "fork": True}]}
        if path == "repos/Luke/Luke":
            if self.repo == "missing":
                raise GitHubError("not found or no access (404): x")
            return {"private": self.repo == "private"}
        if path == "repos/Luke/Luke/readme" and self.readme is False:
            raise GitHubError("not found or no access (404): x")
        if path == "repos/Luke/Luke/readme":
            text = "# Hi\n![b](https://localhost/badge/luke.svg)" if self.shared else "# Hi"
            text = self.readme if self.readme is not None else text
            return {"path": "README.md", "encoding": "base64", "size": len(text), "sha": "abc",
                    "html_url": "https://github.com/Luke/Luke/blob/main/README.md",
                    "content": base64.encodebytes(text.encode()).decode()}
        if self.broken:
            raise GitHubError("GitHub returned HTTP 403")
        out = []
        for i in range(60):
            day = (datetime.now(UTC) - timedelta(days=i * 4 + i % 3)).strftime("%Y-%m-%dT%H:%M:%SZ")
            out.append({"commit": {"author": {"date": day, "email": "me@private.example"},
                                   "committer": {"date": day}, "message": f"work {i}", "verification": None}})
        return out


class AppTests(unittest.TestCase):
    def setUp(self):
        FakeGitHub.calls, FakeGitHub.broken, FakeGitHub.shared = [], False, True
        FakeGitHub.allowed, FakeGitHub.readme = {"metadata": "read"}, None
        FakeGitHub.repo, FakeGitHub.selection = "ready", "all"
        os.environ["GITHUB_WEBHOOK_SECRET"] = "s3cret"
        web.service.cache_clear()
        web.recent.clear()
        web.last_good.clear()
        web.visits.clear()
        self.real, web.service = web.service, lambda: GitHubApp("1", PEM, "luke/frozen", FakeGitHub)
        self.http = web.app.test_client()

    def tearDown(self):
        web.service = self.real

    def test_badge_for_installed_account(self):
        r = self.http.get("/badge/luke.svg")
        self.assertEqual((r.status_code, r.mimetype), (200, "image/svg+xml"))
        self.assertIn("100/100 verified", r.text)
        self.assertIn("max-age=300,", r.headers["Cache-Control"])  # GitHub keeps a copy, so it rarely has to wait
        self.assertIn("stale-while-revalidate=86400", r.headers["Vercel-CDN-Cache-Control"])

    def test_opening_a_badge_shows_a_page(self):
        shown = self.http.get("/badge/luke")
        self.assertIn("<span>@</span>Luke</h1>", shown.text)
        self.assertNotIn("users/Luke", [c[0] for c in FakeGitHub.calls])  # real names are never looked up
        self.assertFalse([c for c in FakeGitHub.calls if "commits" in str(c[0])])
        FakeGitHub.shared = False
        page, stranger = self.http.get("/badge/luke"), self.http.get("/badge/stranger")
        self.assertEqual((page.status_code, page.mimetype), (404, "text/html"))
        self.assertIn('src="/preview.svg"', page.text)
        self.assertNotRegex(page.text, r'href="/(badge|report)/')  # never points visitors at a real person
        self.assertEqual(stranger.text.replace("stranger", "luke"), page.text)  # doesn't tell who has the app
        self.assertIn("100/100 preview", self.http.get("/preview.svg").text)
        with mock.patch.object(FakeGitHub, "get", side_effect=GitHubError("down")):
            self.assertIn('src="/live/luke.svg"', self.http.get("/badge/luke").text)
        self.assertEqual(self.http.get("/badge/luke.svg").mimetype, "image/svg+xml")
        self.assertEqual(self.http.get("/badge/not..a..name").status_code, 404)

    def test_private_forked_and_excluded_repos_are_never_read(self):
        self.http.get("/badge/luke.svg")
        read = [path for path, _ in FakeGitHub.calls if str(path).startswith("repos/")]
        self.assertTrue(read)
        self.assertTrue(all(p.startswith(("repos/Luke/app/", "repos/Luke/Luke/readme")) for p in read), read)

    def test_token_is_limited_to_metadata(self):
        self.http.get("/badge/luke.svg")
        body = next(b for url, b in FakeGitHub.calls if "access_tokens" in str(url))
        self.assertEqual(body, {"permissions": {"metadata": "read"}})

    def test_accounts_without_the_app_are_not_checked(self):
        for user in ("stranger", "gone"):
            self.assertIn("private", self.http.get(f"/badge/{user}.svg").text)
            self.assertEqual(self.http.get(f"/report/{user}").status_code, 404)
        self.assertFalse([c for c in FakeGitHub.calls if "commits" in str(c[0])])

    def test_reports_are_private_until_shared(self):
        FakeGitHub.shared = False
        page, badge = self.http.get("/report/luke"), self.http.get("/badge/luke.svg")
        self.assertEqual(page.status_code, 404)
        self.assertNotIn("100", page.text.split("<main>")[1])
        self.assertIn('aria-label="verified activity: private"', badge.text)
        self.assertNotIn("/100", badge.text)
        self.assertFalse([c for c in FakeGitHub.calls if "commits" in str(c[0])])
        stranger = self.http.get("/report/stranger")  # nobody can tell who has installed the app
        self.assertEqual(stranger.text.replace("stranger", "luke"), page.text)

    def test_private_page_never_tells_an_owner_to_install_again(self):
        FakeGitHub.shared = False
        page = self.http.get("/report/luke").text
        self.assertIn('class="button" href="/installed"', page)
        self.assertNotIn("install it</a>", page)
        with mock.patch.dict(os.environ, {"GITHUB_CLIENT_ID": "id", "GITHUB_CLIENT_SECRET": "sec"}):
            page = self.http.get("/report/luke").text
        self.assertIn('class="button" href="/login?choose"', page)
        self.assertNotIn("/installed", page)

    def test_only_the_owner_sees_a_private_report(self):
        FakeGitHub.shared = False
        self.assertEqual(self.http.get("/me").status_code, 302)
        with self.http.session_transaction(base_url="https://localhost") as s:
            s["user"] = "Luke"
        r = self.http.get("/me", base_url="https://localhost")
        self.assertIn("Score: 100 out of 100", r.text)
        self.assertIn("Only you can see this", r.text)
        self.assertNotIn("See my badge page", r.text)  # there's no page to see until it's shared
        self.assertEqual(r.headers["Cache-Control"], "private, no-store")
        self.assertEqual(self.http.get("/report/luke", base_url="https://localhost").status_code, 404)
        self.http.post("/logout", base_url="https://localhost")
        self.assertEqual(self.http.get("/me", base_url="https://localhost").status_code, 302)

    def test_forged_cookies_and_sign_in_state_are_refused(self):
        self.http.set_cookie("__Host-va", "eyJ1c2VyIjoiTHVrZSJ9.fake.fake", domain="localhost")
        self.assertEqual(self.http.get("/me", base_url="https://localhost").status_code, 302)
        env = {"GITHUB_CLIENT_ID": "id", "GITHUB_CLIENT_SECRET": "sec"}
        with mock.patch.dict(os.environ, env), mock.patch("signin.exchange", return_value="Luke") as swap:
            start = self.http.get("/login", base_url="https://localhost")
            self.assertTrue(start.location.startswith("https://github.com/login/oauth/authorize?"))
            state = parse_qs(urlparse(start.location).query)["state"][0]
            self.assertEqual(self.http.get("/callback?code=x&state=wrong", base_url="https://localhost").location, "/")
            swap.assert_not_called()
            self.http.get("/login", base_url="https://localhost")
            reused = self.http.get(f"/callback?code=x&state={state}", base_url="https://localhost")
            self.assertEqual(reused.location, "/")
            state = parse_qs(urlparse(self.http.get("/login", base_url="https://localhost").location).query)["state"][0]
            done = self.http.get(f"/callback?code=x&state={state}", base_url="https://localhost")
            self.assertEqual(done.location, "/me")

    def test_sign_in_uses_pkce_and_cancels_the_token(self):
        env = {"GITHUB_CLIENT_ID": "id", "GITHUB_CLIENT_SECRET": "sec"}
        sent = []

        def fake(call, timeout):
            sent.append(call)
            return io.BytesIO(b'{"access_token": "user-token"}')

        with mock.patch.dict(os.environ, env), mock.patch("signin.urllib.request.urlopen", fake), \
                mock.patch("signin.Client") as client:
            client.return_value.get.return_value = {"login": "Luke"}
            asked = parse_qs(urlparse(self.http.get("/login", base_url="https://localhost").location).query)
            self.assertEqual(asked["code_challenge_method"], ["S256"])
            done = self.http.get(f"/callback?code=x&state={asked['state'][0]}", base_url="https://localhost")
        self.assertEqual(done.location, "/me")
        verifier = parse_qs(sent[0].data.decode())["code_verifier"][0]
        digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(asked["code_challenge"], [digest])
        self.assertEqual((sent[1].method, sent[1].full_url), ("DELETE", "https://api.github.com/applications/id/token"))
        cookie = done.headers["Set-Cookie"]
        for part in ("__Host-va=", "Secure", "HttpOnly", "Path=/", "SameSite=Lax"):
            self.assertIn(part, cookie)

    def test_someone_without_a_readme_gets_one(self):
        FakeGitHub.allowed, FakeGitHub.readme = {"metadata": "read", "single_file": "write"}, False
        self.sign_in()

        def me():
            return self.http.get("/me", base_url="https://localhost").text

        FakeGitHub.repo = "missing"
        page = me()
        self.assertIn("Create my repository", page)
        self.assertIn("owner=Luke&amp;name=Luke&amp;visibility=public", page)
        self.assertFalse(self.press("create")[1].called)
        self.assertIn("have a profile repository yet", me())
        FakeGitHub.repo = "private"
        self.assertIn("repository is private", me())
        self.assertFalse(self.press("create")[1].called)
        FakeGitHub.repo, FakeGitHub.selection = "ready", "selected"  # the app wasn't let into that repository
        page = me()
        self.assertNotIn('value="create"', page)
        self.assertIn("https://github.com/Luke/Luke/new/main?filename=README.md&amp;value=", page)
        FakeGitHub.selection = "all"
        page = me()
        self.assertIn('value="create"', page)
        self.assertIn('src="https://localhost/preview.svg"', page)  # nothing is public yet, so no real score
        self.assertFalse(self.press("add")[1].called)
        body = self.press("create")[1].call_args.args[2]
        self.assertNotIn("sha", body)  # so GitHub refuses to replace a file that's already there
        FakeGitHub.readme = base64.b64decode(body["content"]).decode()
        page = me()
        self.assertIn("Your profile README is live", page)
        self.assertIn("Remove my badge", page)
        self.assertIn('src="/readme/Luke/full"', page)  # nothing left out: it should look like the real thing
        self.assertIn('src="/readme/Luke"', self.http.get("/badge/luke").text)  # the badge is already at the top here
        self.assertEqual(len(find_badges(FakeGitHub.readme, "Luke", "localhost")), 1)
        gone = base64.b64decode(self.press("remove")[1].call_args.args[2]["content"]).decode()
        self.assertEqual(gone, '<h1 align="center">Luke</h1>\n')

    def test_an_existing_readme_is_never_replaced(self):
        FakeGitHub.allowed = {"metadata": "read", "single_file": "write"}
        self.sign_in()
        for mine in ("# My own README\n", "", self.ACTION):
            FakeGitHub.readme = mine
            page = self.http.get("/me", base_url="https://localhost").text
            self.assertNotIn("Create my README", page)
            self.assertNotIn('value="create"', page)
            self.assertFalse(self.press("create")[1].called)  # even if someone sends the request by hand
            self.assertIn("left it exactly as it is", self.http.get("/me", base_url="https://localhost").text)
        FakeGitHub.readme = "# My own README\n"
        kept = base64.b64decode(self.press("add")[1].call_args.args[2]["content"]).decode()
        self.assertTrue(kept.startswith("# My own README\n"))  # the badge goes underneath, nothing else changes

    def test_readme_frame_is_locked_down_and_leaves_the_badge_out(self):
        page = ('<h1>Hi</h1><p align="center"><a href="x"><img src="https://camo.githubusercontent.com/1" '
                'data-canonical-src="https://localhost/badge/Luke.svg"></a></p><picture><source '
                'media="(prefers-color-scheme: light)" srcset="a"><img src="b"></picture>')
        with mock.patch("readme_page.rendered", return_value=page) as asked:
            r = self.http.get("/readme/luke")
            self.assertIn('<h1>Hi</h1><picture><img src="b"></picture>', r.text)
            whole = self.http.get("/readme/luke/full")
            self.assertIn("/badge/Luke.svg", whole.text)
            self.assertNotIn("prefers-color-scheme: light", whole.text)
            rules = r.headers["Content-Security-Policy"]
            self.assertEqual(whole.headers["Content-Security-Policy"], rules)
            self.assertIn("default-src 'none'", rules)
            self.assertNotIn("script", rules)
            self.assertNotIn("allow-scripts", rules)
            self.assertEqual(r.headers["X-Frame-Options"], "SAMEORIGIN")
            asked.reset_mock()
            FakeGitHub.shared = False
            r = self.http.get("/readme/luke")
            self.assertEqual((r.status_code, asked.called), (404, False))
            self.assertEqual(self.http.get("/readme/stranger").text.replace("stranger", "luke"), r.text)

    def test_people_can_switch_account(self):
        env = {"GITHUB_CLIENT_ID": "id", "GITHUB_CLIENT_SECRET": "sec"}
        self.sign_in()
        with mock.patch.dict(os.environ, env), mock.patch("signin.exchange", return_value="Other"):
            self.assertIn('href="/login?choose">Switch account', self.http.get("/me", base_url="https://localhost").text)
            asked = parse_qs(urlparse(self.http.get("/login", base_url="https://localhost").location).query)
            self.assertNotIn("prompt", asked)
            asked = parse_qs(urlparse(self.http.get("/login?choose", base_url="https://localhost").location).query)
            self.assertEqual(asked["prompt"], ["select_account"])
            self.http.get("/callback?error=access_denied", base_url="https://localhost")  # changed their mind
            self.assertIn("Luke</h1>", self.http.get("/me", base_url="https://localhost").text)
            asked = parse_qs(urlparse(self.http.get("/login?choose", base_url="https://localhost").location).query)
            self.http.get(f"/callback?code=x&state={asked['state'][0]}", base_url="https://localhost")
            page = self.http.get("/me", base_url="https://localhost").text
        self.assertIn("One step left, Other", page)
        self.assertIn("Switch account", page)

    def sign_in(self):
        with self.http.session_transaction(base_url="https://localhost") as s:
            s["user"], s["form"] = "Luke", "form-token"

    def press(self, do, form="form-token"):
        with mock.patch("profile_readme.put") as put:
            r = self.http.post("/share", data={"do": do, "form": form}, base_url="https://localhost")
        return r, put

    def test_one_button_adds_and_removes_the_badge(self):
        FakeGitHub.allowed = {"metadata": "read", "single_file": "write"}
        for original in ("# Hi\n\nBadges: none\n", "# Hi", "# Hi\r\n", ""):
            FakeGitHub.readme = original
            self.sign_in()
            self.assertIn("Add badge to my profile", self.http.get("/me", base_url="https://localhost").text)
            r, put = self.press("add")
            self.assertEqual((r.status_code, r.location), (303, "/me"))
            token, url, body = put.call_args.args
            self.assertEqual(url, "https://api.github.com/repos/Luke/Luke/contents/README.md")
            self.assertEqual(body["sha"], "abc")
            FakeGitHub.readme = base64.b64decode(body["content"]).decode()
            self.assertTrue(FakeGitHub.readme.startswith(original))
            self.assertIn("//localhost/badge/Luke.svg", FakeGitHub.readme)
            page = self.http.get("/me", base_url="https://localhost").text
            self.assertIn("now public", page)
            self.assertIn("Remove my badge", page)
            self.assertIn('href="/badge/Luke">See my badge page', page)
            self.assertFalse(self.press("add")[1].called)  # pressing twice changes nothing
            body = self.press("remove")[1].call_args.args[2]
            self.assertEqual(base64.b64decode(body["content"]).decode().strip(), original.strip())
        asked = [b for u, b in FakeGitHub.calls if "access_tokens" in str(u) and "repositories" in b]
        self.assertEqual(asked[0], {"repositories": ["Luke"],
                                    "permissions": {"metadata": "read", "single_file": "write"}})

    ACTION = ('<p align="center">\n<a href="https://github.com/marketplace/actions/verified-activity"><img '
              'src="https://raw.githubusercontent.com/Luke/verified-activity/main/dist/verified-activity.svg" />'
              '</a>\n</p>\n')
    OURS = ('\n<!-- verified-activity:start -->\n[![Verified Activity](https://localhost/badge/Luke.svg)]'
            '(https://localhost/report/Luke)\n<!-- verified-activity:end -->\n')

    LIGHT = '<picture><source media="(prefers-color-scheme: light)" srcset="https://localhost/light/Luke.svg">'

    def test_a_badge_already_there_learns_the_light_version(self):
        FakeGitHub.allowed = {"metadata": "read", "single_file": "write"}
        self.sign_in()
        FakeGitHub.readme = f"# Hi\n{self.OURS}\nbye\n"
        self.assertIn("Match light and dark mode</button>", self.http.get("/me", base_url="https://localhost").text)
        sent = self.press("add")[1].call_args.args[2]
        self.assertEqual(sent["message"], "Match the activity badge to light and dark mode")
        FakeGitHub.readme = base64.b64decode(sent["content"]).decode()
        self.assertEqual(FakeGitHub.readme, "# Hi\n\n<!-- verified-activity:start -->\n"
                         f'<a href="https://localhost/report/Luke">{self.LIGHT}'
                         '<img src="https://localhost/badge/Luke.svg" alt="Verified Activity"></picture></a>\n'
                         "<!-- verified-activity:end -->\n\nbye\n")
        page = self.http.get("/me", base_url="https://localhost").text
        self.assertIn("now matches GitHub&#39;s light and dark mode", page)
        self.assertNotIn("Match light and dark mode</button>", page)
        self.assertFalse(self.press("add")[1].called)
        gone = self.press("remove")[1].call_args.args[2]
        self.assertNotIn("localhost", base64.b64decode(gone["content"]).decode())

    def test_the_light_version_keeps_what_people_wrote(self):
        live, switch = "https://localhost/badge/Luke.svg", self.LIGHT
        for before, after in (
            (f'<img width="300" src="{live}">', f'{switch}<img width="300" src="{live}"></picture>'),
            (f'![My "real" <score>]({live} "t") hi', switch +
             f'<img src="{live}" alt="My &quot;real&quot; &lt;score&gt;"></picture> hi'),
            (f"| ![a](a.svg) | [![x]({live})](https://b.c/d) |", f'| ![a](a.svg) | <a href="https://b.c/d">{switch}'
                                                                f'<img src="{live}" alt="x"></picture></a> |'),
            (f'<a href="b">\n  <img src="{live}">\n</a>',
             f'<a href="b">\n  {switch}<img src="{live}"></picture>\n</a>')):
            self.assertEqual(with_one_badge(before, "Luke", "localhost"), after)
            self.assertEqual(with_one_badge(after, "Luke", "localhost"), after)
            self.assertEqual([b.themed for b in find_badges(after, "Luke", "localhost")], [True])
        own = '<picture><source media="(prefers-color-scheme: light)" srcset="https://a.b/c.svg">'
        own += f'<img src="{live}"></picture>'
        self.assertEqual(with_one_badge(own, "Luke", "localhost"), own)     # they've set up their own light version

    def test_the_actions_light_badge_is_switched_too(self):
        wrap = ('Hi\n\n<picture>\n  <source media="(prefers-color-scheme: light)" srcset="{}">\n'
                '  <img src="{}" alt="verified activity">\n</picture>\n')
        ours = wrap.format("https://localhost/light/Luke.svg", "https://localhost/badge/Luke.svg")
        for folder in ("dist/", "./", "https://raw.githubusercontent.com/Luke/Luke/main/dist/"):
            text = wrap.format(f"{folder}verified-activity-light.svg", f"{folder}verified-activity.svg")
            self.assertEqual(with_one_badge(text, "Luke", "localhost"), ours)
        self.assertEqual(with_one_badge(ours, "Luke", "localhost"), ours)

    def test_light_badge_follows_the_same_rules(self):
        dark, light = self.http.get("/badge/luke.svg"), self.http.get("/light/luke.svg")
        self.assertIn("100/100 verified", light.text)
        self.assertIn("#ffffff", light.text)
        self.assertNotIn("#0d1117\"/><path", light.text)
        for name in ("Cache-Control", "Vercel-CDN-Cache-Control", "Content-Security-Policy"):
            self.assertEqual(light.headers[name], dark.headers[name])
        self.assertEqual(self.http.get("/light/luke.svg?x=1").status_code, 301)
        web.recent.clear()
        FakeGitHub.shared = False
        light = self.http.get("/light/luke.svg").text
        self.assertIn("private", light)
        self.assertNotIn("100/100", light)

    def test_the_page_that_shows_the_badge_leaves_it_out_of_the_readme(self):
        from readme_page import without_badge
        image = '<img src="https://camo.x/1" data-canonical-src="https://localhost/badge/Luke.svg">'
        for badge in (image, f"<picture>{image}</picture>", f'<themed-picture data-catalyst-inline="true">{self.LIGHT}'
                                                            f"{image}</picture></themed-picture>"):
            for page in (f"<p>a</p><p>{badge}</p>", f'<p>a</p><p><a href="x">{badge}</a></p>'):
                self.assertEqual(without_badge(page, "Luke", "localhost"), "<p>a</p>")

    def test_a_second_badge_is_never_added(self):
        FakeGitHub.allowed = {"metadata": "read", "single_file": "write"}
        self.sign_in()
        one = self.ACTION.replace("https://raw.githubusercontent.com/Luke/verified-activity/main/dist/verified-activity.svg",
                                  "https://localhost/badge/Luke.svg").replace(
                                  "https://github.com/marketplace/actions/verified-activity", "https://localhost/report/Luke")
        one = one.replace("<img", self.LIGHT + "<img").replace("/></a>", "/></picture></a>")
        for readme, button in ((f"# Hi\n{self.ACTION}bye\n", "Switch to the live badge"),
                               (f"# Hi\n{self.ACTION}bye\n{self.OURS}", "Keep one badge")):
            FakeGitHub.readme = readme
            self.assertIn(button, self.http.get("/me", base_url="https://localhost").text)
            sent = self.press("add")[1].call_args.args[2]
            FakeGitHub.readme = base64.b64decode(sent["content"]).decode()
            self.assertEqual(FakeGitHub.readme, f"# Hi\n{one}bye\n")
            page = self.http.get("/me", base_url="https://localhost").text
            self.assertIn("one live badge", page)
            self.assertNotIn('value="add"', page)
            self.assertFalse(self.press("add")[1].called)
            self.assertIn("already on your profile", self.http.get("/me", base_url="https://localhost").text)
            gone = self.press("remove")[1].call_args.args[2]
            self.assertEqual(base64.b64decode(gone["content"]).decode(), '# Hi\n<p align="center">\n</p>\nbye\n')

    def test_every_way_of_writing_a_badge_is_found(self):
        live, mine = "https://localhost/badge/luke.svg", "dist/verified-activity.svg"
        for text in (f"![x]({live})", f"![x]({mine})", f"[![x](./{mine})](a.md)", f"<img alt='x' src='{live}?v=2'>",
                     f'[![x]({live} "t")](https://localhost/report/luke "t")',
                     f'<a href="b"> <img src="/{mine}"/> </a>', f"![x](https://github.com/LUKE/Luke/raw/main/{mine})",
                     f"![a](a.svg) ![x]({mine}) ![b](b.svg)\r\n"):
            self.assertEqual(len(find_badges(text, "Luke", "localhost")), 1, text)
            new = with_one_badge(text, "Luke", "localhost")
            self.assertEqual([b.live for b in find_badges(new, "Luke", "localhost")], [True], text)
            self.assertEqual(with_one_badge(new, "Luke", "localhost"), new)
        for text in (f"```md\n![x]({mine})\n```\n", f"`![x]({mine})`", f"<!-- ![x]({mine}) -->",
                     "![x](my-verified-activity.svg)", f"![x](https://raw.githubusercontent.com/someone/x/main/{mine})",
                     "![x](https://localhost/badge/lukes.svg)",
                     f"[report]({mine})"):
            self.assertEqual(find_badges(text, "Luke", "localhost"), [], text)
            self.assertTrue(with_one_badge(text, "Luke", "localhost").startswith(text))

    def test_strange_readmes_are_searched_quickly(self):
        began = time.monotonic()
        for part in ("a/", "<img ", "![", "`", "<!--", "[x", "```\n", "~", "<a href=", "<picture>", "<source x>",
                     "<picture><source x><img src=https://localhost/badge/luke.svg>"):
            find_badges(part * 50_000, "Luke", "localhost")
        self.assertLess(time.monotonic() - began, 5)

    def test_badge_follows_the_score_without_touching_the_readme(self):
        good = self.http.get("/badge/luke.svg").text
        with mock.patch("profile_readme.put") as put, mock.patch("github_app.analyse") as score:
            for value, verdict in ((62, "mixed signals"), (20, "not verified")):
                web.recent.clear()
                score.return_value = web.Report(value, verdict, 60)
                r = self.http.get("/badge/luke.svg").text
                self.assertIn(f"{value}/100 {verdict}", r)
                self.assertNotEqual(r, good)
            put.assert_not_called()

    def test_a_slow_check_never_leaves_a_broken_picture(self):
        real = web.lookup

        def slow(user, host):
            time.sleep(.4)
            return real(user, host)

        with mock.patch.object(web, "PATIENCE", .1), mock.patch.object(web, "lookup", slow):
            r = self.http.get("/badge/luke.svg")
            self.assertEqual((r.status_code, r.mimetype), (200, "image/svg+xml"))
            self.assertIn("updating", r.text)
            self.assertEqual(r.headers["Cache-Control"], web.WAIT)
            time.sleep(.6)
            self.assertIn("100/100 verified", self.http.get("/badge/luke.svg").text)  # it finished in the meantime
            web.recent.clear()
            self.assertIn("100/100 verified", self.http.get("/badge/luke.svg").text)  # the last good one
            time.sleep(.5)

    def test_a_stumble_at_github_is_tried_again(self):
        answers = [urllib.error.HTTPError("u", 502, "bad", {}, None), io.BytesIO(b'{"ok": 1}')]
        with mock.patch("github_app.urllib.request.urlopen", side_effect=answers):
            self.assertEqual(SteadyClient("t").get("x"), {"ok": 1})
        with mock.patch("github_app.urllib.request.urlopen",
                        side_effect=urllib.error.HTTPError("u", 404, "no", {}, None)) as asked:
            self.assertRaises(GitHubError, SteadyClient("t").get, "x")
            self.assertEqual(asked.call_count, 1)

    def test_badge_stays_up_when_github_is_briefly_down(self):
        good = self.http.get("/badge/luke.svg").text
        web.recent.clear()
        FakeGitHub.broken = True
        r = self.http.get("/badge/luke.svg")
        self.assertEqual(r.text, good)
        self.assertIn("s-maxage=60", r.headers["Cache-Control"])
        web.recent.clear()
        FakeGitHub.shared = False  # once it's private, the old score must not come back
        self.assertIn("private", self.http.get("/badge/luke.svg").text)
        web.recent.clear()
        FakeGitHub.shared = True
        self.assertIn("unavailable", self.http.get("/badge/luke.svg").text)

    def test_readme_is_left_alone_when_unsure(self):
        self.assertEqual(self.press("add")[0].status_code, 403)  # signed out
        self.sign_in()
        r, put = self.press("add", form="wrong")
        self.assertEqual((r.status_code, put.called), (403, False))
        FakeGitHub.readme = "# Hi\n![b][va]\n\n[va]: https://localhost/badge/luke.svg\n"
        put = self.press("remove")[1]  # written in a way we can't edit safely
        self.assertFalse(put.called)
        self.assertIn("left it alone", self.http.get("/me", base_url="https://localhost").text)
        huge = {"path": "README.md", "encoding": "none", "content": "", "size": 2_000_000, "sha": "x"}
        with mock.patch("profile_readme.put") as put, self.assertRaises(CannotEdit):
            edit("t", "Luke", "localhost", huge, True)
        put.assert_not_called()

    def test_without_write_permission_the_page_offers_copy_and_open(self):
        FakeGitHub.shared = False
        self.sign_in()
        page = self.http.get("/me", base_url="https://localhost").text
        self.assertIn('data-edit="https://github.com/Luke/Luke/edit/main/README.md"', page)
        self.assertNotIn('action="/share"', page)

    def test_pages_refuse_inline_scripts(self):
        for path in ("/", "/installed", "/report/luke", "/report/stranger", "/privacy", "/nowhere"):
            r = self.http.get(path)
            self.assertIn("script-src 'self';", r.headers["Content-Security-Policy"])
            self.assertNotRegex(r.text, r"<script(?![^>]* src=)|\son\w+=", path)

    def test_repeat_lookups_do_not_hammer_github(self):
        self.http.get("/report/luke")
        count = len(FakeGitHub.calls)
        self.http.get("/report/LUKE")
        self.assertEqual(self.http.get("/report/luke?x=1").location, "/report/luke")
        self.assertEqual(self.http.get("/badge/luke.svg?x=1").location, "/badge/luke.svg")
        self.assertEqual(len(FakeGitHub.calls), count)
        self.assertEqual([self.http.get("/report/stranger").status_code for _ in range(40)][-1], 429)
        self.assertEqual(self.http.get("/badge/luke.svg").status_code, 200)

    def test_bad_usernames_never_reach_github(self):
        for user in ("a%0Ab", "..", "-x", "x" * 40, "%3Cscript%3E"):
            self.http.get(f"/badge/{user}.svg")
        self.assertEqual(FakeGitHub.calls, [])

    def test_missing_data_gives_no_score(self):
        FakeGitHub.broken = True
        r = self.http.get("/badge/luke.svg")
        self.assertIn("unavailable", r.text)
        self.assertIn("s-maxage=60", r.headers["Cache-Control"])

    def test_report_hides_private_details(self):
        r = self.http.get("/report/luke")
        self.assertEqual(r.status_code, 200)
        self.assertIn('aria-label="Score: 100 out of 100"', r.text)
        for secret in ("private.example", "work 1", "Luke/app"):
            self.assertNotIn(secret, r.text)

    def test_webhook_needs_a_valid_signature(self):
        body = json.dumps({"action": "cancelled", "marketplace_purchase": {"plan": {"name": "Free"}}}).encode()
        good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
        for signature, status in ((good, 200), ("sha256=bad", 401), ("", 401)):
            headers = {"X-Hub-Signature-256": signature, "X-GitHub-Event": "marketplace_purchase"}
            self.assertEqual(self.http.post("/webhook", data=body, headers=headers,
                                            content_type="application/json").status_code, status)
        market = "sha256=" + hmac.new(b"other", body, hashlib.sha256).hexdigest()
        for configured, status in ({}, 401), ({"MARKETPLACE_WEBHOOK_SECRET": "other"}, 200):
            with mock.patch.dict(os.environ, configured):
                self.assertEqual(self.http.post("/webhook", data=body, headers={"X-Hub-Signature-256": market},
                                                content_type="application/json").status_code, status)
        os.environ["GITHUB_WEBHOOK_SECRET"] = ""
        blank = "sha256=" + hmac.new(b"", body, hashlib.sha256).hexdigest()
        self.assertEqual(self.http.post("/webhook", data=body, headers={"X-Hub-Signature-256": blank}).status_code, 401)

    def test_username_form(self):
        self.assertIn('name="user"', self.http.get("/").text)
        for typed in ("luke", " @luke "):
            r = self.http.get("/report", query_string={"user": typed})
            self.assertEqual((r.status_code, r.location), (302, "/report/luke"))
        for typed in ("", "not a name", "//evil.example", "<script>x"):
            r = self.http.get("/report", query_string={"user": typed})
            self.assertEqual(r.status_code, 400, typed)
            self.assertNotIn("<script>x", r.text)

    def test_squares_draw_every_score(self):
        for score in range(101):
            ET.fromstring(squares(str(score), "red"))
        self.assertEqual(squares("1").count('class="on"'), 10)
        rows = grid_word("CONNECTED").split('data-rows="')[1].split('"')[0].split(",")
        self.assertEqual((len(rows), len({len(row) for row in rows})), (7, 1))

    def test_health_shows_which_key_is_in_use(self):
        ready = {"GITHUB_APP_ID": "1", "GITHUB_PRIVATE_KEY": base64.b64encode(PEM.encode()).decode()}
        with mock.patch.dict(os.environ, ready):
            r = self.http.get("/health")
            self.assertEqual((r.status_code, len(r.json["key"])), (200, 8))
            self.assertNotIn("PRIVATE", r.text)
        with mock.patch.dict(os.environ, {**ready, "GITHUB_PRIVATE_KEY": "AAAA"}):
            self.assertEqual(self.http.get("/health").status_code, 503)

    def test_shared_links_say_whose_badge_it_is(self):
        page = self.http.get("/badge/luke").text
        self.assertIn('property="og:title" content="@Luke&#39;s Verified Activity badge"'.replace("&#39;", "'"), page)
        self.assertNotIn("noindex", page)
        self.assertNotIn("noindex", self.http.get("/").text)
        for path in ("/badge/stranger", "/report/luke", "/nowhere"):
            self.assertIn('content="noindex"', self.http.get(path).text, path)

    def test_home_links_to_the_maker(self):
        page = self.http.get("/").text
        for link in ("github.com/HackerDLJ", "www.linkedin.com/in/lukejebasundar", "www.instagram.com/lukejebasundar",
                     "www.youtube.com/@dljcodes"):
            self.assertIn(f'href="https://{link}" target="_blank" rel="noopener me"', page)

    def test_our_readme_cards_have_a_light_look(self):
        import skin
        plain = io.BytesIO(b'<svg width="9"><rect fill="#F3FAF4" stroke="#CFE5D3"/><path fill="#0A140D"/></svg>')
        with mock.patch("skin.urllib.request.urlopen", return_value=plain) as asked:
            r = self.http.get("/skin/about.svg")
        self.assertIn('fill="#ffffff" stroke="#c5ced8"', r.text)
        self.assertIn("default-src 'none'", r.headers["Content-Security-Policy"])
        self.assertTrue(asked.call_args.args[0].full_url.startswith("https://www.gitskins.com/api/section/grid-about?"))
        with mock.patch("skin.urllib.request.urlopen", side_effect=OSError):
            r = self.http.get("/skin/footer.svg")                          # their server is down, so send the plain one
            self.assertEqual((r.status_code, r.headers["Location"]), (302, skin.address("footer")))
        with mock.patch("skin.urllib.request.urlopen") as asked:
            for bad in ("evil", "..%2fapp", "https:%2f%2fa.b"):
                self.assertEqual(self.http.get(f"/skin/{bad}.svg").status_code, 404)
            self.assertFalse(asked.called)
        self.assertEqual(self.http.get("/skin/badge.svg").location, "/light/HackerDLJ.svg")

    def test_the_keyboard_is_on_every_page(self):
        for path in ("/", "/get", "/badge/luke", "/privacy", "/terms", "/support", "/installed", "/nowhere"):
            page = self.http.get(path).text
            self.assertEqual(page.count('class="key"'), 5, path)
            self.assertEqual(page.count('target="_blank" rel="noopener"><span class="key">'), 5, path)
            self.assertIn('<a href="mailto:dljmusicproductions@gmail.com" target="_blank"', page, path)

    def test_every_page_loads(self):
        for path in ("/", "/get", "/installed", "/privacy", "/terms", "/support", "/style.css",
                     "/art/top.svg", "/art/key.webp", "/art/key-email.webp", "/keys.js",
                     "/art/keys.wav", "/readme.css", "/robots.txt",
                     "/favicon.ico", "/.well-known/security.txt"):
            with self.http.get(path) as r:
                self.assertEqual(r.status_code, 200, path)


if __name__ == "__main__":
    unittest.main()
