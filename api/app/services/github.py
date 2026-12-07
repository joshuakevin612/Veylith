"""Thin GitHub API client. Owner: Dev A. Tokens passed in here are already decrypted.

Error messages never contain a token or response bodies that could echo one.
"""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx

API = "https://api.github.com"
AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"  # noqa: S105 (a URL, not a secret)
SCOPES = "read:user repo admin:repo_hook"
TIMEOUT = httpx.Timeout(10.0)
TARBALL_TIMEOUT = httpx.Timeout(30.0, read=60.0)
MAX_REPO_PAGES = 10
MAX_BRANCH_PAGES = 10
STATUS_CONTEXT = "veylith"


class GitHubError(Exception):
    """GitHub answered with an error."""


class GitHubAuthError(GitHubError):
    """The stored token was rejected (revoked or expired)."""


class GitHubForbiddenError(GitHubError):
    """GitHub answered 403 (for example a token without the needed permission)."""


class GitHubNotFoundError(GitHubError):
    """GitHub answered 404 (for example a branch that does not exist)."""


class TooLargeError(GitHubError):
    """A download went over its size cap."""


@dataclass
class GitHubBranch:
    name: str
    sha: str


@dataclass
class GitHubUser:
    id: int
    login: str
    avatar_url: str | None


@dataclass
class GitHubRepo:
    id: int
    full_name: str
    default_branch: str
    private: bool
    admin: bool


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


def _check(response: httpx.Response, what: str) -> httpx.Response:
    if response.status_code == 401:
        raise GitHubAuthError(f"{what}: token rejected")
    if response.status_code == 403:
        raise GitHubForbiddenError(f"{what} failed: 403")
    if response.status_code == 404:
        raise GitHubNotFoundError(f"{what} failed: 404")
    if not response.is_success:
        raise GitHubError(f"{what} failed: {response.status_code}")
    return response


def _repo_path(full_name: str) -> str:
    owner, _, name = full_name.partition("/")
    return f"{quote(owner, safe='')}/{quote(name, safe='')}"


def _to_repo(data: dict) -> GitHubRepo:
    return GitHubRepo(
        id=data["id"],
        full_name=data["full_name"],
        default_branch=data.get("default_branch") or "main",
        private=bool(data.get("private")),
        admin=bool(data.get("permissions", {}).get("admin")),
    )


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
    response = _check(httpx.get(f"{API}/user", headers=_headers(token), timeout=TIMEOUT), "user")
    data = response.json()
    return GitHubUser(id=data["id"], login=data["login"], avatar_url=data.get("avatar_url"))


def list_admin_repos(token: str) -> list[GitHubRepo]:
    """Repos where the user may install a webhook (admin rights), most recently pushed first."""
    repos: list[GitHubRepo] = []
    for page in range(1, MAX_REPO_PAGES + 1):
        response = _check(
            httpx.get(
                f"{API}/user/repos",
                params={"per_page": 100, "page": page, "sort": "pushed"},
                headers=_headers(token),
                timeout=TIMEOUT,
            ),
            "list repos",
        )
        batch = response.json()
        repos.extend(r for r in map(_to_repo, batch) if r.admin)
        if len(batch) < 100:
            break
    return repos


def get_repo(token: str, github_repo_id: int) -> GitHubRepo:
    response = _check(
        httpx.get(
            f"{API}/repositories/{int(github_repo_id)}", headers=_headers(token), timeout=TIMEOUT
        ),
        "get repo",
    )
    return _to_repo(response.json())


def branch_head(token: str, full_name: str, branch: str) -> str:
    response = _check(
        httpx.get(
            f"{API}/repos/{_repo_path(full_name)}/branches/{quote(branch, safe='')}",
            headers=_headers(token),
            timeout=TIMEOUT,
        ),
        "get branch",
    )
    return response.json()["commit"]["sha"]


def list_branches(token: str, full_name: str) -> list[GitHubBranch]:
    """All branches with their head commit, in GitHub's order (by name)."""
    branches: list[GitHubBranch] = []
    for page in range(1, MAX_BRANCH_PAGES + 1):
        response = _check(
            httpx.get(
                f"{API}/repos/{_repo_path(full_name)}/branches",
                params={"per_page": 100, "page": page},
                headers=_headers(token),
                timeout=TIMEOUT,
            ),
            "list branches",
        )
        batch = response.json()
        branches.extend(GitHubBranch(name=b["name"], sha=b["commit"]["sha"]) for b in batch)
        if len(batch) < 100:
            break
    return branches


def create_push_hook(token: str, full_name: str, url: str, secret: str) -> int:
    response = _check(
        httpx.post(
            f"{API}/repos/{_repo_path(full_name)}/hooks",
            json={
                "name": "web",
                "active": True,
                "events": ["push"],
                "config": {
                    "url": url,
                    "content_type": "json",
                    "secret": secret,
                    "insecure_ssl": "0",
                },
            },
            headers=_headers(token),
            timeout=TIMEOUT,
        ),
        "create hook",
    )
    return response.json()["id"]


def delete_hook(token: str, full_name: str, hook_id: int) -> None:
    """Remove our webhook. Already gone counts as success."""
    response = httpx.delete(
        f"{API}/repos/{_repo_path(full_name)}/hooks/{int(hook_id)}",
        headers=_headers(token),
        timeout=TIMEOUT,
    )
    if response.status_code != 404:
        _check(response, "delete hook")


def create_status(
    token: str, full_name: str, sha: str, state: str, description: str, target_url: str
) -> None:
    """Set the "veylith" commit status (shown as a check on pull requests)."""
    _check(
        httpx.post(
            f"{API}/repos/{_repo_path(full_name)}/statuses/{quote(sha, safe='')}",
            json={
                "state": state,
                "description": description[:140],
                "target_url": target_url,
                "context": STATUS_CONTEXT,
            },
            headers=_headers(token),
            timeout=TIMEOUT,
        ),
        "create status",
    )


def revoke_grant(client_id: str, client_secret: str, token: str) -> None:
    """Revoke the user's authorisation of the OAuth App (all of its tokens for that user).

    Already revoked (404) counts as success.
    """
    response = httpx.request(
        "DELETE",
        f"{API}/applications/{quote(client_id, safe='')}/grant",
        auth=(client_id, client_secret),
        json={"access_token": token},
        headers=_headers(),
        timeout=TIMEOUT,
    )
    if response.status_code not in (204, 404):
        raise GitHubError(f"revoke grant failed: {response.status_code}")


def download_tarball(token: str, full_name: str, sha: str, dest: Path, max_bytes: int) -> None:
    """Stream the repo at `sha` as .tar.gz into `dest`, stopping at `max_bytes`."""
    url = f"{API}/repos/{_repo_path(full_name)}/tarball/{quote(sha, safe='')}"
    written = 0
    with httpx.stream(
        "GET", url, headers=_headers(token), timeout=TARBALL_TIMEOUT, follow_redirects=True
    ) as response:
        _check(response, "download tarball")
        with dest.open("wb") as out:
            for chunk in response.iter_bytes():
                written += len(chunk)
                if written > max_bytes:
                    raise TooLargeError(f"repository archive is over {max_bytes // 2**20} MB")
                out.write(chunk)
