"""Questions between colleagues, as conversations that can be answered.

Lite's "Ask Sam" sent only an alert until 2026-12-27: Sam could read the
question and had nowhere to reply. Each question is now its own conversation
on the Messages page, for the person who asked and whoever was asked, and
nobody else at the club. Someone who leaves the club stops seeing it.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.models import User
from app.conversation.models import TeamQuestion, TeamQuestionMessage, TeamQuestionPerson
from app.notifications.models import Notification, NotificationType

AUDIENCE = "colleagues"
SUBJECT_LINKS = {"player": "/players/market/{id}", "offer": "/offers/{id}", "deal": "/deals/{id}"}


def link(question_id) -> str:
    return f"/messages/question/{question_id}"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _name(user: User | None) -> str:
    return user.display_label if user is not None else "A former colleague"


async def create(db: AsyncSession, *, club_id: uuid.UUID, asker: User, people: list[uuid.UUID], subject_type: str,
                 subject_id: uuid.UUID | None, player_id: uuid.UUID | None, body: str) -> TeamQuestion:
    q = TeamQuestion(club_id=club_id, asker_user_id=asker.id, subject_type=subject_type, subject_id=subject_id, player_id=player_id)
    db.add(q)
    await db.flush()
    db.add_all([TeamQuestionPerson(question_id=q.id, user_id=u) for u in dict.fromkeys([asker.id, *people])])
    db.add(TeamQuestionMessage(question_id=q.id, sender_user_id=asker.id, body=body))
    await db.flush()
    return q


async def for_person(db: AsyncSession, viewer: User, club_id: uuid.UUID, question_id: uuid.UUID | None = None) -> list[TeamQuestion]:
    """The questions this person is on at the club they're at now."""
    q = (
        select(TeamQuestion).join(TeamQuestionPerson, TeamQuestionPerson.question_id == TeamQuestion.id)
        .where(TeamQuestionPerson.user_id == viewer.id, TeamQuestion.club_id == club_id)
        .options(selectinload(TeamQuestion.player), selectinload(TeamQuestion.people).selectinload(TeamQuestionPerson.user),
                 selectinload(TeamQuestion.messages).selectinload(TeamQuestionMessage.sender))
        .execution_options(populate_existing=True)
    )
    if question_id is not None:
        q = q.where(TeamQuestion.id == question_id)
    return list((await db.execute(q)).scalars())


def audience_label(q: TeamQuestion, viewer: User) -> str:
    others = [p.user for p in q.people if p.user_id != viewer.id]
    return f"You and {_name(others[0])}" if len(others) == 1 else f"You and {len(others)} colleagues" if others else "Only you"


def messages(q: TeamQuestion, viewer: User) -> list[dict]:
    label = audience_label(q, viewer)
    return [dict(
        id=m.id, source="question", audience=AUDIENCE, audience_label=label, mine=m.sender_user_id == viewer.id,
        ours=m.sender_user_id == viewer.id, author="You" if m.sender_user_id == viewer.id else _name(m.sender),
        body=m.body, created_at=m.created_at, context="Question",
    ) for m in q.messages]


def unread(q: TeamQuestion, viewer: User) -> int:
    read_at = next((p.read_at for p in q.people if p.user_id == viewer.id), None)
    return sum(1 for m in q.messages if m.sender_user_id != viewer.id and (read_at is None or _aware(m.created_at) > _aware(read_at)))


def answered_by_another(q: TeamQuestion, viewer: User) -> bool:
    """Someone else who was asked has replied, so it isn't waiting on this one."""
    return viewer.id != q.asker_user_id and any(m.sender_user_id not in (viewer.id, q.asker_user_id) for m in q.messages)


async def mark_read(db: AsyncSession, q: TeamQuestion, viewer: User) -> None:
    me = next(p for p in q.people if p.user_id == viewer.id)
    me.read_at = max(_aware(m.created_at) for m in q.messages)
    await db.execute(update(Notification).where(
        Notification.recipient_user_id == viewer.id, Notification.is_read.is_(False), Notification.link == link(q.id),
    ).values(is_read=True))


async def reply(db: AsyncSession, q: TeamQuestion, sender: User, body: str) -> None:
    from app.notifications import service as notif_service

    db.add(TeamQuestionMessage(question_id=q.id, sender_user_id=sender.id, body=body))
    name = sender.display_label
    members = {str(u) for u in await notif_service.club_member_user_ids(db, q.club_id)}
    for p in q.people:
        if p.user_id != sender.id and str(p.user_id) in members:
            await notif_service.create_notification(
                db, recipient_user_id=p.user_id, type=NotificationType.LITE_QUESTION, message=f"{name} replied: {body[:300]}",
                link=link(q.id), related_player_id=q.player_id, title=f"{name} replied", body=body[:120],
            )
    await db.commit()


def row(q: TeamQuestion, viewer: User) -> dict:
    """The question's row on the Messages page (conversation/service._row's shape)."""
    msgs = messages(q, viewer)
    last = msgs[-1]
    mine = q.asker_user_id == viewer.id
    asker = next((p.user for p in q.people if p.user_id == q.asker_user_id), None)
    others = [p.user for p in q.people if p.user_id != viewer.id]
    # Not about a player: it goes by who it's with.
    who = _name(others[0]) if len(others) == 1 else "Your colleagues"
    subject = SUBJECT_LINKS[q.subject_type].format(id=q.subject_id) if q.subject_type in SUBJECT_LINKS else None
    return dict(
        kind="question", entity_id=q.id, link=subject, refs=[f"question/{q.id}"],
        player_id=q.player_id, player_name=q.player.name if q.player else who,
        player_photo_url=q.player.photo_url if q.player else None,
        parties=audience_label(q, viewer), status="Your question" if mine else f"Question from {_name(asker)}",
        unread=unread(q, viewer), last_author=last["author"], last_mine=last["mine"], last_at=last["created_at"],
        last_body=" ".join(last["body"].split())[:160],
    )
