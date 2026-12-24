"""GitHub App authentication and data access. Stateless, and read-only apart from the badge button."""

from __future__ import annotations

import base64
import hashlib
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import jwt
from cryptography.hazmat.primitives import serialization
from verified_activity.analysis import Account, Report, analyse
from verified_activity.cli import fetch_account, fetch_commits
from verified_activity.github import Client, GitHubError

import profile_readme
import readme_page
from profile_readme import CannotEdit

MAX_REPOS = 40  # most recently pushed first
WORKERS = 10


class SteadyClient(Client):
    """Gives up on a slow answer sooner, and asks a second time when GitHub stumbles."""

    def __init__(self, token: str | None):
        super().__init__(token, lambda request, timeout: urllib.request.urlopen(request, timeout=min(timeout, 8)))

    def _request(self, url: str, body: dict | None = None):
        try:
            return super()._request(url, body)
        except (GitHubError, OSError) as err:
            if isinstance(err, GitHubError) and not re.search(r"HTTP 5\d\d|could not reach", str(err)):
                raise
            time.sleep(.2)
            return super()._request(url, body)


class NotInstalled(Exception):
    """The account has not installed the app, so we do not check it."""


class NotShared(Exception):
    """The owner has not chosen to make this result public."""


def load_key(value: str) -> str:
    """Accept a PEM as-is, with escaped newlines, or base64 encoded."""
    value = value.strip().replace("\\n", "\n")
    return value if value.startswith("-----BEGIN") else base64.b64decode(value).decode()


def key_fingerprint(value: str) -> str:
    """The fingerprint GitHub lists beside a key. It comes from the public half, so it is safe to show."""
    public = serialization.load_pem_private_key(load_key(value).encode(), None).public_key()
    der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(hashlib.sha256(der).digest()).decode()


