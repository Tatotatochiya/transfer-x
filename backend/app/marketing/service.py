"""Contact requests from the public marketing page (marketing-page §9)."""
import hashlib
import html
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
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
