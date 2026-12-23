"""Tests with a fake GitHub. No network and no real credentials."""
import hashlib
import hmac
import json
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(Path(__file__).parent.parent))
from verified_activity.github import GitHubError  # noqa: E402

import app as web  # noqa: E402
from github_app import GitHubApp  # noqa: E402
from squares import grid_word, squares  # noqa: E402

RSA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = RSA.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode()


class FakeGitHub:
    """Stands in for verified_activity.github.Client."""
    calls: list = []
    broken = False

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
            return {"id": 1, "suspended_at": None, "account": {"login": "Luke"}}
        if path.startswith("installation/repositories"):
            repo = {"private": False, "fork": False, "pushed_at": "2026-01-01"}
            return {"repositories": [{**repo, "full_name": "Luke/app"}, {**repo, "full_name": "Luke/Frozen"},
                                     {**repo, "full_name": "Luke/secret", "private": True},
                                     {**repo, "full_name": "Luke/forked", "fork": True}]}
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
        FakeGitHub.calls, FakeGitHub.broken = [], False
        os.environ["GITHUB_WEBHOOK_SECRET"] = "s3cret"
        web.service.cache_clear()
        self.real, web.service = web.service, lambda: GitHubApp("1", PEM, "luke/frozen", FakeGitHub)
        self.http = web.app.test_client()

    def tearDown(self):
        web.service = self.real

    def test_badge_for_installed_account(self):
        r = self.http.get("/badge/luke.svg")
        self.assertEqual((r.status_code, r.mimetype), (200, "image/svg+xml"))
        self.assertIn("100/100 verified", r.text)
        self.assertIn("s-maxage=21600", r.headers["Cache-Control"])

    def test_private_forked_and_excluded_repos_are_never_read(self):
        self.http.get("/badge/luke.svg")
        read = [path for path, _ in FakeGitHub.calls if str(path).startswith("repos/")]
        self.assertTrue(read)
        self.assertTrue(all(p.startswith("repos/Luke/app/") for p in read), read)

    def test_token_is_limited_to_metadata(self):
        self.http.get("/badge/luke.svg")
        body = next(b for url, b in FakeGitHub.calls if "access_tokens" in str(url))
        self.assertEqual(body, {"permissions": {"metadata": "read"}})

    def test_accounts_without_the_app_are_not_checked(self):
        for user in ("stranger", "gone"):
            self.assertIn("not installed", self.http.get(f"/badge/{user}.svg").text)
            self.assertEqual(self.http.get(f"/report/{user}").status_code, 404)
        self.assertFalse([c for c in FakeGitHub.calls if "commits" in str(c[0])])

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

    def test_every_page_loads(self):
        for path in ("/", "/installed", "/privacy", "/terms", "/style.css"):
            with self.http.get(path) as r:
                self.assertEqual(r.status_code, 200, path)


if __name__ == "__main__":
    unittest.main()
