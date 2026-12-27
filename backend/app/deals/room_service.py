"""TRA-81 — deal room service: versioned terms, threaded comments, attachments."""

import re
import uuid
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.models import User, UserType
from app.deals.models import Deal
from app.deals.room_models import CommentAudience, DealAttachment, DealComment, DealTermsVersion

_TERMS_FIELDS = [
    "agreed_fee", "agreed_wage_weekly", "deal_type",
    "loan_start", "loan_end", "loan_fee", "option_to_buy",
    "obligation_to_buy", "obligation_conditions", "sell_on_pct",
]

_UPLOAD_ROOT = Path(__file__).resolve().parent.parent.parent / "uploads" / "deal_attachments"
_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10MB
_ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".jpg", ".jpeg", ".png"}
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _serialize_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "value"):  # enum
        return value.value
    return value


def serialize_deal_terms(deal: Deal) -> dict:
    return {field: _serialize_value(getattr(deal, field)) for field in _TERMS_FIELDS}


# ── Authorization ─────────────────────────────────────────────────────────────


async def is_deal_participant(db: AsyncSession, deal: Deal, current_user: User, *, viewer_club_id=None,
                              viewer_club_known: bool = False) -> bool:
    """`viewer_club_id` with `viewer_club_known=True`: the caller already
    looked up the viewer's club (None for no club), so a list doesn't look
    it up again per row (TX-20)."""
    if current_user.is_superuser:
        return True

    if current_user.user_type == UserType.CLUB:
        from app.clubs import service as clubs_service
        # TRA-146: owner-or-staff — staff of the buyer/seller club are deal
        # participants too. Writes stay gated by DEAL_WRITE (TRA-151/D4), so
        # this visibility widening grants no write access to SCOUT/READONLY.
        if not viewer_club_known:
            club = await clubs_service.get_club_for_user(db, current_user.id)
            viewer_club_id = club.id if club is not None else None
        parties = {deal.buyer_club_id}
        if deal.seller_club_id:
            parties.add(deal.seller_club_id)
        return viewer_club_id is not None and viewer_club_id in parties

    if current_user.user_type == UserType.AGENT:
        from app.agents.models import AgentDealInvitation, AgentNegotiation, InvitationStatus
        from app.auth.models import AgentProfile
        result = await db.execute(select(AgentProfile).where(AgentProfile.user_id == current_user.id))
        profile = result.scalar_one_or_none()
        if profile is None:
            return False
        neg_result = await db.execute(
            select(AgentNegotiation).where(
                AgentNegotiation.deal_id == deal.id, AgentNegotiation.agent_id == profile.id
            )
        )
        if neg_result.scalar_one_or_none() is not None:
            return True
        # An invited agent must be able to view the deal room before their first
        # negotiation-terms write creates the AgentNegotiation row above —
        # otherwise they can never reach the UI that makes that write.
        inv_result = await db.execute(
            select(AgentDealInvitation).where(
                AgentDealInvitation.deal_id == deal.id,
                AgentDealInvitation.agent_id == profile.id,
                AgentDealInvitation.status != InvitationStatus.DECLINED,
            )
        )
        return inv_result.scalar_one_or_none() is not None

    if current_user.user_type == UserType.PLAYER:
        from app.auth.models import PlayerProfile
        result = await db.execute(select(PlayerProfile).where(PlayerProfile.user_id == current_user.id))
        pp = result.scalar_one_or_none()
        return pp is not None and pp.player_id == deal.player_id

    return False


async def get_viewer_club_id(db: AsyncSession, deal: Deal, current_user: User) -> uuid.UUID | None:
    """Item 8: which side (buyer/seller) the viewer's club is on, if any.

    Agents and players never resolve to a club here — they have no private
    channel of their own, only SHARED.
    """
    if current_user.user_type != UserType.CLUB:
        return None
    from app.clubs import service as clubs_service
    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        return None
    if club.id == deal.buyer_club_id:
        return deal.buyer_club_id
    if deal.seller_club_id is not None and club.id == deal.seller_club_id:
        return deal.seller_club_id
    return None


def visible_audiences(
    deal: Deal, viewer_club_id: uuid.UUID | None, is_superuser: bool
) -> list[CommentAudience]:
    """Item 8: which private channels (if any) this viewer can see, plus SHARED."""
    if is_superuser:
        return [CommentAudience.SHARED, CommentAudience.BUYER_ONLY, CommentAudience.SELLER_ONLY]
    visible = [CommentAudience.SHARED]
    if viewer_club_id is not None and viewer_club_id == deal.buyer_club_id:
        visible.append(CommentAudience.BUYER_ONLY)
    if viewer_club_id is not None and deal.seller_club_id is not None and viewer_club_id == deal.seller_club_id:
        visible.append(CommentAudience.SELLER_ONLY)
    return visible


