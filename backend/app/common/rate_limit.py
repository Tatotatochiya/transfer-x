"""Rate limits kept in Postgres, so they hold across restarts, deploys and
more than one web process (TX-05, TX-24). They used to live in a dict in
the web process, which forgot every count on each deploy.

A hit is one row: a key (e.g. "login:acct:sam") and when. A check counts the
key's rows inside the window. Rows older than the longest window are
deleted as the key is written, and daily for keys nobody tries again
(monitoring/retention.py), so the table stays small.
"""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, Index, String, Uuid, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

_KEEP = timedelta(days=1)


class RateLimitHit(Base):
    __tablename__ = "rate_limit_hits"
    __table_args__ = (Index("ix_rate_limit_hits_key_at", "key", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


async def count(db: AsyncSession, key: str, window: timedelta) -> int:
    since = datetime.now(timezone.utc) - window
    return (await db.execute(
        select(func.count()).select_from(RateLimitHit).where(RateLimitHit.key == key, RateLimitHit.created_at >= since)
    )).scalar_one()


async def hit(db: AsyncSession, key: str) -> None:
    """Record one hit on `key`. The caller commits."""
    now = datetime.now(timezone.utc)
    await db.execute(delete(RateLimitHit).where(RateLimitHit.key == key, RateLimitHit.created_at < now - _KEEP))
    db.add(RateLimitHit(key=key, created_at=now))
    await db.flush()


async def clear(db: AsyncSession, key: str) -> None:
    await db.execute(delete(RateLimitHit).where(RateLimitHit.key == key))


async def allow(db: AsyncSession, key: str, *, limit: int, window: timedelta) -> bool:
    """Count this attempt and say whether it's within the limit."""
    if await count(db, key, window) >= limit:
        return False
    await hit(db, key)
    return True
