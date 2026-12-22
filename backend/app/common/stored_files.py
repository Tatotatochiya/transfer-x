"""File contents kept in Postgres (TX-06).

Deal documents used to be written to the API container's disk, which
Railway wipes on every deploy, so signed terms disappeared. Postgres has a
persistent volume, and documents are capped at 10MB, so they live in this
table. `path` is the key callers already store (e.g. a deal attachment's
`storage_path`), so moving to object storage later is a change here only.

Files written to disk before this are still read from there, and are copied
in at start-up (`import_disk_files`), so nothing on disk now is lost.
"""
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, LargeBinary, String, Uuid, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

logger = logging.getLogger(__name__)


class StoredFile(Base):
    __tablename__ = "stored_files"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    path: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


async def save(db: AsyncSession, path: str, content: bytes) -> None:
    """Store `content` under `path`. The caller commits."""
    db.add(StoredFile(path=path, content=content, size_bytes=len(content)))
    await db.flush()


async def read(db: AsyncSession, path: str, *, disk_root: Path | None = None) -> bytes | None:
    content = (await db.execute(select(StoredFile.content).where(StoredFile.path == path))).scalar_one_or_none()
    if content is not None:
        return content
    if disk_root is not None:
        f = (disk_root / path).resolve()
        if f.is_relative_to(disk_root.resolve()) and f.is_file():
            return f.read_bytes()
    return None


async def import_disk_files(db: AsyncSession, root: Path) -> int:
    """Copy files under `root` that aren't in the table yet. Returns how many."""
    if not root.is_dir():
        return 0
    have = set((await db.execute(select(StoredFile.path))).scalars())
    added = 0
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        path = f.relative_to(root).as_posix()
        if path in have:
            continue
        db.add(StoredFile(path=path, content=f.read_bytes(), size_bytes=f.stat().st_size))
        added += 1
    if added:
        await db.commit()
    return added
