"""Thin GitHub API client. Owner: Dev A. Tokens passed in here are already decrypted."""

from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

API = "https://api.github.com"
AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"  # noqa: S105 (a URL, not a secret)
SCOPES = "read:user repo admin:repo_hook"
TIMEOUT = httpx.Timeout(10.0)


class GitHubError(Exception):
    """GitHub answered with an error. The message never contains a token."""


@dataclass
class GitHubUser:
    id: int
    login: str
    avatar_url: str | None


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": SCOPES,
        "state": state,
        "allow_signup": "false",
    }
    return f"{AUTHORIZE_URL}?{urlencode(query)}"


def _headers(token: str | None = None) -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> str:
    """Trade the OAuth code for an access token."""
    response = httpx.post(
        TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
        },
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    body = response.json() if response.is_success else {}
    token = body.get("access_token")
    if not token:
        raise GitHubError(f"code exchange failed: {body.get('error', response.status_code)}")
    return token


def get_user(token: str) -> GitHubUser:
    response = httpx.get(f"{API}/user", headers=_headers(token), timeout=TIMEOUT)
    if not response.is_success:
        raise GitHubError(f"GET /user failed: {response.status_code}")
    data = response.json()
    return GitHubUser(id=data["id"], login=data["login"], avatar_url=data.get("avatar_url"))