def can_post_to_audience(
    deal: Deal, viewer_club_id: uuid.UUID | None, audience: CommentAudience, is_superuser: bool
) -> bool:
    """Item 8: can't post into a private channel that isn't your own club's."""
    if is_superuser or audience == CommentAudience.SHARED:
        return True
    if audience == CommentAudience.BUYER_ONLY:
        return viewer_club_id == deal.buyer_club_id
    if audience == CommentAudience.SELLER_ONLY:
        return viewer_club_id is not None and viewer_club_id == deal.seller_club_id
    return False


async def get_deal_participants(db: AsyncSession, deal: Deal) -> list[dict]:
    """Resolve the deal's participant directory — for the @mention picker."""
    participants: list[dict] = []

    from app.clubs import service as clubs_service
    buyer = await clubs_service.get_club_by_id(db, deal.buyer_club_id)
    if buyer:
        participants.append({"user_id": buyer.user_id, "label": f"{buyer.name} (buyer)"})
    if deal.seller_club_id:
        seller = await clubs_service.get_club_by_id(db, deal.seller_club_id)
        if seller:
            participants.append({"user_id": seller.user_id, "label": f"{seller.name} (seller)"})

    from app.agents.models import AgentNegotiation
    from app.auth.models import AgentProfile
    neg_result = await db.execute(select(AgentNegotiation).where(AgentNegotiation.deal_id == deal.id))
    neg = neg_result.scalar_one_or_none()
    if neg is not None:
        agent_result = await db.execute(select(AgentProfile).where(AgentProfile.id == neg.agent_id))
        agent = agent_result.scalar_one_or_none()
        if agent:
            participants.append({"user_id": agent.user_id, "label": f"{agent.display_name} (agent)"})

    from app.auth.models import PlayerProfile
    pp_result = await db.execute(select(PlayerProfile).where(PlayerProfile.player_id == deal.player_id))
    pp = pp_result.scalar_one_or_none()
    if pp is not None:
        participants.append({"user_id": pp.user_id, "label": "Player"})

    return participants