class GitHubApp:
    def __init__(self, app_id: str, private_key: str, exclude: str = "", client_factory=SteadyClient):
        self._app_id = app_id
        self._key = load_key(private_key)
        self._exclude = {name.lower() for name in exclude.split()}
        self._client = client_factory

    def _app_client(self) -> Client:
        now = int(time.time())
        claims = {"iat": now - 60, "exp": now + 540, "iss": self._app_id}
        return self._client(jwt.encode(claims, self._key, algorithm="RS256"))

    def _installation(self, app: Client, user: str) -> dict:
        try:
            installation = app.get(f"users/{user}/installation")
        except GitHubError as err:
            if "404" in str(err):
                raise NotInstalled(user) from err
            raise
        if installation.get("suspended_at"):
            raise NotInstalled(user)
        return installation

    def _installation_token(self, user: str) -> tuple[str, str]:
        app = self._app_client()
        installation = self._installation(app, user)
        # Ask for the narrowest token possible, whatever the app was granted.
        token = app._request(
            f"https://api.github.com/app/installations/{installation['id']}/access_tokens",
            {"permissions": {"metadata": "read"}},
        )["token"]
        return token, installation["account"]["login"]

    def _installation_client(self, user: str) -> tuple[Client, str]:
        token, login = self._installation_token(user)
        return self._client(token), login

    def _repos(self, client: Client) -> list[str]:
        """Public, non-fork repositories the person chose to share with the app."""
        repos: list[dict] = []
        for page in range(1, 6):
            batch = client.get(f"installation/repositories?per_page=100&page={page}")["repositories"]
            repos += batch
            if len(batch) < 100:
                break
        keep = [r for r in repos if not r["private"] and not r["fork"]
                and r["full_name"].lower() not in self._exclude]
        keep.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
        return [r["full_name"] for r in keep[:MAX_REPOS]]

    @staticmethod
    def _readme(client: Client, login: str) -> dict | None:
        try:
            return client.get(f"repos/{login}/{login}/readme")
        except GitHubError as err:
            if "404" in str(err):
                return None
            raise

    @staticmethod
    def _text(readme: dict | None) -> str:
        return base64.b64decode((readme or {}).get("content", "")).decode("utf-8", "replace")

    def _is_shared(self, client: Client, login: str, host: str) -> bool:
        """People share by putting their badge on their own profile README. Nothing else makes a result public."""
        return f"//{host}/badge/{login}.svg".lower() in self._text(self._readme(client, login)).lower()

    def sharing(self, user: str, host: str) -> dict:
        """What the owner's page needs to offer the right button."""
        app = self._app_client()
        installation = self._installation(app, user)
        client, login = self._installation_client(user)
        readme = self._readme(client, login)
        text = self._text(readme)
        repo = self._profile_repo(client, login) if readme is None else "ready"
        badges = profile_readme.find_badges(text, login, host)
        return {"repo": repo, "reachable": self._reaches(client, installation, login),
                "shared": f"//{host}/badge/{login}.svg".lower() in text.lower(),
                "badges": len(badges), "themed": all(b.themed for b in badges), "has_readme": readme is not None,
                "can_write": (installation.get("permissions") or {}).get("single_file") == "write",
                "edit_url": (readme or {}).get("html_url", "").replace("/blob/", "/edit/", 1),
                "settings_url": f"https://github.com/settings/installations/{installation['id']}"}

    @staticmethod
    def _profile_repo(client: Client, login: str) -> str:
        """Whether the repository a profile README lives in is there: missing, private or ready."""
        try:
            return "private" if client.get(f"repos/{login}/{login}").get("private") else "ready"
        except GitHubError as err:
            if "404" in str(err):
                return "missing"
            raise

    @staticmethod
    def _reaches(client: Client, installation: dict, login: str) -> bool:
        """Whether the person let the app into their profile repository."""
        if installation.get("repository_selection") != "selected":
            return True
        for page in range(1, 6):
            batch = client.get(f"installation/repositories?per_page=100&page={page}")["repositories"]
            if any(r["full_name"].lower() == f"{login}/{login}".lower() for r in batch):
                return True
            if len(batch) < 100:
                break
        return False

    def readme(self, user: str, host: str, full: bool) -> tuple[str, str]:
        """The profile README of someone who shares their badge, as GitHub renders it, with or without the badge."""
        token, login = self._installation_token(user)
        if not self._is_shared(self._client(token), login, host):
            raise NotShared(login)
        page = readme_page.dark(readme_page.rendered(token, login))
        return login, page if full else readme_page.without_badge(page, login, host)

    def person(self, user: str, host: str) -> str:
        """The username as its owner writes it, once they share their badge. Real names are never looked up."""
        client, login = self._installation_client(user)
        if not self._is_shared(client, login, host):
            raise NotShared(login)
        return login

    def share(self, user: str, host: str, do: str) -> str:
        """Edit README.md in the owner's profile repository. The token can reach that file and nothing else."""
        app = self._app_client()
        installation = self._installation(app, user)
        login = installation["account"]["login"]
        try:
            token = app._request(
                f"https://api.github.com/app/installations/{installation['id']}/access_tokens",
                {"repositories": [login], "permissions": {"metadata": "read", "single_file": "write"}},
            )["token"]
        except GitHubError as err:
            raise CannotEdit("no access") from err
        readme = self._readme(self._client(token), login)
        if readme is None:
            if do != "create":
                raise CannotEdit("no readme")
            if (repo := self._profile_repo(self._client(token), login)) != "ready":
                raise CannotEdit(repo)
            return profile_readme.create(token, login, host)
        if do == "create":
            raise CannotEdit("has readme")  # only ever for people who have none
        return profile_readme.edit(token, login, host, readme, do != "remove")

    def check(self, user: str, public_host: str | None = None) -> tuple[str, Report]:
        """Score an account. With ``public_host`` set, refuse unless the owner shares the result."""
        client, login = self._installation_client(user)
        failures = []

        def calendar() -> Account:
            try:
                return fetch_account(client, login)
            except (GitHubError, OSError):
                return Account()  # the calendar is informational, so carry on without it

        def load(repo: str):
            try:
                return fetch_commits(client, repo, login)
            except GitHubError as err:
                if "409" not in str(err):  # 409 means an empty repository
                    failures.append(err)
                return []

        # Ask for everything at once where possible: a README won't wait long for its badge.
        with ThreadPoolExecutor(WORKERS + 2) as pool:
            account, listed = pool.submit(calendar), pool.submit(self._repos, client)
            if public_host and not self._is_shared(client, login, public_host):
                raise NotShared(login)
            repos = listed.result()
            batches = list(pool.map(load, repos))
        if failures and len(failures) * 2 >= len(repos):
            raise failures[0]  # never score an account from mostly missing data
        return login, analyse(account.result(), [c for batch in batches for c in batch])
