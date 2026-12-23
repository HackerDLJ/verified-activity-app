"""GitHub App authentication and data access. Read-only and stateless."""

from __future__ import annotations

import base64
import time
from concurrent.futures import ThreadPoolExecutor

import jwt
from verified_activity.analysis import Account, Report, analyse
from verified_activity.cli import fetch_account, fetch_commits
from verified_activity.github import Client, GitHubError

MAX_REPOS = 40  # most recently pushed first
WORKERS = 10


class NotInstalled(Exception):
    """The account has not installed the app, so we do not check it."""


class NotShared(Exception):
    """The owner has not chosen to make this result public."""


def load_key(value: str) -> str:
    """Accept a PEM as-is, with escaped newlines, or base64 encoded."""
    value = value.strip().replace("\\n", "\n")
    return value if value.startswith("-----BEGIN") else base64.b64decode(value).decode()


class GitHubApp:
    def __init__(self, app_id: str, private_key: str, exclude: str = "", client_factory=Client):
        self._app_id = app_id
        self._key = load_key(private_key)
        self._exclude = {name.lower() for name in exclude.split()}
        self._client = client_factory

    def _app_client(self) -> Client:
        now = int(time.time())
        claims = {"iat": now - 60, "exp": now + 540, "iss": self._app_id}
        return self._client(jwt.encode(claims, self._key, algorithm="RS256"))

    def _installation_client(self, user: str) -> tuple[Client, str]:
        app = self._app_client()
        try:
            installation = app.get(f"users/{user}/installation")
        except GitHubError as err:
            if "404" in str(err):
                raise NotInstalled(user) from err
            raise
        if installation.get("suspended_at"):
            raise NotInstalled(user)
        # Ask for the narrowest token possible, whatever the app was granted.
        token = app._request(
            f"https://api.github.com/app/installations/{installation['id']}/access_tokens",
            {"permissions": {"metadata": "read"}},
        )["token"]
        return self._client(token), installation["account"]["login"]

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

    def _is_shared(self, client: Client, login: str, host: str) -> bool:
        """People share by putting their badge on their own profile README. Nothing else makes a result public."""
        try:
            readme = client.get(f"repos/{login}/{login}/readme")
        except GitHubError as err:
            if "404" in str(err):
                return False
            raise
        text = base64.b64decode(readme.get("content", "")).decode("utf-8", "replace").lower()
        return f"//{host}/badge/{login}.svg".lower() in text

    def shared(self, user: str, host: str) -> bool:
        return self._is_shared(*self._installation_client(user), host)

    def check(self, user: str, public_host: str | None = None) -> tuple[str, Report]:
        """Score an account. With ``public_host`` set, refuse unless the owner shares the result."""
        client, login = self._installation_client(user)
        if public_host and not self._is_shared(client, login, public_host):
            raise NotShared(login)
        try:
            account = fetch_account(client, login)
        except GitHubError:
            account = Account()  # the calendar is informational, so carry on without it

        failures = []

        def load(repo: str):
            try:
                return fetch_commits(client, repo, login)
            except GitHubError as err:
                if "409" not in str(err):  # 409 means an empty repository
                    failures.append(err)
                return []

        repos = self._repos(client)
        with ThreadPoolExecutor(WORKERS) as pool:
            batches = list(pool.map(load, repos))
        if failures and len(failures) * 2 >= len(repos):
            raise failures[0]  # never score an account from mostly missing data
        return login, analyse(account, [c for batch in batches for c in batch])