async def label_for_user(db: AsyncSession, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        return None
    if user.user_type == UserType.CLUB:
        from app.clubs import service as clubs_service
        # Owner-or-staff: a staff member speaks for the club, so their
        # comments/audit rows are labeled with the club's name (TRA-146).
        club = await clubs_service.get_club_for_user(db, user.id)
        return club.name if club else "Club"
    if user.user_type == UserType.AGENT:
        from app.auth.models import AgentProfile
        result = await db.execute(select(AgentProfile).where(AgentProfile.user_id == user.id))
        agent = result.scalar_one_or_none()
        return agent.display_name if agent else "Agent"
    if user.user_type == UserType.PLAYER:
        return "Player"
    return "Staff"


async def comment_label(db: AsyncSession, comment: DealComment) -> str | None:
    """Who a deal message is from, as the other parties see it: the club, by
    name, never the person at it. `comment.author_club` must be loaded."""
    if comment.author_club is not None:
        return comment.author_club.name
    return await label_for_user(db, comment.author_user_id)


# ── Versioned terms ────────────────────────────────────────────────────────────


async def create_terms_version(
    db: AsyncSession, deal: Deal, *, changed_by_user_id: uuid.UUID | None
) -> DealTermsVersion:
    last_result = await db.execute(
        select(func.max(DealTermsVersion.version_number)).where(DealTermsVersion.deal_id == deal.id)
    )
    last_version = last_result.scalar_one_or_none() or 0

    version = DealTermsVersion(
        deal_id=deal.id,
        version_number=last_version + 1,
        terms_snapshot=serialize_deal_terms(deal),
        changed_by_user_id=changed_by_user_id,
    )
    db.add(version)
    await db.flush()
    return version


async def list_terms_versions(db: AsyncSession, deal_id: uuid.UUID) -> list[DealTermsVersion]:
    result = await db.execute(
        select(DealTermsVersion)
        .where(DealTermsVersion.deal_id == deal_id)
        .order_by(DealTermsVersion.version_number.asc())
    )
    return list(result.scalars())


async def diff_versions(
    db: AsyncSession, deal_id: uuid.UUID, from_version: int | None, to_version: int | None
) -> tuple[int | None, int | None, list[dict]]:
    versions = await list_terms_versions(db, deal_id)
    if not versions:
        return None, None, []

    by_number = {v.version_number: v for v in versions}
    to_v = by_number.get(to_version) if to_version is not None else versions[-1]
    if to_v is None:
        return None, None, []

    if from_version is not None:
        from_v = by_number.get(from_version)
    else:
        idx = versions.index(to_v)
        from_v = versions[idx - 1] if idx > 0 else None

    from_snapshot = from_v.terms_snapshot if from_v else {f: None for f in _TERMS_FIELDS}
    to_snapshot = to_v.terms_snapshot

    changes = [
        {"field": field, "old_value": from_snapshot.get(field), "new_value": to_snapshot.get(field)}
        for field in _TERMS_FIELDS
        if from_snapshot.get(field) != to_snapshot.get(field)
    ]
    return (from_v.version_number if from_v else None), to_v.version_number, changes


# ── Comments ───────────────────────────────────────────────────────────────────


async def create_comment(
    db: AsyncSession,
    deal_id: uuid.UUID,
    *,
    author_user_id: uuid.UUID | None,
    body: str,
    parent_id: uuid.UUID | None,
    mentioned_user_ids: list[uuid.UUID],
    audience: CommentAudience = CommentAudience.SHARED,
    author_club_id: uuid.UUID | None = None,
) -> DealComment:
    """`author_club_id`: the club it's written for, None for an agent or the player."""
    comment = DealComment(
        deal_id=deal_id,
        parent_id=parent_id,
        author_user_id=author_user_id,
        author_club_id=author_club_id,
        body=body,
        mentioned_user_ids=[str(u) for u in mentioned_user_ids],
        audience=audience,
    )
    db.add(comment)
    await db.flush()
    return comment


async def filter_recipients_for_audience(
    db: AsyncSession, deal: Deal, recipients: set, audience: CommentAudience
) -> set:
    """Keep only users who are participants on `deal` (or superusers) and are
    allowed to read `audience`. Prevents private BUYER_ONLY / SELLER_ONLY
    comment bodies from leaking via push/in-app notifications to the other side
    or to arbitrary non-participant user IDs."""
    from app.auth.models import User

    if not recipients:
        return set()
    users = (await db.execute(select(User).where(User.id.in_(recipients)))).scalars().all()
    allowed: set = set()
    for user in users:
        if user.is_superuser:
            allowed.add(user.id)
            continue
        if not await is_deal_participant(db, deal, user):
            continue
        viewer_club_id = await get_viewer_club_id(db, deal, user)
        if audience in visible_audiences(deal, viewer_club_id, False):
            allowed.add(user.id)
    return allowed


async def comment_readers(db: AsyncSession, deal: Deal, audience: CommentAudience) -> set:
    """Who a message in this channel is for: the clubs' people who handle
    transfers (the same ones every club notification goes to) and, on a
    shared message, the agent and the player."""
    from app.agents.models import AgentDealInvitation, AgentNegotiation, InvitationStatus
    from app.auth.models import AgentProfile, PlayerProfile
    from app.notifications.models import NotificationType
    from app.notifications.service import club_recipient_user_ids

    shared = audience == CommentAudience.SHARED
    clubs = []
    if shared or audience == CommentAudience.BUYER_ONLY:
        clubs.append(deal.buyer_club_id)
    if deal.seller_club_id and (shared or audience == CommentAudience.SELLER_ONLY):
        clubs.append(deal.seller_club_id)
    readers: set = set()
    for club_id in clubs:
        readers.update(await club_recipient_user_ids(db, club_id, NotificationType.NEGOTIATION_MESSAGE))
    if shared:
        agents = select(AgentNegotiation.agent_id).where(AgentNegotiation.deal_id == deal.id).union(
            select(AgentDealInvitation.agent_id).where(
                AgentDealInvitation.deal_id == deal.id, AgentDealInvitation.status != InvitationStatus.DECLINED))
        readers.update((await db.execute(
            select(AgentProfile.user_id).where(AgentProfile.id.in_(agents)))).scalars())
        readers.update((await db.execute(
            select(PlayerProfile.user_id).where(PlayerProfile.player_id == deal.player_id))).scalars())
    return readers


async def notify_comment(
    db: AsyncSession,
    deal: Deal,
    author,
    singled_out: set,
    text: str,
    *,
    audience: CommentAudience = CommentAudience.SHARED,
) -> None:
    """Tell everyone a deal message is for, except its author. `singled_out`
    are the people it mentions or replies to: their alert says so."""
    from app.agents.negotiation_messages import sender_label
    from app.notifications import copy as push_copy
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.players.models import Player

    recipients = {uuid.UUID(str(r)) for r in await comment_readers(db, deal, audience) | set(singled_out)} - {author.id}
    recipients = await filter_recipients_for_audience(db, deal, recipients, audience)
    if not recipients:
        return
    singled_out = {uuid.UUID(str(r)) for r in singled_out}
    if audience == CommentAudience.SHARED:
        who, _, name = (await sender_label(db, author)).partition(" — ")
        sender, role = name or ("The player" if who == "Player" else who), who.lower() if name else None
    else:
        # Within one club: the colleague's own name, which only their club sees.
        sender, role = author.display_label, "your club only"
    player = (await db.execute(select(Player.name).where(Player.id == deal.player_id))).scalar_one_or_none()
    about = f"in the deal for {player}" if player else "in a deal you're part of"
    push = push_copy.negotiation_message(deal_id=deal.id, sender=sender, role=role, text=text)
    for recipient_id in recipients:
        verb = ("wrote to your club only," if audience != CommentAudience.SHARED
                else "wrote to you" if recipient_id in singled_out else "wrote")
        await notif_service.create_notification(
            db, recipient_user_id=recipient_id, type=NotificationType.NEGOTIATION_MESSAGE,
            message=f"{sender} {verb} {about}", link=f"/deals/{deal.id}",
            related_player_id=deal.player_id, **push,
        )


async def list_comments(
    db: AsyncSession, deal_id: uuid.UUID, *, visible: list[CommentAudience]
) -> list[DealComment]:
    result = await db.execute(
        select(DealComment)
        .where(DealComment.deal_id == deal_id, DealComment.audience.in_(visible))
        .options(selectinload(DealComment.author_club))
        .order_by(DealComment.created_at.asc())
    )
    return list(result.scalars())


async def get_comment(db: AsyncSession, comment_id: uuid.UUID) -> DealComment | None:
    result = await db.execute(select(DealComment).where(DealComment.id == comment_id))
    return result.scalar_one_or_none()


# ── Attachments ────────────────────────────────────────────────────────────────


class AttachmentValidationError(ValueError):
    pass


def validate_attachment(filename: str, size_bytes: int) -> str:
    """Returns a sanitized filename or raises AttachmentValidationError."""
    if size_bytes > _MAX_ATTACHMENT_BYTES:
        raise AttachmentValidationError("File exceeds the 10MB limit")
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise AttachmentValidationError(
            f"File type {ext or '(none)'} not allowed. Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}"
        )
    safe_name = _SAFE_FILENAME_RE.sub("_", Path(filename).name)
    return safe_name or "attachment"


async def save_attachment_bytes(db: AsyncSession, deal_id: uuid.UUID, safe_filename: str, content: bytes) -> str:
    """Stores the file in Postgres (TX-06) and returns its storage path."""
    from app.common import stored_files

    path = f"{deal_id}/{uuid.uuid4()}_{safe_filename}"
    await stored_files.save(db, path, content)
    return path


async def read_attachment_bytes(db: AsyncSession, storage_path: str) -> bytes | None:
    """The file, from Postgres, or from the old upload folder for files saved
    there before TX-06. None if it's gone."""
    from app.common import stored_files

    return await stored_files.read(db, storage_path, disk_root=_UPLOAD_ROOT)


async def create_attachment(
    db: AsyncSession,
    deal_id: uuid.UUID,
    *,
    uploaded_by_user_id: uuid.UUID,
    filename: str,
    content_type: str,
    size_bytes: int,
    storage_path: str,
    audience: CommentAudience = CommentAudience.SHARED,
) -> DealAttachment:
    attachment = DealAttachment(
        deal_id=deal_id,
        uploaded_by_user_id=uploaded_by_user_id,
        filename=filename,
        content_type=content_type,
        size_bytes=size_bytes,
        storage_path=storage_path,
        audience=audience,
    )
    db.add(attachment)
    await db.flush()
    return attachment


async def list_attachments(
    db: AsyncSession, deal_id: uuid.UUID, *, visible: list[CommentAudience]
) -> list[DealAttachment]:
    result = await db.execute(
        select(DealAttachment)
        .where(DealAttachment.deal_id == deal_id, DealAttachment.audience.in_(visible))
        .order_by(DealAttachment.created_at.asc())
    )
    return list(result.scalars())


async def get_attachment(db: AsyncSession, deal_id: uuid.UUID, attachment_id: uuid.UUID) -> DealAttachment | None:
    result = await db.execute(
        select(DealAttachment).where(DealAttachment.id == attachment_id, DealAttachment.deal_id == deal_id)
    )
    return result.scalar_one_or_none()
