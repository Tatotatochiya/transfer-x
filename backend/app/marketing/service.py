"""Contact requests from the public marketing page (marketing-page §9)."""
import hashlib
import html
import logging
from datetime import datetime, timedelta, timezone

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.marketing.models import ContactRequest, ContactRequestKind
from app.marketing.schemas import ContactRequestCreate

logger = logging.getLogger(__name__)

RETENTION_DAYS = 365


def ip_hash(ip: str | None) -> str:
    return hashlib.sha256(f"{ip or 'unknown'}{settings.jwt_secret_key}".encode()).hexdigest()[:32]


async def create(db: AsyncSession, body: ContactRequestCreate, ip_digest: str) -> ContactRequest:
    row = ContactRequest(
        kind=body.kind, name=body.name, email=str(body.email).lower(), organisation=body.organisation,
        role=body.role, message=body.message, ip_hash=ip_digest,
    )
    db.add(row)
    await db.flush()
    logger.info("Contact request %s stored", row.id)  # never the person's details
    return row


def staff_email(row: ContactRequest) -> tuple[str, str]:
    """(subject, html body) for the team's inbox, every field escaped."""
    what = "New demo request" if row.kind == ContactRequestKind.DEMO else "New message"
    subject = f"{what}: {row.organisation}"
    fields = [("Kind", "Demo" if row.kind == ContactRequestKind.DEMO else "Get in touch"), ("Name", row.name),
              ("Email", row.email), ("Club or agency", row.organisation), ("Role", row.role or "—"),
              ("Message", row.message or "—")]
    rows = "".join(f"<tr><th align='left' style='padding:4px 12px 4px 0'>{html.escape(k)}</th>"
                   f"<td style='padding:4px 0;white-space:pre-wrap'>{html.escape(v)}</td></tr>" for k, v in fields)
    return subject, f"<p>{html.escape(what)} from the TransferEx website.</p><table>{rows}</table>"


async def purge_old(db: AsyncSession, now: datetime | None = None) -> int:
    """D8: delete requests older than a year. Returns how many."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=RETENTION_DAYS)
    result = await db.execute(delete(ContactRequest).where(ContactRequest.created_at < cutoff))
    return result.rowcount or 0


PAGE_SIZE = 50


async def list_requests(db: AsyncSession, handled: bool | None, page: int) -> tuple[list[ContactRequest], int]:
    """The admin list (§9.3): newest first, 50 a page, optionally handled or not."""
    q = select(ContactRequest)
    if handled is not None:
        q = q.where(ContactRequest.handled_at.is_not(None) if handled else ContactRequest.handled_at.is_(None))
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(
        q.order_by(ContactRequest.created_at.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
    )).scalars().all()
    return list(rows), total


async def mark_handled(db: AsyncSession, request_id: uuid.UUID, user_id: uuid.UUID) -> ContactRequest | None:
    """Mark a request handled by this admin. Marking it again keeps the first time and person."""
    row = await db.get(ContactRequest, request_id)
    if row is None:
        return None
    if row.handled_at is None:
        row.handled_at = datetime.now(timezone.utc)
        row.handled_by_user_id = user_id
        await db.flush()
    return row
