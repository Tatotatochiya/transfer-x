"""Emails about messages nobody has read (2026-12-26 messaging review).

A message's alert waits 30 minutes (notifications/service.create_notification).
If the person still hasn't read the conversation, they get one email saying
how many messages wait and about whom, never what was said or by which club:
an inbox isn't as private as the app.

Not sent when a colleague has already answered, when they've had one about
this conversation and still haven't read it, or to agents and players (some
demo agents have addresses that look like real companies').
"""
import re
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User, UserType
from app.conversation import questions, service
from app.notifications.models import Notification

_LINK = re.compile(r"^/(enquiries|offers|deals|messages/question)/([0-9a-fA-F-]{36})")
_KIND = {"enquiries": "enquiry", "offers": "offer", "deals": "deal", "messages/question": "question"}


async def send_unread_emails(db: AsyncSession, alerts: list[Notification], now: datetime) -> int:
    """`alerts`: message alerts whose wait is over. Returns how many emails went."""
    from app.notifications import email

    groups: dict[tuple, list[Notification]] = {}
    for n in alerts:
        n.email_due_at = None
        if not n.is_read:
            groups.setdefault((n.recipient_user_id, n.link), []).append(n)
    sent = 0
    for (user_id, link), group in groups.items():
        found = await _waiting(db, user_id, link, {n.id for n in group})
        if found is None:
            continue
        to_email, count, player, path = found
        for n in group:
            n.emailed_at = now
        await db.flush()  # the next group may be the same conversation
        await email.send_unread_messages_email(to_email, count, player, path)
        sent += 1
    await db.flush()
    return sent


async def _waiting(db: AsyncSession, user_id: uuid.UUID, link: str | None, group: set) -> tuple | None:
    """(address, how many messages, player or None, page) for the email, or None for none."""
    from app.clubs.service import get_club_and_role_for_user
    from app.players.models import Player

    m = _LINK.match(link or "")
    user = await db.get(User, user_id)
    if m is None or user is None or not user.is_active or not user.email or user.user_type != UserType.CLUB:
        return None
    club, _role = await get_club_and_role_for_user(db, user_id)
    if club is None or club.house_club:
        return None
    kind, entity_id = _KIND[m.group(1)], uuid.UUID(m.group(2))
    if kind == "question":
        found = await questions.for_person(db, user, club.id, entity_id)
        if not found or questions.answered_by_another(found[0], user):
            return None
        links, player_id, count = [link], found[0].player_id, questions.unread(found[0], user)
    else:
        try:
            t = await service.resolve(db, club.id, **{f"{kind}_id": entity_id})
        except service.ConversationError:  # they've changed club, or it's gone
            return None
        links, player_id, count = service.links(t), t.player_id, len(await service.unanswered(db, t, user))
    earlier = (await db.execute(select(Notification.id).where(
        Notification.recipient_user_id == user_id, Notification.is_read.is_(False), Notification.emailed_at.is_not(None),
        Notification.link.in_(links), Notification.type.in_(service.MESSAGE_ALERTS),
    ).limit(1))).first()
    if earlier is not None or not count:
        return None
    player = await db.get(Player, player_id) if player_id else None
    return user.email, count, player.name if player else None, f"/messages/{kind}/{entity_id}"
