"""The public contact form's endpoint (marketing-page §9.2). No sign-in."""
import asyncio
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.client_ip import client_ip
from app.config import settings
from app.database import get_db
from app.marketing import rate_limit, service
from app.auth.models import User
from app.deps import get_current_superuser
from app.marketing.schemas import ContactRequestCreate, ContactRequestPage, ContactRequestResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["marketing"])


async def _email_team(subject: str, body: str) -> None:
    from app.notifications.email import _send_sync

    try:
        await asyncio.to_thread(_send_sync, settings.contact_requests_to, subject, body)
    except Exception:
        logger.exception("Couldn't email the team about a contact request")


@router.post("/public/contact-requests", status_code=status.HTTP_201_CREATED)
async def create_contact_request(
    body: ContactRequestCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A demo booking or a message for the team. 201 {"ok": true}; nothing
    stored is ever echoed back."""
    if body.website:  # the honeypot: a bot. Say thanks and keep nothing.
        return {"ok": True}
    missing = body.missing_for_kind()
    if missing:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=missing)
    digest = service.ip_hash(client_ip(request))
    if not rate_limit.allow(digest, str(body.email).lower()):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many requests")
    row = await service.create(db, body, digest)
    await db.commit()
    if settings.contact_requests_to and settings.smtp_host:
        subject, html_body = service.staff_email(row)
        asyncio.create_task(_email_team(subject, html_body))
    return {"ok": True}


# ── Admin (§9.3): superusers only ─────────────────────────────────────────────


@router.get("/admin/contact-requests", response_model=ContactRequestPage)
async def list_contact_requests(
    handled: bool | None = Query(None),
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> ContactRequestPage:
    """Demo requests and messages from the website, newest first, 50 a page."""
    rows, total = await service.list_requests(db, handled, page)
    return ContactRequestPage(items=[ContactRequestResponse.model_validate(r) for r in rows],
                              total=total, page=page, page_size=service.PAGE_SIZE)


@router.post("/admin/contact-requests/{request_id}/handled", response_model=ContactRequestResponse)
async def mark_contact_request_handled(
    request_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> ContactRequestResponse:
    row = await service.mark_handled(db, request_id, current_user.id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact request not found")
    await db.commit()
    await db.refresh(row)
    return ContactRequestResponse.model_validate(row)
