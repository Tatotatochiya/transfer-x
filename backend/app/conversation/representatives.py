"""The agent's and the player's side of a transfer's conversation.

Until 2026-12-27 they read a deal's messages only on its own page, and the
thread between an agent and their player had no screen at all. They now have
the same Messages page and panel as a club, limited to what the deal room
and agents/negotiation_messages.py already let them read:

- messages for everyone on the deal;
- an agent: their talks with the buying club, and with the player;
- a player: their talks with the agent on the deal.

Never the enquiry and offers before the deal, or a club's own notes. An agent
sees only deals they're on, and only their own negotiation's threads.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.models import AgentProfile, PlayerProfile, User, UserType
from app.conversation.service import ConversationError, Transfer
from app.deals.models import Deal

AGENT, PLAYER = "agent", "player"


def is_representative(user: User) -> bool:
    return user.user_type in (UserType.AGENT, UserType.PLAYER)


async def transfers(db: AsyncSession, user: User) -> list[Transfer]:
    """Every deal they're on, one conversation per player and pair of clubs."""
    from app.agents.models import AgentDealInvitation, AgentNegotiation, InvitationStatus

    q = select(Deal)
    if user.user_type == UserType.AGENT:
        agent_id = (await db.execute(select(AgentProfile.id).where(AgentProfile.user_id == user.id))).scalar_one_or_none()
        if agent_id is None:
            return []
        q = q.where(Deal.id.in_(select(AgentNegotiation.deal_id).where(AgentNegotiation.agent_id == agent_id))
                    | Deal.id.in_(select(AgentDealInvitation.deal_id).where(
                        AgentDealInvitation.agent_id == agent_id, AgentDealInvitation.status != InvitationStatus.DECLINED)))
    else:
        agent_id = None
        player_id = (await db.execute(select(PlayerProfile.player_id).where(PlayerProfile.user_id == user.id))).scalar_one_or_none()
        if player_id is None:
            return []
        q = q.where(Deal.player_id == player_id)
    deals = list((await db.execute(
        q.options(selectinload(Deal.buyer_club), selectinload(Deal.seller_club))
        .order_by(Deal.created_at).execution_options(populate_existing=True)
    )).scalars())
    threads = {}
    if deals:
        neg = select(AgentNegotiation).where(AgentNegotiation.deal_id.in_([d.id for d in deals]))
        if agent_id is not None:
            neg = neg.where(AgentNegotiation.agent_id == agent_id)
        threads = {n.deal_id: n for n in (await db.execute(neg)).scalars()}
    out: dict[tuple, Transfer] = {}
    for d in deals:
        t = out.setdefault((d.player_id, d.buyer_club_id, d.seller_club_id), Transfer(
            player_id=d.player_id, buyer_club_id=d.buyer_club_id, seller_club_id=d.seller_club_id, viewer_club_id=None,
            viewer=AGENT if user.user_type == UserType.AGENT else PLAYER))
        t.deals.append(d)
        if d.id in threads:
            t.negotiations[d.id] = threads[d.id]
    return list(out.values())


async def resolve(db: AsyncSession, user: User, deal_id: uuid.UUID | None) -> Transfer:
    for t in await transfers(db, user):
        if any(d.id == deal_id for d in t.deals):
            return t
    raise ConversationError(403, "Not a party to this transfer")


def _threads(viewer: str):
    from app.agents.models import NegotiationThread as T

    return {T.CLUB_SIDE: "with_club", T.PLAYER_SIDE: "with_player"} if viewer == AGENT else {T.PLAYER_SIDE: "with_my_agent"}


def label(t: Transfer, audience: str) -> str:
    deal = t.live_deal or t.deals[-1]
    if audience == "deal_everyone":
        return ("Both clubs, you and the player" if t.viewer == AGENT
                else "Both clubs, your agent and you" if t.negotiations else "Both clubs and you")
    return {"with_club": f"You and {deal.buyer_club.name}", "with_player": "You and the player",
            "with_my_agent": "You and your agent"}[audience]


async def messages_for(db: AsyncSession, found: list[Transfer], viewer: User) -> list[list[dict]]:
    """conversation/service.messages_for, for an agent or a player."""
    from app.agents.models import NegotiationMessage
    from app.agents.negotiation_messages import sender_label
    from app.deals import room_service
    from app.deals.room_models import CommentAudience, DealComment

    of_deal = {d.id: t for t in found for d in t.deals}
    of_negotiation = {n.id: t for t in found for n in t.negotiations.values()}
    out: dict[int, list[dict]] = {id(t): [] for t in found}
    names: dict = {}

    def add(t, m, sender_id, author, **fields):
        mine = sender_id is not None and sender_id == viewer.id
        out[id(t)].append(dict(id=m.id, mine=mine, ours=mine, author="You" if mine else author, body=m.body,
                               created_at=m.created_at, audience_label=label(t, fields["audience"]), **fields))

    if of_deal:
        for c in (await db.execute(
            select(DealComment).where(DealComment.deal_id.in_(of_deal), DealComment.audience == CommentAudience.SHARED)
            .options(selectinload(DealComment.author_club)).order_by(DealComment.created_at)
        )).scalars():
            key = (c.author_club_id, c.author_user_id)
            if key not in names:
                names[key] = await room_service.comment_label(db, c) or "Someone"
            add(of_deal[c.deal_id], c, c.author_user_id, names[key], source="deal", audience="deal_everyone", context="Deal")
    if of_negotiation:
        audiences = _threads(found[0].viewer)
        for m in (await db.execute(
            select(NegotiationMessage).where(NegotiationMessage.negotiation_id.in_(of_negotiation),
                                             NegotiationMessage.thread.in_(list(audiences)))
            .options(selectinload(NegotiationMessage.sender)).order_by(NegotiationMessage.created_at)
        )).scalars():
            if m.sender_user_id not in names:
                names[m.sender_user_id] = (await sender_label(db, m.sender) if m.sender else "Someone").replace(" — ", ": ")
            add(of_negotiation[m.negotiation_id], m, m.sender_user_id, names[m.sender_user_id], source="agent",
                audience=audiences[m.thread], context="Agent negotiation")
    return [sorted(out[id(t)], key=lambda m: m["created_at"]) for t in found]


async def post_options(db: AsyncSession, t: Transfer) -> list[str]:
    deal = t.live_deal
    if deal is None:
        return []
    opts = ["deal_everyone"]
    if deal.id in t.negotiations:
        if t.viewer == PLAYER:
            return [*opts, "with_my_agent"]
        opts.append("with_club")
        # Someone has to be there to read it.
        if (await db.execute(select(PlayerProfile.id).where(PlayerProfile.player_id == t.player_id))).first():
            opts.append("with_player")
    return opts


async def post(db: AsyncSession, t: Transfer, user: User, *, audience: str, body: str, mentioned: list) -> None:
    """The audience has been checked against post_options."""
    deal = t.live_deal
    if audience == "deal_everyone":
        from app.deals import room_service

        await room_service.create_comment(db, deal.id, author_user_id=user.id, body=body, parent_id=None, mentioned_user_ids=mentioned)
        await room_service.notify_comment(db, deal, user, set(mentioned), body)
    else:
        from app.agents import negotiation_messages

        neg = t.negotiations[deal.id]
        thread = next(k for k, v in _threads(t.viewer).items() if v == audience)
        await negotiation_messages.create_message(db, negotiation_id=neg.id, thread=thread, sender_user_id=user.id, body=body)
        await negotiation_messages.notify_counterparty(db, negotiation=neg, deal=deal, thread=thread, sender=user, text=body)
    await db.commit()
