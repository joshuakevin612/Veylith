"""Test app wired to an in-memory SQLite database. No network, no Postgres."""

from collections.abc import Iterator

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.db import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("SESSION_SECRET", "s" * 48)
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "test-" + "x" * 20)
    monkeypatch.setenv("WEB_URL", "http://localhost:3000")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """API tests never reach GitHub: any real HTTP call fails loudly."""

    def blocked(*_args: object, **_kwargs: object) -> None:
        raise httpx.ConnectError("network disabled in tests")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    from app.services import catchup

    catchup._last_checked.clear()
    from app.services.ratelimit import webhook_limiter

    webhook_limiter.reset()


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def override() -> Iterator[Session]:
        with make() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with make() as session:
        yield session
    app.dependency_overrides.clear()


@pytest.fixture
def client(db: Session) -> TestClient:
    return TestClient(app, base_url="http://localhost:3000", follow_redirects=False)
