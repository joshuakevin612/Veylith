import hashlib
import hmac

from app.security import read_session, verify_github_signature


def test_github_signature() -> None:
    secret, body = "s3cret-for-tests", b'{"zen": "hi"}'
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_github_signature(secret, body, good)
    assert not verify_github_signature(secret, body + b" ", good)
    assert not verify_github_signature(secret, body, None)
    assert not verify_github_signature(secret, body, "sha1=abc")


def test_garbage_session_is_none() -> None:
    assert read_session("a.b.c") is None
