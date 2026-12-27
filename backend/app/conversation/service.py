"""One conversation per transfer (Phase 3, product ADR 0008).

A transfer is a player moving from one club to another: the enquiry, the
offers and the deal between the same two clubs about the same player. Each
of those kept its own messages, with its own visibility rules:

- enquiry and offer messages: between the two clubs;
- deal-room comments: everyone on the deal (both clubs, the agent, the
  player), or one club only;
- the agent negotiation's club thread: the buying club and the agent.

This module reads all of them as one conversation, in order, filtered by
those same rules and with an anonymous buyer masked the same way. While a
buyer is hidden, what it said by name is a separate conversation: side by
side, the two would name it (`_side_of`). Posting
goes through each system's own function, so its notifications, audit and
permission checks are unchanged. The storage stays where it is until the
old pages are retired (ADR 0008, decision 4).
"""
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.models import User, UserType
from app.conversation.models import ConversationRead
from app.common.masking import buyer_is_masked, masked_name
from app.deals.models import Deal, DealStage, DealStatus, DealType
from app.enquiries.models import Enquiry, EnquiryMessage, EnquiryStatus
from app.notifications.models import Notification
from app.notifications.service import MESSAGE_ALERTS, is_message_alert
from app.offers.models import Offer, OfferMessage, OfferStatus

# Who can read a message, in the words the app shows.
AUDIENCE_LABEL = {
    "both_clubs": "Both clubs",
    "deal_everyone": "Both clubs, the agent and the player",
    "our_club": "Only your club",
    "with_agent": "Your club and the agent",
}


class ConversationError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass
class Transfer:
    player_id: uuid.UUID
    buyer_club_id: uuid.UUID
    seller_club_id: uuid.UUID | None
    viewer_club_id: uuid.UUID | None
    enquiries: list = field(default_factory=list)
    offers: list = field(default_factory=list)
    deals: list = field(default_factory=list)
    hidden: bool = False  # the conversation the buyer had while hidden (see _side_of)
    # "agent" or "player": see representatives.py, which also sets `negotiations` (by deal).
    viewer: str = "club"
    negotiations: dict = field(default_factory=dict)

    @property
    def viewer_is_buyer(self) -> bool:
        return str(self.viewer_club_id) == str(self.buyer_club_id)

    @property
    def live_deal(self):
        live = [d for d in self.deals if d.status != DealStatus.COLLAPSED]
        return live[-1] if live else None

    @property
    def open_offer(self):
        live = [o for o in self.offers if o.status in (OfferStatus.SENT, OfferStatus.COUNTERED)]
        return live[-1] if live else None

    @property
    def open_enquiry(self):
        live = [e for e in self.enquiries if e.status == EnquiryStatus.OPEN]
        return live[-1] if live else None


