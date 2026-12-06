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


def new_state() -> str:
    """Random OAuth state, kept in a short-lived cookie and echoed back by GitHub."""
    return secrets.token_urlsafe(32)


def states_match(cookie_value: str | None, returned: str) -> bool:
    return bool(cookie_value) and hmac.compare_digest(cookie_value, returned)


def create_session(user_id: int) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(days=SESSION_DAYS)}
    return jwt.encode(claims, _session_secret(), algorithm=_ALGORITHM)


def read_session(token: str) -> int | None:
    try:
        claims = jwt.decode(token, _session_secret(), algorithms=[_ALGORITHM])
        return int(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def cookie_is_secure() -> bool:
    return get_settings().web_url.startswith("https://")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """FastAPI dependency: the signed-in user, or 401."""
    token = request.cookies.get(SESSION_COOKIE)
    user_id = read_session(token) if token else None
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


def verify_github_signature(secret: str, body: bytes, header: str | None) -> bool:
    """Constant-time check of GitHub's X-Hub-Signature-256 header."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))
