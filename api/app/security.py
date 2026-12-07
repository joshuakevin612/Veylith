"""Sessions, token encryption and signature checks. Owner: Dev A."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User

SESSION_COOKIE = "veylith_session"
STATE_COOKIE = "veylith_oauth_state"
SESSION_DAYS = 7
_ALGORITHM = "HS256"


def _session_secret() -> str:
    secret = get_settings().session_secret
    if len(secret) < 32:
        raise RuntimeError("SESSION_SECRET must be set to at least 32 characters")
    return secret


def _fernet() -> Fernet:
    key = get_settings().token_encryption_key
    if not key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY must be set")
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise RuntimeError("stored token could not be decrypted") from exc


class PersonalToken(str):
    """A decrypted token the user added themselves (marks where a rejection came from)."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "PersonalToken(***)"


def github_token(user: User) -> str:
    """The token for GitHub calls: the user's own token when set, else the sign-in token.

    A rejected personal token is an error; callers never fall back to the sign-in token.
    """
    if user.personal_token:
        return PersonalToken(decrypt(user.personal_token))
    return decrypt(user.access_token)


def new_state() -> str:
    """Random OAuth state, kept in a short-lived cookie and echoed back by GitHub."""
    return secrets.token_urlsafe(32)


def states_match(cookie_value: str | None, returned: str) -> bool:
    return bool(cookie_value) and hmac.compare_digest(cookie_value, returned)


def create_session(user_id: int, version: int) -> str:
    """Signed session token. `version` is the user's session_version at sign-in."""
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "ver": int(version),
        "iat": now,
        "exp": now + timedelta(days=SESSION_DAYS),
    }
    return jwt.encode(claims, _session_secret(), algorithm=_ALGORITHM)


def read_session(token: str) -> tuple[int, int] | None:
    """(user_id, session_version) of a valid token. Tokens without a version are rejected."""
    try:
        claims = jwt.decode(token, _session_secret(), algorithms=[_ALGORITHM])
        version = claims["ver"]
        if not isinstance(version, int) or isinstance(version, bool):
            return None
        return int(claims["sub"]), version
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def session_user(request: Request, db: Session) -> User | None:
    """The user of the session cookie, if the session is still valid."""
    token = request.cookies.get(SESSION_COOKIE)
    session = read_session(token) if token else None
    if session is None:
        return None
    user_id, version = session
    user = db.get(User, user_id)
    if user is None or user.session_version != version:
        return None
    return user


def cookie_is_secure() -> bool:
    return get_settings().web_url.startswith("https://")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """FastAPI dependency: the signed-in user, or 401."""
    user = session_user(request, db)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


def verify_github_signature(secret: str, body: bytes, header: str | None) -> bool:
    """Constant-time check of GitHub's X-Hub-Signature-256 header."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))
