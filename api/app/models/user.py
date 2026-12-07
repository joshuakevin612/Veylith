from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    github_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    login: Mapped[str] = mapped_column(String(100))
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    # Fernet-encrypted GitHub OAuth token (app/security.py). Never store it in plain text.
    access_token: Mapped[str] = mapped_column(Text)
    # Optional personal access token the user added, Fernet-encrypted. Used instead of the
    # OAuth token for GitHub calls when set. Never returned or logged.
    personal_token: Mapped[str | None] = mapped_column(Text)
    # Stored in the session token; logout raises it, which ends every session of the user.
    session_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