def _aware(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def resolve(
    db: AsyncSession, viewer_club_id: uuid.UUID, *,
    offer_id: uuid.UUID | None = None, deal_id: uuid.UUID | None = None, enquiry_id: uuid.UUID | None = None,
) -> Transfer:
    """The transfer around one enquiry, offer or deal, for one of its two clubs."""
    if deal_id:
        anchor = await db.get(Deal, deal_id)
        key = anchor and (anchor.player_id, anchor.buyer_club_id, anchor.seller_club_id)
    elif offer_id:
        anchor = await db.get(Offer, offer_id)
        key = anchor and (anchor.player_id, anchor.from_club_id, anchor.to_club_id)
    elif enquiry_id:
        anchor = await db.get(Enquiry, enquiry_id)
        key = anchor and (anchor.player_id, anchor.from_club_id, anchor.to_club_id)
    else:
        raise ConversationError(422, "Say which enquiry, offer or deal")
    if not key:
        raise ConversationError(404, "Not found")
    player_id, buyer, seller = key
    if str(viewer_club_id) not in {str(buyer), str(seller)}:
        raise ConversationError(403, "Not a party to this transfer")

    def same(col_player, col_buyer, col_seller):
        conds = [col_player == player_id, col_buyer == buyer]
        conds.append(col_seller == seller if seller is not None else col_seller.is_(None))
        return conds

    t = Transfer(player_id=player_id, buyer_club_id=buyer, seller_club_id=seller, viewer_club_id=viewer_club_id)
    t.enquiries, t.offers, t.deals = await _items(db, same)
    return _side_of(t, _hidden(anchor, t))


async def _items(db: AsyncSession, where) -> tuple[list, list, list]:
    """The enquiries, sent offers and deals matching `where(player, buyer,
    seller columns)`, oldest first, with what reading their messages needs.

    Fresh rows every time: after a post, this session may still hold the
    offer or enquiry with its messages as they were before it."""
    fresh = {"populate_existing": True}
    enquiries = (await db.execute(
        select(Enquiry).where(*where(Enquiry.player_id, Enquiry.from_club_id, Enquiry.to_club_id))
        .options(selectinload(Enquiry.messages).selectinload(EnquiryMessage.sender), selectinload(Enquiry.from_club), selectinload(Enquiry.to_club))
        .order_by(Enquiry.created_at).execution_options(**fresh)
    )).scalars()
    offers = (await db.execute(
        select(Offer).where(*where(Offer.player_id, Offer.from_club_id, Offer.to_club_id), Offer.status != OfferStatus.DRAFT)
        .options(selectinload(Offer.messages).selectinload(OfferMessage.sender_club),
                 selectinload(Offer.messages).selectinload(OfferMessage.sender),
                 selectinload(Offer.from_club), selectinload(Offer.to_club))
        .order_by(Offer.created_at).execution_options(**fresh)
    )).scalars()
    deals = (await db.execute(
        select(Deal).where(*where(Deal.player_id, Deal.buyer_club_id, Deal.seller_club_id))
        .options(selectinload(Deal.buyer_club), selectinload(Deal.seller_club))
        .order_by(Deal.created_at).execution_options(**fresh)
    )).scalars()
    return list(enquiries), list(offers), list(deals)


def _hidden(item, t: Transfer) -> bool:
    """Whether the buyer said this while hidden from the seller. A deal names
    the buyer, so everything from before one no longer counts as hidden."""
    if isinstance(item, Deal):
        return False
    if isinstance(item, Offer) and not buyer_is_masked(item, t.seller_club_id):
        return False
    return bool(item.is_anonymous) and not any(_aware(d.created_at) >= _aware(item.created_at) for d in t.deals)


def _side_of(t: Transfer, hidden: bool) -> Transfer:
    """One of the transfer's two conversations: what the buyer said while
    hidden, or everything said by name. Together they would tell the seller
    who the hidden club is. Both clubs get the same split, so a reply never
    lands in a conversation the other club isn't looking at."""
    return replace(
        t, hidden=hidden,
        enquiries=[e for e in t.enquiries if _hidden(e, t) == hidden],
        offers=[o for o in t.offers if _hidden(o, t) == hidden],
        deals=[] if hidden else t.deals,
    )


async def _negotiation_for(db: AsyncSession, deal):
    from app.agents.models import AgentNegotiation

    return (await db.execute(
        select(AgentNegotiation).where(AgentNegotiation.deal_id == deal.id)
        .order_by(AgentNegotiation.created_at.desc()).limit(1)
    )).scalar_one_or_none()


async def messages(db: AsyncSession, t: Transfer, viewer: User) -> list[dict]:
    return (await messages_for(db, [t], viewer))[0]


async def messages_for(db: AsyncSession, transfers: list[Transfer], viewer: User) -> list[list[dict]]:
    """Each transfer's messages that the viewer's club may read, oldest first.
    The one place that decides it, for an open conversation and the Messages
    page alike; all the transfers' messages come in the same few queries.

    `mine`: the viewer wrote it. `ours`: their club did. A colleague is named
    to their own club only; the other club sees the club."""
    if transfers and transfers[0].viewer != "club":
        from app.conversation import representatives

        return await representatives.messages_for(db, transfers, viewer)
    from app.agents.models import AgentNegotiation, NegotiationMessage, NegotiationThread
    from app.agents.negotiation_messages import sender_label
    from app.deals import room_service
    from app.deals.room_models import CommentAudience, DealComment

    deals = {d.id: (d, t) for t in transfers for d in t.deals}
    comments: dict[uuid.UUID, list] = {}
    agent_messages: dict[uuid.UUID, list] = {}
    colleagues: set[str] = set()
    if deals:
        for c in (await db.execute(
            select(DealComment).where(DealComment.deal_id.in_(deals))
            .options(selectinload(DealComment.author), selectinload(DealComment.author_club)).order_by(DealComment.created_at)
        )).scalars():
            deal, t = deals[c.deal_id]
            if c.audience in room_service.visible_audiences(deal, t.viewer_club_id, False):
                comments.setdefault(c.deal_id, []).append(c)
        # The commission talks: the buying club's and the agent's, never the
        # selling club's (agents/negotiation_messages.resolve_allowed_threads).
        buying = [deal_id for deal_id, (_, t) in deals.items() if t.viewer_is_buyer]
        if buying:
            for m, deal_id in (await db.execute(
                select(NegotiationMessage, AgentNegotiation.deal_id)
                .join(AgentNegotiation, AgentNegotiation.id == NegotiationMessage.negotiation_id)
                .where(AgentNegotiation.deal_id.in_(buying), NegotiationMessage.thread == NegotiationThread.CLUB_SIDE)
                .options(selectinload(NegotiationMessage.sender)).order_by(NegotiationMessage.created_at)
            )).all():
                agent_messages.setdefault(deal_id, []).append(m)
        if comments:
            from app.notifications import service as notif_service

            colleagues = {str(u) for u in await notif_service.club_member_user_ids(db, transfers[0].viewer_club_id)}

    names: dict[tuple, str] = {}

    def our_author(sender) -> str:
        """A message from the viewer's own club; before 0137 nobody was recorded."""
        if sender is None:
            return "Your club"
        return "You" if is_viewer(sender.id) else sender.display_label

    async def comment_author(c) -> str:
        key = ("deal", c.author_club_id, c.author_user_id)
        if key not in names:
            names[key] = await room_service.comment_label(db, c) or "Someone"
        return names[key]

    async def agent_thread_author(m) -> str:
        key = ("agent", m.sender_user_id)
        if key not in names:
            names[key] = (await sender_label(db, m.sender) if m.sender else "Someone").replace(" — ", ": ")
        return names[key]

    def is_viewer(user_id) -> bool:
        return user_id is not None and str(user_id) == str(viewer.id)

    result = []
    for t in transfers:
        out: list[dict] = []
        me = str(t.viewer_club_id)
        for e in t.enquiries:
            for m in e.messages or []:
                ours = str(m.sender_club_id) == me
                if ours:
                    who = our_author(m.sender)
                elif str(m.sender_club_id) == str(e.from_club_id) and e.is_anonymous:
                    who = masked_name(e.from_club)
                else:
                    club = e.from_club if str(m.sender_club_id) == str(e.from_club_id) else e.to_club
                    who = club.name if club else "The other club"
                out.append(dict(id=m.id, source="enquiry", audience="both_clubs", author=who, mine=ours and is_viewer(m.sender_user_id), ours=ours,
                                body=m.body, created_at=m.created_at, context="Enquiry", anonymous=bool(e.is_anonymous)))
        for o in t.offers:
            for m in o.messages or []:
                ours = str(m.sender_club_id) == me
                if ours:
                    who = our_author(m.sender)
                elif str(m.sender_club_id) == str(o.from_club_id) and buyer_is_masked(o, t.viewer_club_id):
                    who = masked_name(o.from_club)
                else:
                    who = m.sender_club.name if m.sender_club else "The other club"
                out.append(dict(id=m.id, source="offer", audience="both_clubs", author=who, mine=ours and is_viewer(m.sender_user_id), ours=ours,
                                body=m.body, created_at=m.created_at, context="Offer", anonymous=bool(o.is_anonymous)))
        for d in t.deals:
            for c in comments.get(d.id, []):
                ours = str(c.author_club_id) == me if c.author_club_id else str(c.author_user_id) in colleagues
                out.append(dict(
                    id=c.id, source="deal", mine=is_viewer(c.author_user_id), ours=ours,
                    author=our_author(c.author) if ours else await comment_author(c),
                    body=c.body, created_at=c.created_at, context="Deal",
                    audience="deal_everyone" if c.audience == CommentAudience.SHARED else "our_club",
                ))
            for m in agent_messages.get(d.id, []):
                ours = m.sender is not None and m.sender.user_type == UserType.CLUB
                out.append(dict(id=m.id, source="agent", audience="with_agent", mine=is_viewer(m.sender_user_id), ours=ours,
                                author=our_author(m.sender) if ours else await agent_thread_author(m),
                                body=m.body, created_at=m.created_at, context="Agent negotiation"))
        out.sort(key=lambda m: _aware(m["created_at"]))
        for m in out:
            m["audience_label"] = AUDIENCE_LABEL[m["audience"]]
        result.append(out)
    return result


async def post_options(db: AsyncSession, t: Transfer) -> list[str]:
    """Who the viewer can write to now, most open first. Empty once nothing
    is live (every enquiry closed, no open offer, no live deal)."""
    if t.viewer != "club":
        from app.conversation import representatives

        return await representatives.post_options(db, t)
    deal = t.live_deal
    if deal is not None:
        opts = ["deal_everyone", "our_club"]
        if t.viewer_is_buyer and await _negotiation_for(db, deal) is not None:
            opts.append("with_agent")
        return opts
    if t.open_offer is not None or t.open_enquiry is not None:
        return ["both_clubs"]
    return []


async def post(db: AsyncSession, t: Transfer, user: User, club, *, audience: str, body: str,
               mentioned_user_ids: list | None = None) -> None:
    """Write through the system that owns this audience right now."""
    from app.clubs.capabilities import Capability, ensure_club_capability

    body = body.strip()
    if not body:
        raise ConversationError(422, "Write a message first")
    if audience not in await post_options(db, t):
        raise ConversationError(409, "You can't write to that audience on this transfer now")

    # Mentions only where everyone mentioned can read the message.
    mentioned = []
    if audience == "deal_everyone" and mentioned_user_ids:
        from app.deals import room_service

        allowed = {str(p["user_id"]) for p in await room_service.get_deal_participants(db, t.live_deal)}
        mentioned = [m for m in mentioned_user_ids if str(m) in allowed]
    if t.viewer != "club":
        from app.conversation import representatives

        return await representatives.post(db, t, user, audience=audience, body=body, mentioned=mentioned)

    if audience == "both_clubs":
        await ensure_club_capability(db, user, Capability.MARKET_WRITE)
        offer = t.open_offer
        if offer is not None:
            from app.offers import actions

            try:
                await actions.add_message(db, user, club, offer, body)
            except actions.OfferActionError as exc:
                raise ConversationError(exc.status_code, str(exc.detail))
            return
        from app.enquiries import service as enquiries_service

        enquiry = await enquiries_service.get_enquiry(db, t.open_enquiry.id)
        try:
            await enquiries_service.add_message(db, enquiry, sender_club_id=club.id, body=body, actor_user_id=user.id)
            await db.commit()
        except ValueError as exc:
            await db.rollback()
            raise ConversationError(400, str(exc))
        return

    await ensure_club_capability(db, user, Capability.DEAL_WRITE)
    deal = t.live_deal
    if audience in ("deal_everyone", "our_club"):
        from app.deals import room_service
        from app.deals.room_models import CommentAudience

        private = CommentAudience.BUYER_ONLY if t.viewer_is_buyer else CommentAudience.SELLER_ONLY
        channel = CommentAudience.SHARED if audience == "deal_everyone" else private
        await room_service.create_comment(
            db, deal.id, author_user_id=user.id, body=body, parent_id=None, mentioned_user_ids=mentioned,
            audience=channel, author_club_id=club.id,
        )
        await room_service.notify_comment(db, deal, user, set(mentioned), body, audience=channel)
        await db.commit()
        return

    # with_agent: the negotiation's club thread, which the agent is told about.
    from app.agents import negotiation_messages
    from app.agents.models import NegotiationThread

    neg = await _negotiation_for(db, deal)
    await negotiation_messages.create_message(
        db, negotiation_id=neg.id, thread=NegotiationThread.CLUB_SIDE, sender_user_id=user.id, body=body,
    )
    await negotiation_messages.notify_counterparty(
        db, negotiation=neg, deal=deal, thread=NegotiationThread.CLUB_SIDE, sender=user, text=body,
    )
    await db.commit()


# ── Unread ────────────────────────────────────────────────────────────────────

# Someone who has never opened a conversation (every conversation, the day
# this shipped) counts only the last fortnight as unread, not its history.
UNREAD_WINDOW = timedelta(days=14)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def _read_marks(db: AsyncSession, viewer: User, player_id: uuid.UUID | None = None) -> dict[tuple, datetime]:
    q = select(ConversationRead).where(ConversationRead.user_id == viewer.id)
    if player_id is not None:
        q = q.where(ConversationRead.player_id == player_id)
    rows = (await db.execute(q)).scalars()
    return {(str(r.player_id), str(r.buyer_club_id), r.anonymous): _aware(r.read_at) for r in rows}


def _unread_messages(t: Transfer, msgs: list[dict], marks: dict[tuple, datetime]) -> list[dict]:
    """What the viewer hasn't read. A colleague's message to the other club
    isn't news before a deal; on a deal everyone is told of each message."""
    never = datetime.now(timezone.utc) - UNREAD_WINDOW
    since = {a: marks.get((str(t.player_id), str(t.buyer_club_id), a), never) for a in (False, True)}
    return [m for m in msgs
            if not (m["mine"] or (m["ours"] and m["source"] in ("enquiry", "offer")))
            and _aware(m["created_at"]) > since[m.get("anonymous", False)]]


def _unread(t: Transfer, msgs: list[dict], marks: dict[tuple, datetime]) -> int:
    return len(_unread_messages(t, msgs, marks))


async def unanswered(db: AsyncSession, t: Transfer, viewer: User) -> list[dict]:
    """What the viewer hasn't read and nobody at their club has answered since:
    what's worth an email. A note within the club always is."""
    msgs = await messages(db, t, viewer)
    answered = max((_aware(m["created_at"]) for m in msgs if m["ours"] and m["audience"] != "our_club"), default=None)
    return [m for m in _unread_messages(t, msgs, await _read_marks(db, viewer, t.player_id))
            if m["audience"] == "our_club" or answered is None or _aware(m["created_at"]) > answered]


async def unread_count(db: AsyncSession, t: Transfer, viewer: User, msgs: list[dict]) -> int:
    """Messages the viewer didn't write, since they last read this
    conversation: the other club's, and on deal messages a colleague's too."""
    return _unread(t, msgs, await _read_marks(db, viewer, t.player_id))


async def mark_read(db: AsyncSession, t: Transfer, viewer: User) -> None:
    """Read up to the newest message the viewer can see. Its own timestamp,
    not the app's clock, so a message written a moment later is never
    hidden by a clock difference between the app and the database."""
    msgs = await messages(db, t, viewer)
    newest: dict[bool, datetime] = {}
    for m in msgs:
        key = m.get("anonymous", False)
        newest[key] = max(newest.get(key, _aware(m["created_at"])), _aware(m["created_at"]))
    for anonymous, at in newest.items():
        row = await db.get(ConversationRead, (viewer.id, t.player_id, t.buyer_club_id, anonymous))
        if row is None:
            db.add(ConversationRead(user_id=viewer.id, player_id=t.player_id, buyer_club_id=t.buyer_club_id,
                                    anonymous=anonymous, read_at=at))
        else:
            row.read_at = at
    await _mark_alerts_read(db, t, viewer)


def links(t: Transfer) -> list[str]:
    """The pages this conversation's alerts link to."""
    return ([f"/enquiries/{e.id}" for e in t.enquiries] + [f"/offers/{o.id}" for o in t.offers]
            + [f"/deals/{d.id}" for d in t.deals])


async def _mark_alerts_read(db: AsyncSession, t: Transfer, viewer: User) -> None:
    """The alerts that said these messages had come, so nobody has to clear
    the same news twice. Other news about the same offer or deal stays unread."""
    alerts = (await db.execute(select(Notification).where(
        Notification.recipient_user_id == viewer.id, Notification.is_read.is_(False),
        Notification.link.in_(links(t)), Notification.type.in_(MESSAGE_ALERTS),
    ))).scalars().all()
    ids = [n.id for n in alerts if is_message_alert(n.type, n.actions_json)]
    if ids:
        await db.execute(update(Notification).where(Notification.id.in_(ids)).values(is_read=True))


# ── Every conversation (the Messages page) ────────────────────────────────────

LIST_LIMIT = 500
_OFFER_STATUS = {
    OfferStatus.SENT: "Offer open", OfferStatus.COUNTERED: "Offer countered", OfferStatus.ACCEPTED: "Offer accepted",
    OfferStatus.REJECTED: "Offer rejected", OfferStatus.WITHDRAWN: "Offer withdrawn", OfferStatus.EXPIRED: "Offer expired",
}
_STAGE_STATUS = {
    DealStage.AGREEMENT: "Fee agreed", DealStage.AGENT_NEGOTIATION: "Agent commission",
    DealStage.PERSONAL_TERMS: "Personal terms", DealStage.PAPERWORK: "Paperwork", DealStage.CONFIRMED: "Paperwork",
    DealStage.COMPLETED: "Transfer complete",
}


async def _all_transfers(db: AsyncSession, club_id: uuid.UUID | None, viewer: User) -> list[Transfer]:
    """Every conversation the club is in: one per transfer, or two where the
    buyer has written both by name and while hidden. With no club, an agent's
    or a player's own deals."""
    if club_id is None:
        from app.conversation import representatives

        return await representatives.transfers(db, viewer)
    enquiries, offers, deals = await _items(db, lambda _player, buyer, seller: [or_(buyer == club_id, seller == club_id)])
    whole: dict[tuple, Transfer] = {}

    def of(player, buyer, seller) -> Transfer:
        return whole.setdefault((player, buyer, seller), Transfer(
            player_id=player, buyer_club_id=buyer, seller_club_id=seller, viewer_club_id=club_id))

    for e in enquiries:
        of(e.player_id, e.from_club_id, e.to_club_id).enquiries.append(e)
    for o in offers:
        of(o.player_id, o.from_club_id, o.to_club_id).offers.append(o)
    for d in deals:
        of(d.player_id, d.buyer_club_id, d.seller_club_id).deals.append(d)
    sides = [_side_of(t, hidden) for t in whole.values() for hidden in (False, True)]
    return [t for t in sides if t.enquiries or t.offers or t.deals]


async def _questions(db: AsyncSession, club_id: uuid.UUID | None, viewer: User) -> list:
    from app.conversation import questions

    return await questions.for_person(db, viewer, club_id) if club_id is not None else []


async def unread_conversations(db: AsyncSession, club_id: uuid.UUID | None, viewer: User) -> int:
    """How many conversations have something new for the viewer: the menu's count."""
    from app.conversation import questions

    transfers = await _all_transfers(db, club_id, viewer)
    marks = await _read_marks(db, viewer)
    asked = sum(1 for q in await _questions(db, club_id, viewer) if questions.unread(q, viewer))
    return asked + sum(1 for t, msgs in zip(transfers, await messages_for(db, transfers, viewer)) if _unread(t, msgs, marks))


async def list_conversations(db: AsyncSession, club_id: uuid.UUID | None, viewer: User) -> dict:
    """The Messages page: every conversation with something said in it, newest first."""
    from app.conversation import questions
    from app.players.models import Player

    transfers = await _all_transfers(db, club_id, viewer)
    marks = await _read_marks(db, viewer)
    rows = [(t, msgs) for t, msgs in zip(transfers, await messages_for(db, transfers, viewer)) if msgs]
    players = {p.id: p for p in (await db.execute(
        select(Player).where(Player.id.in_({t.player_id for t, _ in rows})))).scalars()} if rows else {}
    items = [_row(t, msgs, players.get(t.player_id), marks) for t, msgs in rows]
    items += [questions.row(q, viewer) for q in await _questions(db, club_id, viewer)]
    items.sort(key=lambda i: _aware(i["last_at"]), reverse=True)
    return {"total": len(items), "items": items[:LIST_LIMIT]}


def _row(t: Transfer, msgs: list[dict], player, marks: dict[tuple, datetime]) -> dict:
    # Opens at its furthest point: the live deal, offer or enquiry, else the last of them.
    items = sorted([*t.enquiries, *t.offers, *t.deals], key=lambda i: _aware(i.created_at))
    anchor = t.live_deal or t.open_offer or t.open_enquiry or items[-1]
    kind = _kind(anchor)
    if kind == "deal":
        status = "Deal collapsed" if anchor.status == DealStatus.COLLAPSED else _STAGE_STATUS[anchor.stage]
    elif kind == "offer":
        status = _OFFER_STATUS[anchor.status]
    else:
        status = "Enquiry open" if anchor.status == EnquiryStatus.OPEN else "Enquiry closed"
    buyer = anchor.buyer_club if kind == "deal" else anchor.from_club
    seller = anchor.seller_club if kind == "deal" else anchor.to_club
    other = seller if t.viewer_is_buyer else buyer
    masked = t.hidden and not t.viewer_is_buyer
    last = msgs[-1]
    if t.viewer != "club":  # on neither club's side, so both are named
        whose = dict(parties=f"{seller.name} to {buyer.name}" if seller else f"To {buyer.name}")
    else:
        whose = dict(
            side="BUYING" if t.viewer_is_buyer else "SELLING",
            club_id=None if masked or other is None else other.id,
            club_name=masked_name(buyer) if masked else other.name if other else None,
            club_crest_url=None if masked or other is None else other.crest_url,
        )
    return dict(
        **whose,
        kind=kind, entity_id=anchor.id, link=f"/{_PATH[kind]}/{anchor.id}",
        # Any of these opens this same conversation, so an older link still finds its row.
        refs=[f"{_kind(i)}/{i.id}" for i in items],
        is_loan=getattr(anchor, "deal_type", None) == DealType.LOAN,
        player_id=t.player_id, player_name=player.name if player else "Player",
        player_photo_url=player.photo_url if player else None,
        anonymous=t.hidden, status=status, unread=_unread(t, msgs, marks),
        last_author=last["author"], last_mine=last["mine"], last_at=last["created_at"],
        last_body=" ".join(last["body"].split())[:160],
        last_audience_label=last["audience_label"] if last["audience"] not in ("both_clubs", "deal_everyone") else None,
    )


_PATH = {"enquiry": "enquiries", "offer": "offers", "deal": "deals"}


def _kind(item) -> str:
    return "deal" if isinstance(item, Deal) else "offer" if isinstance(item, Offer) else "enquiry"
