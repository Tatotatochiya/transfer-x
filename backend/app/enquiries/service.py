"""Enquiries: the rules. See models.py for why they exist."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.audit import service as audit_service
from app.common.schemas import WhoseMove
from app.enquiries.models import Enquiry, EnquiryMessage, EnquiryStatus
from app.enquiries.schemas import EnquiryMessageResponse, EnquiryParty, EnquiryResponse
from app.notifications.models import NotificationType


class OfferOpen(Exception):
    """The club already has an offer in for him: write there. Its id is the message."""


def _options():
    return [
        selectinload(Enquiry.player),
        selectinload(Enquiry.from_club),
        selectinload(Enquiry.to_club),
        selectinload(Enquiry.messages),
    ]


async def get_enquiry(db: AsyncSession, enquiry_id: uuid.UUID) -> Enquiry | None:
    return (await db.execute(
        select(Enquiry).where(Enquiry.id == enquiry_id).options(*_options())
    )).scalar_one_or_none()


def _require_party(enquiry: Enquiry, club_id: uuid.UUID) -> None:
    if club_id not in (enquiry.from_club_id, enquiry.to_club_id):
        # Callers turn this into a 404: whether an enquiry exists is not a
        # third club's business.
        raise LookupError("Enquiry not found")


def whose_move(enquiry: Enquiry, viewer_club_id: uuid.UUID) -> WhoseMove:
    if enquiry.status != EnquiryStatus.OPEN:
        return WhoseMove.NEITHER
    return WhoseMove.THEIR if enquiry.last_actor_club_id == viewer_club_id else WhoseMove.YOUR


def to_response(enquiry: Enquiry, viewer_club_id: uuid.UUID, *, with_messages: bool) -> EnquiryResponse:
    """Build the response for one side. The asking club is masked from the
    owning club when anonymous — its id as well as its name, since the id
    resolves via GET /clubs/{id} (the lesson of ADR 0004)."""
    asking_view = viewer_club_id == enquiry.from_club_id
    if enquiry.is_anonymous and not asking_view:
        league = enquiry.from_club.masking_league if enquiry.from_club else None
        asking = EnquiryParty(id=None, name=f"A {league} club" if league else "An undisclosed club")
    else:
        asking = EnquiryParty(id=enquiry.from_club_id, name=enquiry.from_club.name if enquiry.from_club else "",
                              crest_url=enquiry.from_club.crest_url if enquiry.from_club else None)
    owning = EnquiryParty(id=enquiry.to_club_id, name=enquiry.to_club.name if enquiry.to_club else "",
                          crest_url=enquiry.to_club.crest_url if enquiry.to_club else None)
    messages = enquiry.messages or []
    return EnquiryResponse(
        id=enquiry.id,
        player_id=enquiry.player_id,
        player_name=enquiry.player.name if enquiry.player else None,
        player_photo_url=enquiry.player.photo_url if enquiry.player else None,
        status=enquiry.status,
        is_anonymous=enquiry.is_anonymous,
        asking_club=asking,
        owning_club=owning,
        role="asking" if asking_view else "owning",
        whose_move=whose_move(enquiry, viewer_club_id),
        created_at=enquiry.created_at,
        updated_at=enquiry.updated_at,
        offer_id=enquiry.offer_id,
        started_by_owner=enquiry.started_by_owner,
        last_message=messages[-1].body[:160] if messages else None,
        messages=[
            EnquiryMessageResponse(
                id=m.id, body=m.body, created_at=m.created_at,
                side="mine" if m.sender_club_id == viewer_club_id else "theirs",
            )
            for m in messages
        ] if with_messages else [],
    )


async def _notify(db: AsyncSession, enquiry: Enquiry, *, to_club_id: uuid.UUID, message: str, type) -> None:
    from app.notifications.service import notify_club

    await notify_club(
        db, to_club_id, type=type, message=message,
        link=f"/enquiries/{enquiry.id}", related_player_id=enquiry.player_id,
    )


async def create_enquiry(
    db: AsyncSession, *, player_id: uuid.UUID, from_club_id: uuid.UUID, body: str, is_anonymous: bool,
    actor_user_id: uuid.UUID | None = None,
) -> Enquiry:
    """Ask the club that owns a player about him. Refused for a player at a
    club outside TransferEx (no one could answer), a free agent (sign him
    instead), your own player, or when you already have an open enquiry
    about him (the existing one is returned in the error)."""
    from app.players import service as players_service
    from app.players.models import PlayerStatus

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise ValueError("Player not found")
    owner = await players_service.get_owning_club_id(db, player)
    if owner is None:
        if player.status == PlayerStatus.FREE_AGENT:
            raise ValueError("He is a free agent — sign him from his page rather than enquiring")
        raise ValueError("He plays for a club that is not on TransferEx, so no one could answer an enquiry")
    if owner == from_club_id:
        raise ValueError("He is your own player")
    from app.clubs import service as clubs_service

    await clubs_service.check_playable(db, owner, theirs=True)
    await clubs_service.check_playable(db, from_club_id)
    from app.sales import service as sales_service

    await sales_service.check_buyer_not_excluded(db, player_id, from_club_id)
    existing = (await db.execute(
        select(Enquiry).where(
            Enquiry.player_id == player_id,
            Enquiry.from_club_id == from_club_id,
            Enquiry.status == EnquiryStatus.OPEN,
        # Two can be open, one of them hidden: the one like this comes first.
        ).order_by(case((Enquiry.is_anonymous == is_anonymous, 0), else_=1))
    )).scalars().first()
    if existing is not None:
        raise FileExistsError(str(existing.id))
    # An open offer has the conversation already. Not when only one of the two
    # is anonymous: those are kept apart (conversation/service._side_of).
    from app.offers import service as offers_service

    offer = await offers_service.get_active_offer_for_buyer(db, player_id, from_club_id)
    if offer is not None and bool(offer.is_anonymous) == is_anonymous:
        raise OfferOpen(str(offer.id))

    enquiry = Enquiry(
        player_id=player_id, from_club_id=from_club_id, to_club_id=owner,
        is_anonymous=is_anonymous, last_actor_club_id=from_club_id,
    )
    db.add(enquiry)
    await db.flush()
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender_club_id=from_club_id, sender_user_id=actor_user_id, body=body.strip()))
    await db.flush()
    await audit_service.emit(
        db, entity_type="ENQUIRY", entity_id=enquiry.id, action="ENQUIRY_CREATED",
        actor_user_id=actor_user_id, payload={"player_id": str(player_id), "anonymous": is_anonymous},
        description="Enquiry sent",
    )
    await _notify(
        db, enquiry, to_club_id=owner, type=NotificationType.ENQUIRY_RECEIVED,
        message=f"An enquiry about {player.name}",
    )
    return enquiry


# A club that has closed the matter isn't asked again about him straight away.
APPROACH_AGAIN_AFTER = timedelta(days=30)


async def create_approach(
    db: AsyncSession, *, player_id: uuid.UUID, owner_club_id: uuid.UUID, to_club_id: uuid.UUID, body: str,
    actor_user_id: uuid.UUID | None = None,
) -> Enquiry:
    """The player's club asks another whether it wants him. An enquiry like
    any other from then on, with the other club as the possible buyer.

    Says nothing about an anonymous enquiry or offer that club may have open:
    refusing because of one would name it."""
    from app.clubs import service as clubs_service
    from app.deals.models import Deal, DealStatus
    from app.offers.models import Offer, OfferStatus
    from app.players import service as players_service
    from app.sales import service as sales_service

    player = await players_service.get_player_by_id(db, player_id)
    if player is None or await players_service.get_owning_club_id(db, player) != owner_club_id:
        raise ValueError("He isn't your player")
    club = await clubs_service.get_club_by_id(db, to_club_id)
    if club is None or club.id == owner_club_id:
        raise ValueError("Choose another club")
    await clubs_service.check_playable(db, owner_club_id)
    if not club.playable:
        raise ValueError(f"{club.name} isn't taking part in transfers on TransferEx this season.")
    sale = await sales_service.get_open_sale_for_player(db, player_id)
    if sale is not None and sales_service.excludes(sale, club):
        raise ValueError(f"His listing keeps him from {club.name}. Change the listing first.")
    if (await db.execute(select(Deal.id).where(
        Deal.player_id == player_id, Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION])).limit(1))).first():
        raise ValueError("He's already in a deal")

    offer_id = (await db.execute(select(Offer.id).where(
        Offer.player_id == player_id, Offer.from_club_id == to_club_id, Offer.to_club_id == owner_club_id,
        Offer.is_anonymous.is_(False), Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED])).limit(1))).scalar_one_or_none()
    if offer_id is not None:
        raise OfferOpen(str(offer_id))
    named = list((await db.execute(select(Enquiry).where(
        Enquiry.player_id == player_id, Enquiry.from_club_id == to_club_id, Enquiry.to_club_id == owner_club_id,
        Enquiry.is_anonymous.is_(False)))).scalars())
    for e in named:
        if e.status == EnquiryStatus.OPEN:
            raise FileExistsError(str(e.id))
    closed = [e.updated_at if e.updated_at.tzinfo else e.updated_at.replace(tzinfo=timezone.utc)
              for e in named if e.started_by_owner and e.offer_id is None]
    if closed and max(closed) + APPROACH_AGAIN_AFTER > datetime.now(timezone.utc):
        again = max(closed) + APPROACH_AGAIN_AFTER
        raise ValueError(f"Your last message to {club.name} about him was closed. You can ask again from {again.day} {again:%B}.")

    enquiry = Enquiry(player_id=player_id, from_club_id=to_club_id, to_club_id=owner_club_id, is_anonymous=False,
                      started_by_owner=True, last_actor_club_id=owner_club_id)
    db.add(enquiry)
    await db.flush()
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender_club_id=owner_club_id, sender_user_id=actor_user_id, body=body.strip()))
    await db.flush()
    await audit_service.emit(
        db, entity_type="ENQUIRY", entity_id=enquiry.id, action="ENQUIRY_CREATED", actor_user_id=actor_user_id,
        payload={"player_id": str(player_id), "started_by_owner": True}, description=f"Asked {club.name} about him",
    )
    owner = await clubs_service.get_club_by_id(db, owner_club_id)
    await _notify(db, enquiry, to_club_id=to_club_id, type=NotificationType.ENQUIRY_RECEIVED,
                  message=f"{owner.name} asks if you'd be interested in {player.name}")
    return enquiry


async def add_message(
    db: AsyncSession, enquiry: Enquiry, *, sender_club_id: uuid.UUID, body: str,
    actor_user_id: uuid.UUID | None = None,
) -> Enquiry:
    _require_party(enquiry, sender_club_id)
    if enquiry.status != EnquiryStatus.OPEN:
        raise ValueError("This enquiry is closed")
    db.add(EnquiryMessage(enquiry_id=enquiry.id, sender_club_id=sender_club_id, sender_user_id=actor_user_id, body=body.strip()))
    enquiry.last_actor_club_id = sender_club_id
    await db.flush()
    other = enquiry.to_club_id if sender_club_id == enquiry.from_club_id else enquiry.from_club_id
    player = enquiry.player.name if enquiry.player else "the player"
    await _notify(
        db, enquiry, to_club_id=other, type=NotificationType.ENQUIRY_REPLIED,
        message=f"A reply about {player}",
    )
    await audit_service.emit(
        db, entity_type="ENQUIRY", entity_id=enquiry.id, action="ENQUIRY_MESSAGE",
        actor_user_id=actor_user_id, description="Enquiry message",
    )
    return enquiry


async def close_enquiry(
    db: AsyncSession, enquiry: Enquiry, *, club_id: uuid.UUID, actor_user_id: uuid.UUID | None = None,
) -> Enquiry:
    _require_party(enquiry, club_id)
    if enquiry.status == EnquiryStatus.CLOSED:
        raise ValueError("This enquiry is already closed")
    enquiry.status = EnquiryStatus.CLOSED
    await db.flush()
    await audit_service.emit(
        db, entity_type="ENQUIRY", entity_id=enquiry.id, action="ENQUIRY_CLOSED",
        actor_user_id=actor_user_id, description="Enquiry closed",
    )
    if enquiry.started_by_owner and club_id == enquiry.from_club_id:
        # The answer to "would you be interested?", so the club that asked hears it.
        player = enquiry.player.name if enquiry.player else "the player"
        await _notify(db, enquiry, to_club_id=enquiry.to_club_id, type=NotificationType.ENQUIRY_REPLIED,
                      message=f"{enquiry.from_club.name} closed your message about {player}")
    return enquiry


async def close_for_offer(db: AsyncSession, offer, *, accepted: bool = False, actor_user_id: uuid.UUID | None = None) -> None:
    """The buyer's enquiry about this player became this offer: the talk goes
    on there, so the enquiry stops asking for an answer.

    A named enquiry isn't closed by an anonymous offer, nor the reverse: the
    seller would see one go as the other came, and know who the hidden club
    is. Those wait until the offer is accepted, which names the buyer anyway."""
    if offer.to_club_id is None:
        return
    q = select(Enquiry).where(
        Enquiry.player_id == offer.player_id, Enquiry.from_club_id == offer.from_club_id,
        Enquiry.to_club_id == offer.to_club_id, Enquiry.status == EnquiryStatus.OPEN,
    )
    if not accepted:
        q = q.where(Enquiry.is_anonymous == bool(offer.is_anonymous))
    for enquiry in (await db.execute(q)).scalars():
        enquiry.status = EnquiryStatus.CLOSED
        enquiry.offer_id = offer.id
        await audit_service.emit(
            db, entity_type="ENQUIRY", entity_id=enquiry.id, action="ENQUIRY_CLOSED", actor_user_id=actor_user_id,
            payload={"offer_id": str(offer.id)}, description="Enquiry closed: an offer followed it",
        )
    await db.flush()


async def list_enquiries(db: AsyncSession, club_id: uuid.UUID, *, box: str | None = None) -> list[Enquiry]:
    q = select(Enquiry).options(*_options())
    if box == "received":
        q = q.where(Enquiry.to_club_id == club_id)
    elif box == "sent":
        q = q.where(Enquiry.from_club_id == club_id)
    else:
        q = q.where(or_(Enquiry.to_club_id == club_id, Enquiry.from_club_id == club_id))
    return list((await db.execute(q.order_by(Enquiry.updated_at.desc()).limit(200))).scalars())
