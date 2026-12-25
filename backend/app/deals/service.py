"""M4 — Deal lifecycle service layer."""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal

from sqlalchemy import case, select, update, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import clubs as clubs_module
from app.audit import service as audit_service
from app.common.filters import apply_date_range
from app.common.schemas import WhoseMove
from app.deals.models import (
    ClauseStatus,
    ClauseType,
    Deal,
    DealClause,
    DealInstalment,
    DealNote,
    DealStage,
    DealStatus,
    DealType,
    MedicalCheck,
    MedicalStatus,
    PersonalTerms,
    TermProposal,
    commission_from_buyer,
)
from app.loans import service as loans_service
from app.loans.models import LoanEndReason
from app.notifications.models import NotificationType
from app.players import service as players_service
from app.players.models import Contract, Player

# Item 5: window staff have to execute a fully-agreed deal before it's flagged overdue.
_DEAL_SLA_DAYS = 14

# B1: agent silence past this threshold counts as "your move" (chasing is an
# action) — the DECISIONS.md item 1 default, matching AGENT_SILENCE_HOURS in
# frontend/src/lib/whoseMove.ts exactly.


async def _lock(db: AsyncSession, obj, *attributes: str) -> None:
    """Re-read `attributes` of `obj` with SELECT … FOR UPDATE and hold the row
    lock until the transaction commits (audit H3).

    Money paths check a state and then act on it — "is the deal CONFIRMED?
    then complete it", "is this instalment unpaid? then pay it". Without the
    lock two concurrent requests can both pass the check and both act: the
    player transferred twice, the instalment credited twice. With it the
    second waits for the first, then re-reads the state the first left and is
    refused. Only the named columns are refreshed, so relationships loaded
    earlier in the request stay loaded. (SQLite ignores FOR UPDATE; the tests
    run there, so this is exercised against Postgres only.)
    """
    await db.refresh(obj, attribute_names=list(attributes), with_for_update=True)


# ── Club-run paperwork (migration 0077) ───────────────────────────────────────
#
# PAPERWORK used to be a staff-only stage: every deal waited for TransferEx to
# move it on, and only staff could record the medical. The clubs complete it
# themselves now. Each step belongs to one club; the last one moves the deal
# to CONFIRMED. Staff can still advance it directly.

PAPERWORK_STEP_LABELS = {
    "agreement_buyer": "Buying club signs the transfer agreement",
    "agreement_seller": "Selling club signs the transfer agreement",
    "medical": "Buying club records a passed medical",
    "registration": "Buying club submits the registration",
}


def _seller_has_no_veto(deal: Deal) -> bool:
    """True when the current/selling club has no transfer-agreement signature
    or unilateral collapse veto: free agents (no seller), Bosman pre-contracts,
    and binding release-clause buyouts."""
    return (
        deal.seller_club_id is None
        or deal.deal_type == DealType.PRE_CONTRACT
        or bool(getattr(deal, "is_release_clause", False))
    )


def paperwork_steps(deal: Deal) -> list[dict]:
    """The checklist for this deal, in order: key, owning side, done or not.
    Free-agent signings, Bosman pre-contracts, and binding release-clause
    buyouts have no seller-signature step."""
    medical = deal.medical_check
    steps = [
        ("agreement_buyer", "buyer", deal.agreement_signed_by_buyer_at is not None),
        ("agreement_seller", "seller", deal.agreement_signed_by_seller_at is not None),
        ("medical", "buyer", medical is not None and medical.status == MedicalStatus.PASSED),
        ("registration", "buyer", deal.registration_submitted_at is not None),
    ]
    skip_seller = _seller_has_no_veto(deal)
    return [
        {"key": key, "owner": owner, "label": PAPERWORK_STEP_LABELS[key], "done": done}
        for key, owner, done in steps
        if not (owner == "seller" and skip_seller)
    ]


def outstanding_paperwork_for(deal: Deal, club_id: uuid.UUID | None) -> list[str]:
    """This club's paperwork steps not yet done — empty unless at PAPERWORK."""
    if deal.stage != DealStage.PAPERWORK or club_id is None:
        return []
    side = (
        "buyer" if club_id == deal.buyer_club_id
        else "seller" if club_id == deal.seller_club_id
        else None
    )
    return [s["key"] for s in paperwork_steps(deal) if s["owner"] == side and not s["done"]]


def _enter_confirmed(deal: Deal) -> None:
    """Everything is agreed and done — only execution is left, on an SLA."""
    deal.stage = DealStage.CONFIRMED
    deal.status = DealStatus.PENDING_COMPLETION
    deal.sla_deadline = datetime.now(timezone.utc) + timedelta(days=_DEAL_SLA_DAYS)


async def _finish_paperwork_if_complete(
    db: AsyncSession, deal: Deal, *, actor_user_id: uuid.UUID | None = None
) -> bool:
    """Move the deal to CONFIRMED once every step is done. Returns whether it did."""
    if deal.stage != DealStage.PAPERWORK or not all(s["done"] for s in paperwork_steps(deal)):
        return False
    _enter_confirmed(deal)
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PAPERWORK_COMPLETED",
        actor_user_id=actor_user_id,
        description="Paperwork complete — deal confirmed and ready to execute",
    )
    from app.notifications.service import notify_club

    player = deal.player.name if deal.player else "the player"
    for club_id in (deal.buyer_club_id, deal.seller_club_id):
        if club_id is not None:
            await notify_club(
                db, club_id,
                type=NotificationType.DEAL_PAPERWORK,
                message=f"Paperwork complete for {player} — the transfer is ready to execute",
                link=f"/deals/{deal.id}",
                related_player_id=deal.player_id,
            )
    return True


async def complete_paperwork_step(
    db: AsyncSession,
    deal: Deal,
    step: str,
    *,
    actor_club_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> Deal:
    """A club ticks one of its own paperwork steps: `sign-agreement` (either
    club, for its own side) or `submit-registration` (buying club). The
    medical is recorded through `upsert_medical_check`."""
    await _lock(db, deal, "status", "stage", "agreement_signed_by_buyer_at",
                "agreement_signed_by_seller_at", "registration_submitted_at")
    if deal.stage != DealStage.PAPERWORK or deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("The deal is not at the paperwork stage")
    _require_party(deal, actor_club_id)
    is_buyer = actor_club_id == deal.buyer_club_id
    now = datetime.now(timezone.utc)

    if step == "sign-agreement":
        if is_buyer:
            if deal.agreement_signed_by_buyer_at is not None:
                raise ValueError("Your club has already signed the transfer agreement")
            deal.agreement_signed_by_buyer_at = now
        else:
            if _seller_has_no_veto(deal):
                raise PermissionError("The selling club does not sign the agreement on this transfer")
            if deal.agreement_signed_by_seller_at is not None:
                raise ValueError("Your club has already signed the transfer agreement")
            deal.agreement_signed_by_seller_at = now
        done = "signed the transfer agreement"
    elif step == "submit-registration":
        if not is_buyer:
            raise PermissionError("The buying club submits the registration")
        if deal.registration_submitted_at is not None:
            raise ValueError("The registration has already been submitted")
        deal.registration_submitted_at = now
        done = "submitted the registration"
    else:
        raise ValueError(f"Unknown paperwork step: {step}")

    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PAPERWORK_STEP",
        actor_user_id=actor_user_id,
        payload={"step": step, "side": "buyer" if is_buyer else "seller"},
        description=f"{'Buying' if is_buyer else 'Selling'} club {done}",
    )
    if not await _finish_paperwork_if_complete(db, deal, actor_user_id=actor_user_id):
        other = deal.seller_club_id if is_buyer else deal.buyer_club_id
        if other is not None:
            from app.notifications.service import notify_club

            actor = deal.buyer_club if is_buyer else deal.seller_club
            await notify_club(
                db, other,
                type=NotificationType.DEAL_PAPERWORK,
                message=(
                    f"{actor.name if actor else 'The other club'} {done} for "
                    f"{deal.player.name if deal.player else 'the player'}"
                ),
                link=f"/deals/{deal.id}",
                related_player_id=deal.player_id,
            )
    return deal


async def completion_holds(db: AsyncSession, deals) -> dict[uuid.UUID, str]:
    """For confirmed deals that can't complete yet: {deal id: "window" or
    "real_world"}. A closed window holds completion until it opens; a player
    API-Football has at another club waits on staff (players/real_world).
    Nobody can move such a deal on, so it's nobody's move."""
    from app.players.real_world import completion_hold
    from app.transfer_window.service import completion_hold as window_hold

    out: dict[uuid.UUID, str] = {}
    for d in deals:
        if d.stage != DealStage.CONFIRMED or not is_open(d):
            continue
        if await completion_hold(db, d) is not None:
            out[d.id] = "real_world"
        elif await window_hold(db, d) is not None:
            out[d.id] = "window"
    return out


def compute_deal_whose_move(deal: Deal, viewer_club_id: uuid.UUID | None = None, *, held: bool = False) -> WhoseMove:
    """Whose move a deal is, for one club: the Board, the Dashboard, the deal
    list and the sidebar counts all read this (docs/design-system/README.md,
    "Whose move"). Needs `agent_negotiation`, `personal_terms` and
    `player_profile` loaded, as `_load_options` does.

    At CONFIRMED either club completes, so it's "your move" for whichever
    club asks, unless completion is `held` (completion_holds): a closed
    window or a real-world move, which nobody can act on. The
    commission and personal terms follow whose terms are on the table
    (`proposed_by`, ADR 0012): they're the buying club's to answer, or the
    agent's or player's. The selling club isn't part of either, until the
    terms are agreed and either club can move the deal on.
    """
    if deal.status in (DealStatus.COMPLETED, DealStatus.COLLAPSED):
        return WhoseMove.NEITHER
    if deal.stage == DealStage.CONFIRMED:
        return WhoseMove.NEITHER if held else WhoseMove.YOUR
    # The paperwork checklist knows exactly whose steps are outstanding.
    if deal.stage == DealStage.PAPERWORK and viewer_club_id is not None:
        if outstanding_paperwork_for(deal, viewer_club_id):
            return WhoseMove.YOUR
        other = deal.seller_club_id if viewer_club_id == deal.buyer_club_id else deal.buyer_club_id
        return WhoseMove.THEIR if outstanding_paperwork_for(deal, other) else WhoseMove.NEITHER

    buyer = viewer_club_id is not None and viewer_club_id == deal.buyer_club_id
    party = buyer or (viewer_club_id is not None and viewer_club_id == deal.seller_club_id)
    if deal.stage == DealStage.AGENT_NEGOTIATION:
        if not buyer:
            return WhoseMove.NEITHER
        neg = deal.agent_negotiation
        proposed = neg is not None and (neg.commission_pct is not None or neg.commission_amount is not None)
        if not proposed:
            return WhoseMove.THEIR  # waiting on the agent's proposal
        agreement = getattr(neg.club_agreement, "value", neg.club_agreement)
        if agreement == "AGREED":
            return WhoseMove.YOUR  # move it on to personal terms
        return WhoseMove.THEIR if neg.proposed_by == "BUYER" else WhoseMove.YOUR

    if deal.stage == DealStage.PERSONAL_TERMS:
        pt = deal.personal_terms
        consent = getattr(pt.player_consent, "value", pt.player_consent) if pt is not None else None
        if consent == "AGREED":
            return WhoseMove.YOUR if party else WhoseMove.NEITHER  # either club moves it on
        if not buyer:
            return WhoseMove.NEITHER
        if pt is None:
            # The agent opens with the player's terms; without one, the club does.
            return WhoseMove.THEIR if deal.commission_agent_id else WhoseMove.YOUR
        if pt.proposed_by == "PLAYER":
            return WhoseMove.YOUR  # the player side's terms, for the club to answer
        # The club's own terms: the agent or the player answers; with neither,
        # the club records the player's answer.
        if pt.agent_id is None and deal.player_profile is None:
            return WhoseMove.YOUR
        return WhoseMove.THEIR
    return WhoseMove.NEITHER


def _load_options():
    return [
        selectinload(Deal.buyer_club),
        selectinload(Deal.seller_club),
        selectinload(Deal.player),
        selectinload(Deal.deal_notes).selectinload(DealNote.author_club),
        selectinload(Deal.sale),
        selectinload(Deal.offer),
        selectinload(Deal.clauses),
        selectinload(Deal.instalments),
        selectinload(Deal.personal_terms),
        selectinload(Deal.medical_check),
        selectinload(Deal.agent_negotiation),
        selectinload(Deal.player_profile),
    ]


_DEAL_CLUB_OPTS = [selectinload(Deal.buyer_club), selectinload(Deal.seller_club)]

_RECENT_DEAL_DAYS = 30


async def get_deals_by_offer_ids(
    db: AsyncSession, offer_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Deal]:
    """Map offer_id -> the deal it produced, for a whole page of offers in one
    query. An accepted offer is not a finished story: the deal it created can
    still collapse, and the offer row keeps saying ACCEPTED either way. Batched
    rather than per-row, the same rule the valuation embeds follow."""
    if not offer_ids:
        return {}
    result = await db.execute(
        select(Deal)
        .where(Deal.offer_id.in_(offer_ids))
        .options(*_DEAL_CLUB_OPTS)
    )
    return {d.offer_id: d for d in result.scalars().all() if d.offer_id is not None}


# A deal still running: in progress, or confirmed and waiting to complete
# (a closed window, a real-world move). Either way the player is spoken for:
# no listing, offer or second deal until it completes or falls through.
OPEN_DEAL_STATUSES = (DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION)


# TX-13: one deal per player past personal terms. Before that, rival deals
# can run side by side (P1.2: free agents and pre-contracts stay open to every
# club until the player agrees terms); once one reaches paperwork the rest
# are called off, and nothing new can start. Migration 0130 enforces it.
_COMMITTED_STAGES = (DealStage.PAPERWORK, DealStage.CONFIRMED)


async def committed_deal_for_player(db: AsyncSession, player_id: uuid.UUID, *, exclude_id: uuid.UUID | None = None) -> Deal | None:
    """The player's open deal past personal terms (paperwork, or confirmed and
    waiting to complete), if he has one."""
    q = select(Deal).where(
        Deal.player_id == player_id,
        Deal.status.in_(OPEN_DEAL_STATUSES),
        or_(Deal.stage.in_(_COMMITTED_STAGES), Deal.status == DealStatus.PENDING_COMPLETION),
    )
    if exclude_id is not None:
        q = q.where(Deal.id != exclude_id)
    return (await db.execute(q.limit(1))).scalar_one_or_none()


async def require_no_committed_deal(db: AsyncSession, player_id: uuid.UUID, *, exclude_id: uuid.UUID | None = None) -> None:
    if await committed_deal_for_player(db, player_id, exclude_id=exclude_id) is not None:
        raise ValueError(
            "He has already agreed terms in another transfer that is going through, "
            "so a new one can't start unless that one is called off"
        )


async def blocking_deal_for_player(db: AsyncSession, player_id: uuid.UUID) -> Deal | None:
    """The open deal that stops new offers and listings for this player, if
    any (Deal.blocks_offers). Talks with a free agent, or a pre-contract he
    hasn't agreed, don't: until he agrees terms, his club can still sell him
    and other clubs can still bid (review B-02)."""
    return (await db.execute(
        select(Deal).where(
            Deal.player_id == player_id,
            Deal.status.in_(OPEN_DEAL_STATUSES),
            or_(
                Deal.deal_type.not_in((DealType.FREE_TRANSFER, DealType.PRE_CONTRACT)),
                Deal.stage.in_(_COMMITTED_STAGES),
                Deal.status == DealStatus.PENDING_COMPLETION,
            ),
        ).limit(1)
    )).scalar_one_or_none()


async def collapse_rival_deals(db: AsyncSession, deal: Deal, *, reason: str) -> int:
    """Call off the player's other open deals. Returns how many."""
    others = list((await db.execute(
        select(Deal).where(Deal.player_id == deal.player_id, Deal.id != deal.id, Deal.status.in_(OPEN_DEAL_STATUSES))
    )).scalars())
    for other in others:
        await collapse_deal(db, other, actor_club_id=other.buyer_club_id, is_staff=True, by_club=False, reason=reason)
    return len(others)


def is_open(deal: Deal | None) -> bool:
    """Whether a deal is still running (OPEN_DEAL_STATUSES)."""
    return deal is not None and getattr(deal.status, "value", deal.status) in {s.value for s in OPEN_DEAL_STATUSES}


async def get_active_deal_for_player(
    db: AsyncSession, player_id: uuid.UUID, *, viewer_club_id: uuid.UUID | None = None,
) -> Deal | None:
    """Return this player's open deal (in progress, or confirmed and waiting
    to complete), or his most recent COMPLETED deal within 30 days."""
    # An open deal takes priority, and among those one that blocks new offers.
    # Several clubs can be in talks with him at once: then the viewer's own.
    result = await db.execute(
        select(Deal)
        .where(Deal.player_id == player_id, Deal.status.in_(OPEN_DEAL_STATUSES))
        .options(*_DEAL_CLUB_OPTS)
        .order_by(Deal.created_at)
    )
    open_deals = list(result.scalars())
    if open_deals:
        return (
            next((d for d in open_deals if d.blocks_offers), None)
            or next((d for d in open_deals if viewer_club_id and d.buyer_club_id == viewer_club_id), None)
            or open_deals[0]
        )

    cutoff = datetime.now(timezone.utc) - timedelta(days=_RECENT_DEAL_DAYS)
    result = await db.execute(
        select(Deal)
        .where(
            Deal.player_id == player_id,
            Deal.status == DealStatus.COMPLETED,
            Deal.completed_at >= cutoff,
        )
        .options(*_DEAL_CLUB_OPTS)
        .order_by(Deal.completed_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def active_deal_stub_for_viewer(db: AsyncSession, deal: Deal | None, current_user, *,
                                      viewer_club_id=None, viewer_club_known: bool = False):
    """Return an ActiveDealStub scoped to `current_user`.

    Completed deals are public history, except a fee the clubs agreed to
    keep undisclosed, which only they and staff see. For an in-progress deal, only deal
    participants and TransferEx staff see the buyer, seller, stage, and agreed
    fee; rival clubs and signed-out visitors get only `{id, status}` so the UI
    can pause new offers without leaking confidential negotiations. Talks that
    don't pause anything (Deal.blocks_offers) aren't shown to them at all.
    """
    from app.deals import room_service
    from app.players.schemas import ActiveDealStub

    if deal is None:
        return None
    if deal.status == DealStatus.COMPLETED and not deal.fee_undisclosed:
        return ActiveDealStub.model_validate(deal)
    if current_user is not None and await room_service.is_deal_participant(
            db, deal, current_user, viewer_club_id=viewer_club_id, viewer_club_known=viewer_club_known):
        return ActiveDealStub.model_validate(deal)
    if deal.status == DealStatus.COMPLETED:
        # The clubs agreed to keep the fee undisclosed (D1).
        stub = ActiveDealStub.model_validate(deal)
        stub.agreed_fee = None
        return stub
    if not deal.blocks_offers:
        return None
    return ActiveDealStub(id=deal.id, status=deal.status.value)


async def get_active_deals_for_players(
    db: AsyncSession, player_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Deal]:
    """Batch version: returns {player_id: deal} for the given set of player IDs.
    Prefers an open deal over COMPLETED; only includes COMPLETED within 30 days."""
    if not player_ids:
        return {}

    cutoff = datetime.now(timezone.utc) - timedelta(days=_RECENT_DEAL_DAYS)
    result = await db.execute(
        select(Deal)
        .where(
            Deal.player_id.in_(player_ids),
            or_(
                Deal.status.in_(OPEN_DEAL_STATUSES),
                (Deal.status == DealStatus.COMPLETED) & (Deal.completed_at >= cutoff),
            ),
        )
        .options(*_DEAL_CLUB_OPTS)
        .order_by(Deal.player_id)
    )
    deals = list(result.scalars())

    # For each player keep the open deal if there is one, else the most recent COMPLETED
    out: dict[uuid.UUID, Deal] = {}
    for deal in deals:
        pid = uuid.UUID(str(deal.player_id))
        existing = out.get(pid)
        if existing is None:
            out[pid] = deal
        elif is_open(existing):
            if deal.blocks_offers and not existing.blocks_offers:
                out[pid] = deal
        elif is_open(deal) or (deal.completed_at and (
                existing.completed_at is None or deal.completed_at > existing.completed_at)):
            out[pid] = deal  # an open deal always wins; else the latest completed
    return out


async def get_deal_by_id(db: AsyncSession, deal_id: uuid.UUID) -> Deal | None:
    result = await db.execute(
        select(Deal).where(Deal.id == deal_id).options(*_load_options())
    )
    return result.scalar_one_or_none()


async def list_deals(
    db: AsyncSession,
    *,
    club_id: uuid.UUID,
    status: DealStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 30,
) -> tuple[list[Deal], int]:
    from sqlalchemy import func, or_

    q = select(Deal).options(*_load_options()).where(
        or_(Deal.buyer_club_id == club_id, Deal.seller_club_id == club_id)
    )
    if status:
        q = q.where(Deal.status == status)
    q = apply_date_range(q, Deal.created_at, date_from, date_to)

    total_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()
    rows = await db.execute(
        q.order_by(Deal.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars()), total


async def list_transfer_activity(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 30,
    *,
    position: str | None = None,
    deal_type: DealType | None = None,
    is_auction: bool | None = None,
    club_id: uuid.UUID | None = None,
) -> tuple[list[Deal], int]:
    """Public feed of completed transfers, sorted by most recently completed."""
    from app.sales.models import Sale, SaleType

    q = (
        select(Deal)
        .options(
            selectinload(Deal.buyer_club),
            selectinload(Deal.seller_club),
            selectinload(Deal.player),
            selectinload(Deal.sale),
        )
        .where(Deal.status == DealStatus.COMPLETED)
    )
    # Not demo or test transfers: this feed is public (app/demo).
    from app.demo.service import shared_deals

    q = q.where(await shared_deals(db))
    if position:
        q = q.join(Player, Deal.player_id == Player.id).where(Player.position == position)
    if deal_type is not None:
        q = q.where(Deal.deal_type == deal_type)
    if is_auction is not None:
        if is_auction:
            q = q.join(Sale, Deal.sale_id == Sale.id).where(Sale.sale_type == SaleType.AUCTION)
        else:
            q = q.outerjoin(Sale, Deal.sale_id == Sale.id).where(
                or_(Deal.sale_id.is_(None), Sale.sale_type != SaleType.AUCTION)
            )
    if club_id:
        q = q.where(or_(Deal.buyer_club_id == club_id, Deal.seller_club_id == club_id))

    q = q.order_by(Deal.completed_at.desc())
    total_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()
    rows = await db.execute(q.offset((page - 1) * page_size).limit(page_size))
    return list(rows.scalars()), total


async def get_transfer_analytics(db: AsyncSession) -> dict:
    """Compute market-wide analytics across completed and ongoing deals."""
    from app.clubs.models import Club
    from app.sales.models import Sale, SaleType

    load_opts = [
        selectinload(Deal.buyer_club),
        selectinload(Deal.seller_club),
        selectinload(Deal.player),
        selectinload(Deal.sale),
    ]
    cutoff_30d = datetime.now(timezone.utc) - timedelta(days=30)
    # Demo and test deals aren't market figures (app/demo).
    from app.demo.service import shared_deals

    shared = await shared_deals(db)

    # ── Completed aggregates ───────────────────────────────────────────────────
    # D1: undisclosed deals still count in volume, but their fee is excluded from
    # spend totals, averages, and top-transfer leaderboards so fees cannot be inferred.
    disclosed_fee = case((Deal.fee_undisclosed == False, Deal.agreed_fee), else_=None)  # noqa: E712
    disclosed_fee_zero = case((Deal.fee_undisclosed == False, Deal.agreed_fee), else_=0)  # noqa: E712
    agg = await db.execute(
        select(
            func.count().label("total_count"),
            func.coalesce(func.sum(disclosed_fee_zero), 0).label("total_spend"),
            func.avg(disclosed_fee).label("avg_fee"),
        ).where(Deal.status == DealStatus.COMPLETED, shared)
    )
    agg_row = agg.one()

    # Recent 30d
    recent = await db.execute(
        select(
            func.count().label("cnt"),
            func.coalesce(func.sum(disclosed_fee_zero), 0).label("spend"),
        ).where(
            Deal.status == DealStatus.COMPLETED, shared,
            Deal.completed_at >= cutoff_30d,
        )
    )
    recent_row = recent.one()

    # Highest fee deal (disclosed only)
    highest_result = await db.execute(
        select(Deal).options(*load_opts)
        .where(Deal.status == DealStatus.COMPLETED, Deal.fee_undisclosed == False, shared)  # noqa: E712
        .order_by(Deal.agreed_fee.desc())
        .limit(1)
    )
    highest_deal = highest_result.scalar_one_or_none()

    # Top 5 transfers (disclosed only)
    top_result = await db.execute(
        select(Deal).options(*load_opts)
        .where(Deal.status == DealStatus.COMPLETED, Deal.fee_undisclosed == False, shared)  # noqa: E712
        .order_by(Deal.agreed_fee.desc())
        .limit(5)
    )
    top_transfers = list(top_result.scalars())

    # Most active buyer
    buyer_result = await db.execute(
        select(Deal.buyer_club_id, func.count().label("cnt"), func.sum(disclosed_fee_zero).label("spend"))
        .where(Deal.status == DealStatus.COMPLETED, shared)
        .group_by(Deal.buyer_club_id)
        .order_by(func.count().desc())
        .limit(1)
    )
    buyer_row = buyer_result.one_or_none()
    most_active_buyer = None
    if buyer_row:
        club_res = await db.execute(select(Club).where(Club.id == buyer_row.buyer_club_id))
        club = club_res.scalar_one_or_none()
        if club:
            most_active_buyer = {"club": club, "count": buyer_row.cnt, "total_spend": buyer_row.spend or Decimal(0)}

    # Most active seller
    seller_result = await db.execute(
        select(Deal.seller_club_id, func.count().label("cnt"), func.sum(disclosed_fee_zero).label("spend"))
        .where(Deal.status == DealStatus.COMPLETED, shared, Deal.seller_club_id.is_not(None))
        .group_by(Deal.seller_club_id)
        .order_by(func.count().desc())
        .limit(1)
    )
    seller_row = seller_result.one_or_none()
    most_active_seller = None
    if seller_row:
        club_res = await db.execute(select(Club).where(Club.id == seller_row.seller_club_id))
        club = club_res.scalar_one_or_none()
        if club:
            most_active_seller = {"club": club, "count": seller_row.cnt, "total_spend": seller_row.spend or Decimal(0)}

    # By position
    pos_result = await db.execute(
        select(Player.position, func.count().label("cnt"), func.coalesce(func.sum(disclosed_fee_zero), 0).label("spend"))
        .join(Player, Deal.player_id == Player.id)
        .where(Deal.status == DealStatus.COMPLETED, shared)
        .group_by(Player.position)
        .order_by(func.count().desc())
    )
    by_position = [
        {"position": row.position or "Unknown", "count": row.cnt, "total_spend": row.spend}
        for row in pos_result
    ]

    # Auction vs offer split
    type_result = await db.execute(
        select(
            func.count().filter(
                Deal.sale_id.is_not(None),
            ).label("with_sale"),
        ).select_from(
            Deal.__table__.outerjoin(Sale.__table__, Deal.sale_id == Sale.id)
        ).where(Deal.status == DealStatus.COMPLETED, shared)
    )
    # Simpler: count auction deals by joining sale
    auction_result = await db.execute(
        select(func.count())
        .select_from(Deal)
        .join(Sale, Deal.sale_id == Sale.id)
        .where(Deal.status == DealStatus.COMPLETED, shared, Sale.sale_type == SaleType.AUCTION)
    )
    auction_count = auction_result.scalar_one()
    offer_count = (agg_row.total_count or 0) - auction_count

    deal_type_result = await db.execute(
        select(Deal.deal_type, func.count().label("cnt"))
        .where(Deal.status == DealStatus.COMPLETED, shared)
        .group_by(Deal.deal_type)
    )
    by_deal_type = {
        (row.deal_type.value if hasattr(row.deal_type, "value") else str(row.deal_type)): row.cnt
        for row in deal_type_result
    }

    # ── Ongoing stats ──────────────────────────────────────────────────────────
    ongoing_agg = await db.execute(
        select(
            func.count().label("total"),
            func.coalesce(func.sum(disclosed_fee_zero), 0).label("fees"),
        ).where(Deal.status == DealStatus.IN_PROGRESS, shared)
    )
    ongoing_row = ongoing_agg.one()

    stage_result = await db.execute(
        select(Deal.stage, func.count().label("cnt"))
        .where(Deal.status == DealStatus.IN_PROGRESS, shared)
        .group_by(Deal.stage)
    )
    by_stage = {row.stage.value: row.cnt for row in stage_result}

    return {
        "completed": {
            "total_count": agg_row.total_count or 0,
            "total_spend": agg_row.total_spend or Decimal(0),
            "avg_fee": agg_row.avg_fee,
            "highest_fee_deal": highest_deal,
            "top_transfers": top_transfers,
            "most_active_buyer": most_active_buyer,
            "most_active_seller": most_active_seller,
            "by_position": by_position,
            "by_deal_type": by_deal_type,
            "auction_count": auction_count,
            "offer_count": offer_count,
            "recent_30d_count": recent_row.cnt or 0,
            "recent_30d_spend": recent_row.spend or Decimal(0),
        },
        "ongoing": {
            "total_count": ongoing_row.total or 0,
            "by_stage": by_stage,
            "total_committed_fees": ongoing_row.fees or Decimal(0),
        },
    }


def _add_years(start: date, years: int) -> date:
    try:
        return start.replace(year=start.year + years)
    except ValueError:  # 29 February into a non-leap year
        return start.replace(year=start.year + years, month=2, day=28)


# A contract shorter than this isn't offered: the 30 June would be days away.
_MIN_CONTRACT_DAYS = 30


async def _contract_limits(db: AsyncSession, deal: Deal) -> tuple[date, date, date]:
    """(start, earliest end, latest end) for the contract this deal leads to.
    It starts when he can join: today, once the buying club's window opens, or
    when his current contract runs out on a pre-contract."""
    from app.config import settings
    from app.transfer_window.service import hold_until

    start = datetime.now(timezone.utc).date()
    if deal.deal_type == DealType.PRE_CONTRACT and deal.effective_date is not None:
        start = max(start, deal.effective_date)
    elif (opens := await hold_until(db, deal)) is not None:
        start = max(start, opens.date())
    return start, start + timedelta(days=_MIN_CONTRACT_DAYS), _add_years(start, settings.max_contract_years)


async def contract_end_dates(db: AsyncSession, deal: Deal) -> list[date]:
    """The end dates to choose from in personal terms: each 30 June a contract
    could run to, soonest first. Football contracts end with the season, not on
    the anniversary of the signing. A loan has none: it ends with the loan."""
    if deal.deal_type == DealType.LOAN:
        return []
    _, earliest, latest = await _contract_limits(db, deal)
    ends = (date(y, 6, 30) for y in range(earliest.year, latest.year + 1))
    return [d for d in ends if earliest <= d <= latest]


async def contract_end_for_years(db: AsyncSession, deal: Deal, years: int) -> date | None:
    """The 30 June that gives at least `years`, or the last one allowed."""
    ends = await contract_end_dates(db, deal)
    if not ends:
        return None
    start, _, _ = await _contract_limits(db, deal)
    return next((d for d in ends if d >= _add_years(start, years)), ends[-1])


def _day(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


def _require_contract_to_run(deal: Deal) -> None:
    """The date he agreed isn't moved for him if the deal outlasts it."""
    if deal.contract_end_date is not None and deal.contract_end_date <= datetime.now(timezone.utc).date():
        raise ValueError(
            f"The contract he agreed ends on {_day(deal.contract_end_date)}, so the transfer can't complete now. "
            "Call the deal off and agree new terms."
        )


_CANNOT_FUND_TERMS = (
    "The buying club's budget does not cover the personal terms the player agreed — "
    "the buying club needs to free budget before the deal can move to paperwork"
)


_CANNOT_FUND_COMMISSION = (
    "The agent's commission isn't covered by the buying club's remaining transfer budget: "
    "the buying club needs to free budget before the deal can move on"
)


async def _require_commission_budget(db: AsyncSession, deal: Deal, amount: Decimal | None, payer) -> None:
    """The buying club can't agree, or offer, a commission it can't pay. Said
    when it answers rather than when the deal moves on, which the agent may do."""
    cost = commission_from_buyer(amount, payer)
    if cost <= 0:
        return
    finance = await clubs_module.service.get_finance_for_update(db, deal.buyer_club_id)
    if finance is None or finance.transfer_remaining < cost:
        raise ValueError(
            f"This commission (£{cost:,.0f}) is more than your free transfer budget. "
            "Free some budget, or counter with a lower commission."
        )


async def _commit_commission(db: AsyncSession, deal: Deal) -> None:
    """Hold the commission the buying club agreed to pay, as acceptance holds
    the fee. The failure message carries no figures: the agent or the selling
    club may be the one moving the deal on."""
    cost = deal.buyer_commission
    if cost <= 0:
        return
    try:
        await clubs_module.service.reserve_budget(db, club_id=deal.buyer_club_id, transfer_amount=cost)
    except ValueError as exc:
        raise ValueError(_CANNOT_FUND_COMMISSION) from exc
    await clubs_module.service.commit_budget(db, club_id=deal.buyer_club_id, transfer_amount=cost)


async def _apply_consented_terms(
    db: AsyncSession, deal: Deal, pt, *, actor_user_id: uuid.UUID | None = None
) -> None:
    """Make the personal terms the player consented to the deal's terms.

    The player agrees a wage, signing bonus and contract length here, and
    completion used to ignore all three: it built his contract from the
    offer's opening wage, with no end date and no bonus — so the consent on
    record was not the contract executed. The consented wage replaces
    `agreed_wage_weekly`; the bonus and length are recorded on the deal and
    used at completion.

    The buyer's commitment follows: the wage difference and the bonus are
    committed now, as acceptance commits the fee. The failure message carries
    no figures, since either club may be the one advancing and the seller
    must not learn the buyer's budget from it.

    A loan is left alone: its wage is set by the loan's terms (a share of his
    contract wage) and its contract ends with the loan.
    """
    if deal.deal_type == DealType.LOAN:
        return

    old_wage = deal.agreed_wage_weekly or Decimal("0")
    new_wage = pt.wage_weekly if pt.wage_weekly is not None else old_wage
    wage_delta = new_wage - old_wage
    bonus = pt.signing_bonus or Decimal("0")

    if wage_delta > 0 or bonus > 0:
        try:
            await clubs_module.service.reserve_budget(
                db, club_id=deal.buyer_club_id,
                transfer_amount=bonus, wage_weekly=max(Decimal("0"), wage_delta),
            )
        except ValueError as exc:
            raise ValueError(_CANNOT_FUND_TERMS) from exc
        await clubs_module.service.commit_budget(
            db, club_id=deal.buyer_club_id,
            transfer_amount=bonus, wage_weekly=max(Decimal("0"), wage_delta),
        )
    if wage_delta < 0:
        # Release no more than this deal committed: the offer's wage, which
        # old_wage is. A lower agreed wage frees only the difference.
        release = min(-wage_delta, old_wage)
        fin = await clubs_module.service.get_finance_for_update(db, deal.buyer_club_id)
        if fin:
            fin.wage_committed_weekly = max(Decimal("0"), fin.wage_committed_weekly - release)

    deal.agreed_wage_weekly = new_wage if new_wage > 0 else deal.agreed_wage_weekly
    deal.signing_bonus = bonus if bonus > 0 else None
    deal.contract_length_years = pt.length_years
    deal.contract_end_date = pt.contract_end_date
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PERSONAL_TERMS_APPLIED",
        actor_user_id=actor_user_id,
        payload={
            "wage_weekly": str(new_wage),
            "signing_bonus": str(bonus),
            "contract_length_years": pt.length_years,
            "contract_end_date": str(pt.contract_end_date) if pt.contract_end_date else None,
        },
        description="Consented personal terms became the deal's contract terms",
    )


async def advance_deal(
    db: AsyncSession,
    deal: Deal,
    *,
    actor_club_id: uuid.UUID | None = None,
    is_staff: bool = False,
    is_mandated_agent: bool = False,
    actor_user_id: uuid.UUID | None = None,
) -> Deal:
    """Advance deal to next stage.

    Stage rules:
    - AGREEMENT → PERSONAL_TERMS: clubs or staff. Every deal — mandated or not —
      passes through personal-terms consent; a mandated deal instead reaches
      PERSONAL_TERMS via the AGENT_NEGOTIATION branch below and never sits at
      AGREEMENT in the first place (see offers/service.py _maybe_invite_agent).
    - AGENT_NEGOTIATION → PERSONAL_TERMS: the mandated agent, clubs, or staff,
      once both sides agreed — the agent runs this stage end to end, so they
      trigger its exit too, same as they can act as the player's proxy above.
    - PERSONAL_TERMS → PAPERWORK: clubs or staff, once the player has consented
    - PAPERWORK → CONFIRMED: staff only (clubs get 403 hint via ValueError).
      Item 5: this also flips status to PENDING_COMPLETION with an SLA
      deadline — everything is agreed, only administrative execution is left.
    - CONFIRMED → COMPLETED: clubs or staff (triggers player transfer), unless
      a real-world move holds it (players/real_world.completion_hold) or the
      buying club's transfer window is closed (transfer_window/service.py)
    """
    await _lock(db, deal, "status", "stage")
    if deal.status not in (DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION):
        raise ValueError("Only IN_PROGRESS or PENDING_COMPLETION deals can be advanced")

    _require_party(deal, actor_club_id, is_staff, is_mandated_agent)

    stage = deal.stage

    if stage == DealStage.AGREEMENT:
        # TRA-60: this used to skip straight to PAPERWORK, letting a deal with no
        # agent complete without the player ever consenting to personal terms.
        deal.stage = DealStage.PERSONAL_TERMS

    elif stage == DealStage.AGENT_NEGOTIATION:
        # TRA-127: the club must be AGREED on commission before advancing.
        # Personal terms are a separate proposal + consent, at PERSONAL_TERMS.
        from app.agents.models import AgentNegotiation, AgreementStatus, NegotiationStatus

        neg_result = await db.execute(
            select(AgentNegotiation).where(AgentNegotiation.deal_id == deal.id)
        )
        neg = neg_result.scalar_one_or_none()
        if neg is None:
            raise ValueError("No agent negotiation record found for this deal")
        if neg.club_agreement != AgreementStatus.AGREED:
            raise ValueError("Club has not yet agreed to the agent's commission terms")
        neg.status = NegotiationStatus.TERMS_AGREED
        neg.agreed_at = datetime.now(timezone.utc)
        # TRA-59: copy agreed commission onto deal for quick reads
        deal.agent_commission_pct = neg.commission_pct
        deal.agent_commission_amount = neg.commission_amount
        deal.commission_payer = neg.commission_payer
        deal.commission_agent_id = neg.agent_id
        await _commit_commission(db, deal)
        deal.stage = DealStage.PERSONAL_TERMS

        # TRA-132: create PENDING commission record
        if neg.commission_amount and neg.agent_id:
            from app.agents.service import create_commission_from_negotiation
            await create_commission_from_negotiation(
                db,
                deal_id=deal.id,
                agent_id=neg.agent_id,
                amount=neg.commission_amount,
                pct=neg.commission_pct,
                payer=neg.commission_payer.value if neg.commission_payer else None,
            )

    elif stage == DealStage.PERSONAL_TERMS:
        from app.agents.models import AgreementStatus

        pt = await get_personal_terms(db, deal.id)
        if pt is None:
            raise ValueError("Personal terms have not been set yet")
        if pt.player_consent != AgreementStatus.AGREED:
            raise ValueError("Player has not consented to the personal terms")
        # TX-13: another deal already past personal terms wins; this one can't follow.
        await require_no_committed_deal(db, deal.player_id, exclude_id=deal.id)
        await _apply_consented_terms(db, deal, pt, actor_user_id=actor_user_id)
        deal.stage = DealStage.PAPERWORK
        # P1.2 for free agents and pre-contracts, and since TX-13 for every
        # deal: rival offers and parallel deals stay open until the player
        # consents to personal terms; once he has, they're rejected and
        # called off. (A January sale reaching paperwork ends a pre-contract
        # still at personal terms, and the other way round.)
        if deal.deal_type in (DealType.FREE_TRANSFER, DealType.PRE_CONTRACT):
            from app.offers.service import reject_offers_for_player

            await reject_offers_for_player(db, deal.player_id)
        await collapse_rival_deals(db, deal, reason="Player agreed personal terms with another club")

    elif stage == DealStage.PAPERWORK:
        # The clubs complete the checklist, and its last step moves the deal
        # on (complete_paperwork_step / upsert_medical_check). Advancing it
        # directly is the staff override.
        if not is_staff:
            raise ValueError(
                "Complete the paperwork checklist — the deal moves on when every step is done"
            )
        # TRA-61: block if medical check exists and is FAILED (missing = not yet done, allowed)
        mc_result = await db.execute(
            select(MedicalCheck).where(MedicalCheck.deal_id == deal.id)
        )
        mc = mc_result.scalar_one_or_none()
        if mc is not None and mc.status == MedicalStatus.FAILED:
            raise ValueError("Cannot advance: medical check has failed")
        _enter_confirmed(deal)

    elif stage == DealStage.CONFIRMED:
        # P1.2: Bosman pre-contracts take effect on the existing contract's
        # expiry date (`effective_date`), never moving the player mid-season.
        if (
            deal.deal_type == DealType.PRE_CONTRACT
            and deal.effective_date is not None
            and deal.effective_date > date.today()
            and not is_staff
        ):
            raise ValueError(
                f"Pre-contract transfer cannot complete before {deal.effective_date.isoformat()} — "
                "it completes automatically when the current contract expires"
            )
        # A player API-Football has at another club (not the buyer) waits on
        # staff: the seller may not hold his registration. The staff Complete
        # tool overrides this, with a reason (players/real_world.py).
        from app.players.real_world import completion_hold
        from app.transfer_window.service import completion_hold as window_hold

        if (hold := await completion_hold(db, deal)) is not None:
            raise ValueError(hold)
        # Agreed outside a window: the player can't be registered until it opens.
        if (hold := await window_hold(db, deal)) is not None:
            raise ValueError(hold)
        _require_contract_to_run(deal)
        deal.stage = DealStage.COMPLETED
        await _complete_deal(db, deal)
        await audit_service.emit(
            db,
            entity_type="DEAL", entity_id=deal.id,
            action="DEAL_COMPLETED",
            actor_user_id=actor_user_id,
            description=f"Deal completed — player transferred",
        )
        return deal

    elif stage == DealStage.COMPLETED:
        raise ValueError("Deal is already completed")

    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="STAGE_ADVANCED",
        actor_user_id=actor_user_id,
        payload={"from_stage": stage.value, "to_stage": deal.stage.value},
        description=f"Deal advanced from {stage.value} to {deal.stage.value}",
    )
    await db.flush()
    return deal


async def check_deal_sla_breaches(db: AsyncSession) -> int:
    """Flag PENDING_COMPLETION deals past their SLA deadline and notify both
    clubs — the escalation the gap list found entirely missing (item 5)."""
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(Deal).where(
            Deal.status == DealStatus.PENDING_COMPLETION,
            Deal.sla_deadline < now,
            Deal.sla_escalated_at.is_(None),
        )
    )
    deals = list(result.scalars())

    from app.transfer_window import service as window_service

    count = 0
    for deal in deals:
        # Waiting for a window isn't overdue: the clock starts when it opens.
        if await window_service.completion_hold(db, deal) is not None:
            opens = await window_service.hold_until(db, deal)
            deal.sla_deadline = max(opens or now, now) + timedelta(days=_DEAL_SLA_DAYS)
            continue
        deal.sla_escalated_at = now
        await audit_service.emit(
            db,
            entity_type="DEAL", entity_id=deal.id,
            action="DEAL_SLA_BREACHED",
            description="Deal has been PENDING_COMPLETION past its SLA deadline",
        )
        for club_id in {deal.buyer_club_id, deal.seller_club_id}:
            if club_id is None:
                continue
            await notif_service.notify_club(
                db,
                club_id,
                type=NotificationType.DEAL_SLA_BREACHED,
                message="A deal has been awaiting completion paperwork past its expected deadline",
                link=f"/deals/{deal.id}",
                related_player_id=deal.player_id,
            )
        count += 1

    if deals:
        await db.flush()
    return count


WINDOW_CLOSED_REASON = "The transfer window closed before the deal completed."
_EXPIRY_WARNING = timedelta(hours=48)


async def set_window_expiry(db: AsyncSession, deal: Deal, now: datetime | None = None) -> None:
    """Give a deal that waits for a window the date it collapses unless it
    has completed: the buying club's window close (product ADR 0014)."""
    from app.transfer_window import service as window_service

    if deal.expires_at is None and window_service.waits_for_window(deal):
        deal.expires_at = await window_service.window_close_for(db, deal.buyer_club_id, now)


async def expire_deals(db: AsyncSession) -> int:
    """Job: open deals past their window close collapse, budgets released, and
    both clubs are told. Two days before, both clubs are warned once. Open
    deals made before expiry existed get their date on the first run."""
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    now = datetime.now(timezone.utc)
    open_ = (await db.execute(
        select(Deal).options(selectinload(Deal.player))
        .where(Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION]))
    )).scalars().all()

    async def tell(deal: Deal, ntype, message: str, **kw) -> None:
        for club_id in {deal.buyer_club_id, deal.seller_club_id} - {None}:
            await notif_service.notify_club(
                db, club_id, type=ntype, message=message, link=f"/deals/{deal.id}",
                related_player_id=deal.player_id, **kw,
            )

    collapsed = 0
    for deal in open_:
        await set_window_expiry(db, deal, now)
        if deal.expires_at is None:
            continue
        due = deal.expires_at if deal.expires_at.tzinfo else deal.expires_at.replace(tzinfo=timezone.utc)
        name = deal.player.name if deal.player else "the player"
        if due <= now:
            await collapse_deal(
                db, deal, actor_club_id=deal.buyer_club_id, is_staff=True, by_club=False,
                reason=WINDOW_CLOSED_REASON,
            )
            await tell(deal, NotificationType.DEAL_COLLAPSED,
                       f"Deal for {name} has collapsed: the transfer window closed before it completed")
            collapsed += 1
        elif due - now <= _EXPIRY_WARNING and deal.expiry_warned_at is None:
            deal.expiry_warned_at = now
            await tell(deal, NotificationType.DEAL_EXPIRING,
                       f"The deal for {name} collapses when the window closes unless it completes",
                       group_key=f"deal:{deal.id}", deadline_at=due)
    await db.flush()
    return collapsed


async def collapse_deal(
    db: AsyncSession,
    deal: Deal,
    *,
    actor_club_id: uuid.UUID,
    is_staff: bool = False,
    actor_user_id: uuid.UUID | None = None,
    reason: str | None = None,
    by_club: bool = True,
) -> Deal:
    """Collapse a deal — releases buyer's committed budget.

    `reason`, optional, is stored on the audit event, which both clubs can
    read on the deal's timeline. `by_club` is False for the staff override,
    so the deal doesn't say a club called it off.

    Item 4: a collapsed deal used to leave the world exactly as it was at the
    moment of acceptance — the originating sale stayed CLOSED forever and past
    bidders were never told they could come back. Reopen the sale (if any) and
    let every club that had made an offer on it know it's live again.
    """
    await _lock(db, deal, "status", "stage")
    if deal.status in (DealStatus.COMPLETED, DealStatus.COLLAPSED):
        raise ValueError(f"This deal is already {deal.status.value.lower()}")

    _require_party(deal, actor_club_id, is_staff)
    # D3: once a transfer reaches CONFIRMED (PENDING_COMPLETION), clubs cannot
    # unilaterally collapse it. Both clubs agreeing cancels it (TX-17,
    # request_cancellation); otherwise TransferEx staff.
    if not is_staff and (
        deal.status == DealStatus.PENDING_COMPLETION or deal.stage == DealStage.CONFIRMED
    ):
        raise PermissionError(
            "This transfer is confirmed, so it's cancelled only if both clubs agree. Ask the other club to cancel it with you."
        )
    if (
        not is_staff
        and deal.seller_club_id is not None
        and actor_club_id == deal.seller_club_id
        and _seller_has_no_veto(deal)
    ):
        raise PermissionError("The current club cannot unilaterally collapse a pre-contract or release-clause transfer")

    # Release everything the buyer has committed to this deal: the fee, any
    # add-ons held with it, the agent's commission, a signing bonus committed
    # at personal terms, and the wage. The wage used to be released only when there was a fee, so a
    # collapsed free-agent signing kept its wage committed for good.
    addons = sum(
        (c.amount for c in (await db.execute(
            select(DealClause).where(DealClause.deal_id == deal.id)
        )).scalars()),
        Decimal("0"),
    )
    transfer = (
        (deal.agreed_fee or Decimal("0")) + addons + (deal.signing_bonus or Decimal("0")) + deal.buyer_commission
    )
    finance = await clubs_module.service.get_finance_for_update(db, deal.buyer_club_id)
    if finance:
        if transfer > 0:
            finance.transfer_committed = max(Decimal("0"), finance.transfer_committed - transfer)
        # A loan committed only the borrowing club's share of the wage.
        wage = deal.agreed_wage_weekly or Decimal("0")
        if deal.deal_type == DealType.LOAN and deal.wage_split_pct is not None:
            wage = (wage * deal.wage_split_pct).quantize(Decimal("0.01"))
        if wage > 0:
            finance.wage_committed_weekly = max(Decimal("0"), finance.wage_committed_weekly - wage)

    deal.status = DealStatus.COLLAPSED
    # CR #18: cancel any PENDING agent commission so collapsed deals never
    # inflate the agent's pipeline total.
    from app.agents.models import AgentCommission, CommissionStatus
    await db.execute(
        update(AgentCommission)
        .where(
            AgentCommission.deal_id == deal.id,
            AgentCommission.status == CommissionStatus.PENDING,
        )
        .values(status=CommissionStatus.CANCELLED)
    )
    reason = (reason or "").strip() or None
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="DEAL_COLLAPSED",
        actor_user_id=actor_user_id,
        payload={"reason": reason, "club_id": str(actor_club_id) if by_club else None},
        description="Deal collapsed — committed budget released" + (f". Reason: {reason}" if reason else ""),
    )

    if deal.sale_id:
        await _reopen_sale_after_collapse(db, deal)

    # P1.4: if this was a loan-conversion deal (option/obligation), clear
    # conversion_deal_id on the loan so the loan isn't stranded pointing at a
    # collapsed deal.
    from app.loans.models import PlayerLoan

    await db.execute(
        update(PlayerLoan)
        .where(PlayerLoan.conversion_deal_id == deal.id)
        .values(conversion_deal_id=None)
    )

    await db.flush()
    return deal


# ── Mutual cancellation of a confirmed transfer (TX-17) ──────────────────────
# D3: once a transfer is confirmed, neither club can call it off alone. One
# club asks, with a reason; the other agrees, and the deal collapses as any
# other would (budgets released, sale reopened), or declines. Each step is
# audited and the other club is told. A transfer with no selling club, or
# one the current club can't veto (pre-contract, release clause), isn't the
# clubs' to cancel between them: that stays with TransferEx staff.


def _require_cancellable(deal: Deal, club_id: uuid.UUID) -> None:
    if deal.status not in OPEN_DEAL_STATUSES:
        raise ValueError(f"This deal is already {deal.status.value.lower()}")
    if deal.seller_club_id is None or _seller_has_no_veto(deal):
        raise PermissionError("This transfer can only be cancelled by TransferEx staff. Contact them with a reason.")
    if club_id not in (deal.buyer_club_id, deal.seller_club_id):
        raise PermissionError("Only the two clubs can cancel this transfer")
    if not (deal.stage == DealStage.CONFIRMED or deal.status == DealStatus.PENDING_COMPLETION):
        raise ValueError("Until the transfer is confirmed, either club can call it off from the deal page")


def _other_club(deal: Deal, club_id: uuid.UUID) -> uuid.UUID:
    return deal.seller_club_id if club_id == deal.buyer_club_id else deal.buyer_club_id


async def _tell_other_club(db: AsyncSession, deal: Deal, club_id: uuid.UUID, ntype, message: str) -> None:
    from app.notifications import service as notif_service

    await notif_service.notify_club(
        db, _other_club(deal, club_id), type=ntype, message=message, link=f"/deals/{deal.id}",
        related_player_id=deal.player_id, related_club_id=club_id,
    )


async def request_cancellation(db: AsyncSession, deal: Deal, *, actor_club_id: uuid.UUID,
                               actor_user_id: uuid.UUID, reason: str) -> Deal:
    from app.audit import service as audit_service
    from app.notifications.models import NotificationType

    await _lock(db, deal, "status", "stage")
    _require_cancellable(deal, actor_club_id)
    if deal.cancellation_requested_by_club_id is not None:
        raise ValueError("A cancellation has already been asked for on this transfer")
    deal.cancellation_requested_by_club_id = actor_club_id
    deal.cancellation_reason = reason.strip()
    deal.cancellation_requested_at = datetime.now(timezone.utc)
    await audit_service.emit(
        db, entity_type="DEAL", entity_id=deal.id, action="DEAL_CANCELLATION_REQUESTED", actor_user_id=actor_user_id,
        payload={"club_id": str(actor_club_id), "reason": deal.cancellation_reason},
        description=f"Asked the other club to cancel the transfer: {deal.cancellation_reason}",
    )
    name = deal.player.name if deal.player else "the player"
    await _tell_other_club(db, deal, actor_club_id, NotificationType.DEAL_CANCELLATION_REQUESTED,
                           f"The other club asks to cancel the transfer of {name}: {deal.cancellation_reason}")
    await db.flush()
    return deal


async def answer_cancellation(db: AsyncSession, deal: Deal, *, actor_club_id: uuid.UUID, actor_user_id: uuid.UUID,
                              agree: bool, note: str | None = None) -> Deal:
    from app.audit import service as audit_service
    from app.notifications.models import NotificationType

    await _lock(db, deal, "status", "stage")
    _require_cancellable(deal, actor_club_id)
    asked_by = deal.cancellation_requested_by_club_id
    if asked_by is None:
        raise ValueError("No one has asked to cancel this transfer")
    if asked_by == actor_club_id:
        raise PermissionError("The other club has to answer your request. You can take it back instead.")
    reason = deal.cancellation_reason
    name = deal.player.name if deal.player else "the player"
    note = (note or "").strip() or None
    await audit_service.emit(
        db, entity_type="DEAL", entity_id=deal.id,
        action="DEAL_CANCELLATION_AGREED" if agree else "DEAL_CANCELLATION_DECLINED", actor_user_id=actor_user_id,
        payload={"club_id": str(actor_club_id), "reason": reason, "note": note},
        description=("Agreed to cancel the transfer" if agree else "Declined to cancel the transfer") + (f": {note}" if note else ""),
    )
    deal.cancellation_requested_by_club_id = None
    deal.cancellation_reason = None
    deal.cancellation_requested_at = None
    if agree:
        # Both clubs have now agreed: the D3 block is met, so collapse as staff would.
        await collapse_deal(db, deal, actor_club_id=actor_club_id, is_staff=True, actor_user_id=actor_user_id,
                            reason=f"Cancelled by both clubs: {reason}")
    else:
        await _tell_other_club(db, deal, actor_club_id, NotificationType.NEGOTIATION_MESSAGE,
                               f"The other club declined to cancel the transfer of {name}" + (f": {note}" if note else ""))
    await db.flush()
    return deal


async def withdraw_cancellation(db: AsyncSession, deal: Deal, *, actor_club_id: uuid.UUID, actor_user_id: uuid.UUID) -> Deal:
    from app.audit import service as audit_service
    from app.notifications.models import NotificationType

    await _lock(db, deal, "status", "stage")
    _require_cancellable(deal, actor_club_id)
    if deal.cancellation_requested_by_club_id != actor_club_id:
        raise ValueError("There's no cancellation request of yours to take back")
    deal.cancellation_requested_by_club_id = None
    deal.cancellation_reason = None
    deal.cancellation_requested_at = None
    await audit_service.emit(
        db, entity_type="DEAL", entity_id=deal.id, action="DEAL_CANCELLATION_WITHDRAWN", actor_user_id=actor_user_id,
        payload={"club_id": str(actor_club_id)}, description="Took back the request to cancel the transfer",
    )
    name = deal.player.name if deal.player else "the player"
    await _tell_other_club(db, deal, actor_club_id, NotificationType.NEGOTIATION_MESSAGE,
                           f"The other club no longer asks to cancel the transfer of {name}")
    await db.flush()
    return deal


async def execute_due_pre_contracts(db: AsyncSession) -> int:
    """Daily job (P1.2): auto-complete CONFIRMED/PENDING_COMPLETION pre-contract
    deals whose effective_date (previous contract expiry) has arrived."""
    today = date.today()
    due = list((await db.execute(
        select(Deal).where(
            Deal.deal_type == DealType.PRE_CONTRACT,
            Deal.status == DealStatus.PENDING_COMPLETION,
            Deal.stage == DealStage.CONFIRMED,
            Deal.effective_date.is_not(None),
            Deal.effective_date <= today,
        )
    )).scalars())
    completed = 0
    for deal in due:
        await _lock(db, deal, "status", "stage")
        if deal.status != DealStatus.PENDING_COMPLETION or deal.stage != DealStage.CONFIRMED:
            continue
        deal.stage = DealStage.COMPLETED
        await _complete_deal(db, deal)
        await audit_service.emit(
            db,
            entity_type="DEAL",
            entity_id=deal.id,
            action="DEAL_COMPLETED",
            description="Pre-contract effective date reached — player transferred automatically",
        )
        completed += 1
    return completed


async def collapse_details(db: AsyncSession, deal: Deal) -> tuple[str | None, uuid.UUID | None]:
    """(reason, club that collapsed it) from the deal's DEAL_COLLAPSED audit
    event; (None, None) when it isn't collapsed or nothing was recorded."""
    if deal.status != DealStatus.COLLAPSED:
        return None, None
    from app.audit.models import AuditEvent

    ev = (await db.execute(
        select(AuditEvent)
        .where(AuditEvent.entity_type == "DEAL", AuditEvent.entity_id == deal.id, AuditEvent.action == "DEAL_COLLAPSED")
        .order_by(AuditEvent.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    payload = (ev.payload_json if ev else None) or {}
    club = payload.get("club_id")
    return payload.get("reason"), uuid.UUID(club) if club else None


async def _reopen_sale_after_collapse(db: AsyncSession, deal: Deal) -> None:
    """Re-list the originating sale and tell the clubs that made offers on
    it that it's live again. An old auction comes back open to offers:
    auctions are retired (ADR 0011)."""
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.offers.models import Offer
    from app.sales.models import Sale, SaleStatus, SaleType

    sale_result = await db.execute(
        select(Sale).where(Sale.id == deal.sale_id).with_for_update()
    )
    sale = sale_result.scalar_one_or_none()
    if sale is None or sale.status != SaleStatus.CLOSED:
        return

    sale.status = SaleStatus.OPEN
    if sale.sale_type == SaleType.AUCTION:
        sale.sale_type = SaleType.OPEN_TO_OFFERS
    await db.flush()
    from app.sales.service import sync_listed_flag

    await sync_listed_flag(db, sale.player_id)

    offerers = set((await db.execute(select(Offer.from_club_id).where(Offer.sale_id == sale.id))).scalars())
    offerers.discard(deal.buyer_club_id)  # already notified via DEAL_COLLAPSED

    for club_id in offerers:
        await notif_service.notify_club(
            db,
            club_id,
            type=NotificationType.SALE_REOPENED,
            message="A deal for a player you made an offer on has collapsed — he's listed again",
            link=f"/sales/{sale.id}",
            related_player_id=sale.player_id,
        )


async def add_note(
    db: AsyncSession,
    deal: Deal,
    *,
    author_club_id: uuid.UUID,
    body: str,
) -> DealNote:
    _require_party(deal, author_club_id)
    note = DealNote(deal_id=deal.id, author_club_id=author_club_id, body=body)
    db.add(note)
    await db.flush()
    return note


async def staff_complete(db: AsyncSession, deal: Deal, *, actor_user_id: uuid.UUID | None = None) -> Deal:
    """Staff override: force deal to COMPLETED, creating contract."""
    await _lock(db, deal, "status", "stage")
    if deal.status == DealStatus.COMPLETED:
        raise ValueError("Deal is already completed")
    if deal.status == DealStatus.COLLAPSED:
        raise ValueError("Cannot complete a collapsed deal")
    _require_contract_to_run(deal)

    deal.stage = DealStage.COMPLETED
    await _complete_deal(db, deal)
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="DEAL_COMPLETED",
        actor_user_id=actor_user_id,
        description="Deal force-completed by staff",
    )
    return deal


async def staff_collapse(db: AsyncSession, deal: Deal, *, actor_user_id: uuid.UUID | None = None) -> Deal:
    """Staff override: force deal to COLLAPSED."""
    return await collapse_deal(
        db, deal, actor_club_id=deal.buyer_club_id, is_staff=True, actor_user_id=actor_user_id, by_club=False,
    )


# ── Internal ──────────────────────────────────────────────────────────────────


async def _complete_deal(db: AsyncSession, deal: Deal) -> None:
    """Execute the transfer: settle finance for both clubs, then swap the contract."""
    # TX-13: whatever else was open for him ends here; he can't move twice.
    await collapse_rival_deals(db, deal, reason="The player completed a transfer with another club")
    # A LOAN moves the registration without moving ownership, so it takes its
    # own path (feature_spec/loan-transfers.md phase 2). Everything in the
    # permanent path below would be wrong for one, irreversibly: it deactivates
    # the seller's contract for good, hands the player to the buyer, credits the
    # full fee and releases the seller's whole wage commitment.
    if deal.deal_type == DealType.LOAN:
        await _complete_loan_deal(db, deal)
        return

    # A permanent deal completing for a player who is out on loan ends that
    # loan, whichever of the two ways it happened:
    #
    #   - the *loanee* is the buyer: they bought him, via an option they
    #     exercised or an obligation that crystallised at expiry (D7);
    #   - anyone else is the buyer: the parent sold him out from under the loan
    #     (D6) — realistic, and blocking it would make a loaned player
    #     unsellable for up to a year.
    #
    # This runs before the permanent path so the loanee's registration and wage
    # are unwound first, and the parent is deliberately not restored: the
    # buyer's contract is about to be created, and two active contracts is a
    # state normalize_player_status cannot represent.
    active_loan = await loans_service.get_active_loan(db, deal.player_id)
    if active_loan is not None:
        if deal.buyer_club_id == active_loan.loanee_club_id:
            reason = (
                LoanEndReason.OBLIGATION
                if active_loan.obligation_to_buy
                else LoanEndReason.OPTION_EXERCISED
            )
        else:
            reason = LoanEndReason.PARENT_SOLD
        await loans_service.end_loan(
            db, active_loan, reason=reason, restore_parent=False
        )

    now = datetime.now(timezone.utc)
    deal.status = DealStatus.COMPLETED
    deal.completed_at = now

    player_result = await db.execute(select(Player).where(Player.id == deal.player_id))
    player = player_result.scalar_one_or_none()
    if player is None:
        raise ValueError("Player not found")

    # For LOAN deals use loan_fee if set, otherwise agreed_fee.
    fee = (
        deal.loan_fee
        if deal.deal_type == DealType.LOAN and deal.loan_fee is not None
        else deal.agreed_fee
    ) or Decimal("0")
    new_wage = deal.agreed_wage_weekly or Decimal("0")

    # TRA-58: if an instalment schedule exists, transfer_spent is driven by mark-paid, not here.
    inst_count_result = await db.execute(
        select(func.count()).where(DealInstalment.deal_id == deal.id)
    )
    has_instalments = (inst_count_result.scalar_one() or 0) > 0

    # Capture the seller's outgoing wage BEFORE the contract is deactivated.
    old_wage = Decimal("0")
    if deal.seller_club_id:
        old_wage = (
            await db.execute(
                select(Contract.wage_weekly)
                .where(
                    Contract.player_id == deal.player_id,
                    Contract.club_id == deal.seller_club_id,
                    Contract.is_active == True,  # noqa: E712
                )
                .limit(1)
            )
        ).scalar_one_or_none() or Decimal("0")

    # Lock both finance rows in deterministic order (sorted by club_id) to avoid deadlock.
    club_ids = [deal.buyer_club_id] + ([deal.seller_club_id] if deal.seller_club_id else [])
    finances = {}
    for cid in sorted(club_ids, key=str):
        finances[cid] = await clubs_module.service.get_finance_for_update(db, cid)
    buyer_fin = finances.get(deal.buyer_club_id)
    seller_fin = finances.get(deal.seller_club_id) if deal.seller_club_id else None

    # Add-ons were held (reserved, then committed) because a club must be able
    # to pay them if they fall due. Once the deal completes they are tracked
    # per clause instead, so their hold is released rather than left committed
    # indefinitely — which is what happened before, for the free-form add_ons.
    addons = sum(
        (c.amount for c in (await db.execute(
            select(DealClause).where(DealClause.deal_id == deal.id)
        )).scalars()),
        Decimal("0"),
    )
    # Paid on completion whatever the fee's schedule: committed → spent.
    on_signing = (deal.signing_bonus or Decimal("0")) + deal.buyer_commission

    # Buyer: fee committed → spent (when instalments exist, unpaid instalments
    # stay held in transfer_committed until mark_instalment_paid moves each
    # payment to transfer_spent — CR #11); wage committed → reserved.
    if buyer_fin:
        if addons > 0:
            buyer_fin.transfer_committed = max(Decimal("0"), buyer_fin.transfer_committed - addons)
        # The signing bonus, and the agent's commission, which is due now.
        if on_signing > 0:
            buyer_fin.transfer_committed = max(Decimal("0"), buyer_fin.transfer_committed - on_signing)
            buyer_fin.transfer_spent += on_signing
        if fee > 0 and not has_instalments:
            buyer_fin.transfer_committed = max(Decimal("0"), buyer_fin.transfer_committed - fee)
            buyer_fin.transfer_spent += fee
        if new_wage > 0:
            buyer_fin.wage_committed_weekly = max(
                Decimal("0"), buyer_fin.wage_committed_weekly - new_wage
            )
            buyer_fin.wage_reserved_weekly += new_wage

    # Seller: credit fee to budget; release the departing player's wage (clamped).
    # Item 7: when an instalment schedule exists, the seller is credited
    # per-instalment in mark_instalment_paid as each one actually gets paid —
    # crediting the full fee here too would let the seller spend money before
    # the buyer has actually paid it.
    if seller_fin:
        if fee > 0 and not has_instalments:
            seller_fin.transfer_budget_total += fee
        if old_wage > 0:
            seller_fin.wage_reserved_weekly = max(
                Decimal("0"), seller_fin.wage_reserved_weekly - old_wage
            )

    # Deactivate active contracts with the seller
    if deal.seller_club_id:
        await db.execute(
            update(Contract)
            .where(
                Contract.player_id == deal.player_id,
                Contract.club_id == deal.seller_club_id,
                Contract.is_active == True,  # noqa: E712
            )
            .values(is_active=False)
        )

    # TRA-57 / CR #13: surface sell-on obligation only when the club that
    # originally bought the player with a sell-on clause is the one reselling him.
    if deal.seller_club_id and fee > 0:
        prior_result = await db.execute(
            select(Deal)
            .where(
                Deal.player_id == deal.player_id,
                Deal.id != deal.id,
                Deal.status == DealStatus.COMPLETED,
                Deal.buyer_club_id == deal.seller_club_id,
                Deal.sell_on_pct.is_not(None),
                Deal.seller_club_id.is_not(None),
            )
            .order_by(Deal.completed_at.desc())
            .limit(1)
        )
        prior_deal = prior_result.scalar_one_or_none()
        if prior_deal and prior_deal.sell_on_pct and prior_deal.sell_on_pct > 0:
            from app.notifications import service as notif_service
            from app.notifications.models import NotificationType

            pct = float(prior_deal.sell_on_pct) * 100
            obligation = fee * prior_deal.sell_on_pct
            await notif_service.notify_club(
                db,
                uuid.UUID(str(prior_deal.seller_club_id)),
                type=NotificationType.DEAL_SELL_ON,
                message=(
                    f"Sell-on clause triggered: {player.name} has been resold. "
                    f"You are owed {pct:.1f}% (≈£{obligation:,.0f})"
                ),
                link="/club/finance",
                related_player_id=deal.player_id,
            )

    # Clear open_to_offers — the flag belongs to the seller's context; new owner decides fresh
    player.open_to_offers = False

    # Create new contract with buyer (also normalizes player status internally).
    # Wage and length are the personal terms the player consented to (carried
    # onto the deal when it left PERSONAL_TERMS). Terms agreed as a number of
    # years, before end dates, run that long from today, as he agreed them; a
    # deal with neither gets no end date.
    today = now.date()
    await players_service.create_contract(
        db,
        player=player,
        club_id=deal.buyer_club_id,
        start_date=today,
        end_date=deal.contract_end_date
        or (_add_years(today, deal.contract_length_years) if deal.contract_length_years else None),
        wage_weekly=deal.agreed_wage_weekly,
        notes=(
            f"Signing bonus {deal.signing_bonus:,.0f}" if deal.signing_bonus else None
        ),
    )

    # TRA-132: confirm any pending commission for this deal
    from app.agents.models import AgentCommission as _AgentCommission
    from app.agents.service import confirm_commission
    comm_result = await db.execute(
        select(_AgentCommission).where(_AgentCommission.deal_id == deal.id)
    )
    existing_commission = comm_result.scalar_one_or_none()
    if existing_commission:
        await confirm_commission(db, existing_commission)

    await db.flush()


async def _complete_loan_deal(db: AsyncSession, deal: Deal) -> None:
    """Execute a loan: move the registration, leave ownership where it is.

    The difference from the permanent path is the whole point of the feature.
    The parent's contract is *suspended*, not ended, and its id is recorded on
    the loan so the return restores the agreement they already had rather than
    inventing a new one. The loanee gets a contract that expires on the loan's
    end date, which makes them the club with the single active contract — so
    `current_club_id` becomes the loanee and the player shows up in their squad
    and their wage bill, while `get_owning_club_id` keeps answering the parent.

    Wage: the loanee takes on their agreed share and the parent is relieved of
    exactly that same amount, keeping the remainder. Relief is the share rather
    than the parent's whole contract wage, because the parent goes on paying
    their part for the duration.
    """
    now = datetime.now(timezone.utc)
    deal.status = DealStatus.COMPLETED
    deal.completed_at = now

    player = (
        await db.execute(select(Player).where(Player.id == deal.player_id))
    ).scalar_one_or_none()
    if player is None:
        raise ValueError("Player not found")
    if deal.seller_club_id is None:
        raise ValueError("A loan needs a parent club")
    if deal.loan_start is None or deal.loan_end is None:
        raise ValueError("A loan deal must carry both loan dates")

    fee = (deal.loan_fee if deal.loan_fee is not None else deal.agreed_fee) or Decimal("0")
    split = deal.wage_split_pct if deal.wage_split_pct is not None else Decimal("1")
    wage_share = ((deal.agreed_wage_weekly or Decimal("0")) * split).quantize(Decimal("0.01"))

    # TRA-58: an instalment schedule drives transfer_spent from mark-paid instead.
    inst_count = (
        await db.execute(select(func.count()).where(DealInstalment.deal_id == deal.id))
    ).scalar_one() or 0
    has_instalments = inst_count > 0

    # The parent's contract, captured before it is suspended.
    parent_contract = (
        await db.execute(
            select(Contract).where(
                Contract.player_id == deal.player_id,
                Contract.club_id == deal.seller_club_id,
                Contract.is_active == True,  # noqa: E712
            )
        )
    ).scalars().first()

    # Lock both finance rows in a deterministic order (sorted by club_id), the
    # same deadlock guard the permanent path uses.
    finances = {}
    for cid in sorted([deal.buyer_club_id, deal.seller_club_id], key=str):
        finances[cid] = await clubs_module.service.get_finance_for_update(db, cid)
    loanee_fin = finances.get(deal.buyer_club_id)
    parent_fin = finances.get(deal.seller_club_id)

    # Loanee: fee committed -> spent; wage committed -> reserved for the term.
    if loanee_fin:
        if fee > 0:
            loanee_fin.transfer_committed = max(
                Decimal("0"), loanee_fin.transfer_committed - fee
            )
            if not has_instalments:
                loanee_fin.transfer_spent += fee
        if deal.buyer_commission > 0:  # due on completion, as on the permanent path
            loanee_fin.transfer_committed = max(
                Decimal("0"), loanee_fin.transfer_committed - deal.buyer_commission
            )
            loanee_fin.transfer_spent += deal.buyer_commission
        if wage_share > 0:
            loanee_fin.wage_committed_weekly = max(
                Decimal("0"), loanee_fin.wage_committed_weekly - wage_share
            )
            loanee_fin.wage_reserved_weekly += wage_share

    # Parent: banks the loan fee, and is relieved of the share the loanee took
    # on — not the whole wage, which is what a permanent sale would release.
    if parent_fin:
        if fee > 0 and not has_instalments:
            parent_fin.transfer_budget_total += fee
        if wage_share > 0:
            parent_fin.wage_reserved_weekly = max(
                Decimal("0"), parent_fin.wage_reserved_weekly - wage_share
            )

    # Suspend the parent's contract. Deliberately not create_contract's
    # deactivate-all: the id has to be captured first so the return can restore
    # this exact row.
    if parent_contract is not None:
        parent_contract.is_active = False
        await db.flush()

    # No sell-on here, unlike the permanent path: a loan is not a resale, and
    # triggering a previous owner's clause on one would be a real mispayment.

    # The loanee's registration, ending when the loan does.
    loanee_contract = await players_service.create_contract(
        db,
        player=player,
        club_id=deal.buyer_club_id,
        start_date=deal.loan_start,
        end_date=deal.loan_end,
        wage_weekly=deal.agreed_wage_weekly,
        notes=f"Loan spell, returns {deal.loan_end}",
    )

    # The flag belongs to whoever holds him; the parent decides afresh on return.
    player.open_to_offers = False

    await loans_service.start_loan(
        db,
        deal=deal,
        player=player,
        parent_contract=parent_contract,
        loanee_contract=loanee_contract,
        loanee_wage_share=wage_share,
    )

    # TRA-132: confirm any pending commission, same as the permanent path.
    from app.agents.models import AgentCommission as _AgentCommission
    from app.agents.service import confirm_commission

    existing_commission = (
        await db.execute(
            select(_AgentCommission).where(_AgentCommission.deal_id == deal.id)
        )
    ).scalar_one_or_none()
    if existing_commission:
        await confirm_commission(db, existing_commission)

    await db.flush()


# ── TRA-61: medical check ────────────────────────────────────────────────────


async def get_medical_check(db: AsyncSession, deal_id: uuid.UUID) -> MedicalCheck | None:
    result = await db.execute(
        select(MedicalCheck).where(MedicalCheck.deal_id == deal_id)
    )
    return result.scalar_one_or_none()


async def upsert_medical_check(
    db: AsyncSession,
    deal: Deal,
    *,
    status: MedicalStatus,
    notes: str | None = None,
    is_staff: bool = False,
    actor_user_id: uuid.UUID | None = None,
    actor_club_id: uuid.UUID | None = None,
) -> MedicalCheck:
    """Record the medical. The buying club runs it and records the result
    while the deal is at PAPERWORK; staff can record it at any time. A passed
    medical is a paperwork step, so it may be the one that completes the
    checklist; a failed one blocks the deal from moving on."""
    if not is_staff:
        if actor_club_id is None or actor_club_id != deal.buyer_club_id:
            raise PermissionError("The buying club records the medical")
        if deal.stage != DealStage.PAPERWORK:
            raise ValueError("The medical is recorded at the paperwork stage")
    await _lock(db, deal, "status", "stage")

    mc = await get_medical_check(db, deal.id)
    if mc is None:
        mc = MedicalCheck(deal_id=deal.id)
        db.add(mc)

    mc.status = status
    mc.notes = notes
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="MEDICAL_CHECK_UPDATED",
        actor_user_id=actor_user_id,
        payload={"status": status.value},
        description=f"Medical check recorded: {status.value}",
    )
    # The checklist reads the deal's medical; make sure it is this one.
    deal.medical_check = mc
    await _finish_paperwork_if_complete(db, deal, actor_user_id=actor_user_id)
    return mc


# ── TRA-60: personal terms ───────────────────────────────────────────────────


async def get_personal_terms(db: AsyncSession, deal_id: uuid.UUID) -> PersonalTerms | None:
    result = await db.execute(
        select(PersonalTerms).where(PersonalTerms.deal_id == deal_id)
    )
    return result.scalar_one_or_none()


def check_terms_values(wage_weekly: Decimal | None, signing_bonus: Decimal | None, length_years: int | None) -> None:
    """The request schema's limits, again for callers that skip it (the demo's
    house sides): a positive wage, no negative bonus, a contract of one year
    up to `max_contract_years`."""
    from app.config import settings

    if wage_weekly is not None and wage_weekly <= 0:
        raise ValueError("The weekly wage must be more than zero")
    if signing_bonus is not None and signing_bonus < 0:
        raise ValueError("The signing bonus can't be negative")
    if length_years is not None and not 1 <= length_years <= settings.max_contract_years:
        raise ValueError(f"The contract must run 1 to {settings.max_contract_years} years")


async def set_personal_terms(
    db: AsyncSession,
    deal: Deal,
    *,
    agent_profile_id: uuid.UUID | None,
    wage_weekly: Decimal | None,
    signing_bonus: Decimal | None,
    length_years: int | None,
    actor_user_id: uuid.UUID | None = None,
    side: str = "BUYER",
    note: str | None = None,
    contract_end_date: date | None = None,
) -> PersonalTerms:
    """Propose personal terms, or counter the other side's (ADR 0012).

    The contract's end is agreed as a date. A caller that names years instead
    gets the 30 June that gives at least that many (contract_end_for_years).

    `side` is "BUYER" for the buying club or "PLAYER" for the player's side
    (his agent or the player himself). The terms on the table are replaced and
    the other side answers: the player's side agrees or declines the club's,
    the club agrees or declines the player side's. Either side may put new
    terms while they're pending: a counter, or revising its own."""
    # A collapsed deal keeps its stage, so the stage check alone let terms be
    # proposed (and consented to) on a deal that had already fallen through.
    if deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("This deal is no longer in progress")
    if deal.stage != DealStage.PERSONAL_TERMS:
        raise ValueError("Deal is not in PERSONAL_TERMS stage")
    if side not in ("BUYER", "PLAYER"):
        raise ValueError("Unknown side")
    check_terms_values(wage_weekly, signing_bonus, length_years)
    if deal.deal_type == DealType.LOAN:
        contract_end_date = None  # the loan's own end date
    elif contract_end_date is not None:
        _, earliest, latest = await _contract_limits(db, deal)
        if not earliest <= contract_end_date <= latest:
            raise ValueError(f"The contract must end between {_day(earliest)} and {_day(latest)}")
        length_years = None
    elif length_years is not None:
        contract_end_date = await contract_end_for_years(db, deal, length_years)

    pt = await get_personal_terms(db, deal.id)
    if pt is None:
        # The player's agent answers the club's terms for his client.
        pt = PersonalTerms(deal_id=deal.id, agent_id=deal.commission_agent_id)
        db.add(pt)

    # The player's agent stays on the terms through the club's counters: he
    # answers them for his client.
    if agent_profile_id is not None:
        pt.agent_id = agent_profile_id
    pt.wage_weekly = wage_weekly
    pt.signing_bonus = signing_bonus
    pt.length_years = length_years
    pt.contract_end_date = contract_end_date
    pt.proposed_by = side
    # Reset consent whenever terms change — and any signed copy recorded with it,
    # which was a signature on the old terms.
    pt.player_consent = "PENDING"  # type: ignore[assignment]
    pt.agreed_at = None
    pt.consent_evidence_attachment_id = None
    await db.flush()
    countered = await _has_rounds(db, deal.id, "PERSONAL_TERMS")
    await record_round(db, deal, "PERSONAL_TERMS", side, {
        "wage_weekly": wage_weekly, "signing_bonus": signing_bonus, "length_years": length_years,
        "contract_end_date": contract_end_date,
    }, note=note, actor_user_id=actor_user_id)
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PERSONAL_TERMS_COUNTERED" if countered else "PERSONAL_TERMS_SET",
        actor_user_id=actor_user_id,
        payload={"side": side, "note": note} if note else {"side": side},
        description=(
            ("The buying club countered the personal terms" if side == "BUYER" else "The player's side countered the personal terms")
            if countered else
            ("Personal terms proposed to the player" if side == "BUYER" else "The player's side proposed personal terms")
        ),
    )
    return pt


async def club_respond_to_terms(
    db: AsyncSession,
    deal: Deal,
    club_id: uuid.UUID,
    agreement: "AgreementStatus",  # type: ignore[name-defined]
    *,
    reason: str | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> PersonalTerms:
    """The buying club answers the player side's terms (ADR 0012): agreeing
    them agrees the terms; declining ends the transfer."""
    from app.agents.models import AgreementStatus

    if deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("This deal is no longer in progress")
    if deal.stage != DealStage.PERSONAL_TERMS:
        raise ValueError("Deal is not in PERSONAL_TERMS stage")
    if club_id != deal.buyer_club_id:
        raise ValueError("Only the buying club answers the player's terms")
    pt = await get_personal_terms(db, deal.id)
    if pt is None or pt.player_consent != "PENDING":
        raise ValueError("There are no terms waiting for an answer")
    if agreement == AgreementStatus.AGREED and pt.proposed_by != "PLAYER":
        raise ValueError("These are your terms: the player's side answers them")

    if agreement == AgreementStatus.AGREED:
        pt.player_consent = AgreementStatus.AGREED
        pt.agreed_at = datetime.now(timezone.utc)
    deal.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PERSONAL_TERMS_CLUB_RESPONDED",
        actor_user_id=actor_user_id,
        payload={"agreement": agreement.value},
        description=f"The buying club {agreement.value.lower()} the player's terms",
    )
    if agreement == AgreementStatus.DECLINED:
        await collapse_deal(
            db, deal, actor_club_id=deal.buyer_club_id, is_staff=True, actor_user_id=actor_user_id, reason=reason,
        )
    return pt


# ── Negotiation rounds (ADR 0012) ─────────────────────────────────────────────


def _plain(v):
    return str(v) if isinstance(v, (Decimal, date)) else getattr(v, "value", v)


async def record_round(
    db: AsyncSession, deal: Deal, kind: str, side: str, terms: dict, *,
    note: str | None = None, actor_user_id: uuid.UUID | None = None,
) -> TermProposal:
    deal.updated_at = datetime.now(timezone.utc)  # a round is movement on the deal
    row = TermProposal(deal_id=deal.id, kind=kind, side=side,
                       terms={k: _plain(v) for k, v in terms.items()},
                       note=(note or "").strip() or None, created_by_user_id=actor_user_id)
    db.add(row)
    await db.flush()
    return row


async def _has_rounds(db: AsyncSession, deal_id: uuid.UUID, kind: str) -> bool:
    return (await db.execute(select(TermProposal.id).where(
        TermProposal.deal_id == deal_id, TermProposal.kind == kind).limit(1))).first() is not None


async def list_term_proposals(db: AsyncSession, deal_id: uuid.UUID, *, kinds: Sequence[str]) -> list[TermProposal]:
    return list((await db.execute(select(TermProposal).where(
        TermProposal.deal_id == deal_id, TermProposal.kind.in_(list(kinds)))
        .order_by(TermProposal.created_at, TermProposal.id))).scalars())


async def player_consent_to_terms(
    db: AsyncSession,
    deal: Deal,
    agreement: "AgreementStatus",  # type: ignore[name-defined]
    actor_user_id: uuid.UUID | None = None,
    recorded_by_club: bool = False,
    evidence_attachment_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> PersonalTerms:
    """Player agrees or declines personal terms. Decline collapses the deal.

    `recorded_by_club`: the buying club entered the answer for a player with no
    account and no agent — kept in the audit trail, since the consent did not
    come from the player's own login."""
    from app.agents.models import AgreementStatus

    if deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("This deal is no longer in progress")
    if deal.stage != DealStage.PERSONAL_TERMS:
        raise ValueError("Deal is not in PERSONAL_TERMS stage")

    pt = await get_personal_terms(db, deal.id)
    if pt is None:
        raise ValueError("No personal terms have been set")
    if agreement == AgreementStatus.AGREED and pt.proposed_by == "PLAYER":
        raise ValueError("These are the player's own terms: the buying club answers them")

    pt.player_consent = agreement
    deal.updated_at = datetime.now(timezone.utc)
    if agreement == AgreementStatus.AGREED:
        pt.agreed_at = datetime.now(timezone.utc)
        pt.consent_evidence_attachment_id = evidence_attachment_id
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PERSONAL_TERMS_CONSENT",
        actor_user_id=actor_user_id,
        payload={
            "agreement": agreement.value,
            "recorded_by": "BUYING_CLUB" if recorded_by_club else None,
            "evidence_attachment_id": str(evidence_attachment_id) if evidence_attachment_id else None,
        },
        description=(
            f"Buying club recorded that the player {agreement.value.lower()} the personal terms"
            if recorded_by_club else f"Player {agreement.value.lower()} the personal terms"
        ),
    )

    if agreement == AgreementStatus.DECLINED:
        await collapse_deal(
            db, deal, actor_club_id=deal.buyer_club_id, is_staff=True, actor_user_id=actor_user_id,
            reason=reason,
        )

    return pt


# ── TRA-127: agent negotiation ────────────────────────────────────────────────


async def get_agent_negotiation(db: AsyncSession, deal_id: uuid.UUID):
    from app.agents.models import AgentNegotiation
    result = await db.execute(
        select(AgentNegotiation).where(AgentNegotiation.deal_id == deal_id)
    )
    return result.scalar_one_or_none()


async def upsert_negotiation_terms(
    db: AsyncSession,
    deal: Deal,
    agent_profile_id: uuid.UUID,
    updates: dict,
    actor_user_id: uuid.UUID | None = None,
    note: str | None = None,
) -> "AgentNegotiation":  # type: ignore[name-defined]
    """Agent creates or updates commission terms proposed to the buying club:
    his first proposal, or his answer to the club's counter (ADR 0012)."""
    from app.agents.models import (
        AgentDealInvitation,
        AgentNegotiation,
        AgreementStatus,
        InvitationStatus,
        NegotiationStatus,
    )

    if deal.stage != DealStage.AGENT_NEGOTIATION:
        raise ValueError("Deal is not in AGENT_NEGOTIATION stage")
    _check_payer(updates.get("commission_payer"))

    neg = await get_agent_negotiation(db, deal.id)
    if neg is None:
        # TRA-127: the first write to a deal's negotiation creates the record and
        # names its agent_id — so this is the one place that must check the caller
        # is actually who was invited, not just any agent on the platform.
        invitation_result = await db.execute(
            select(AgentDealInvitation).where(
                AgentDealInvitation.deal_id == deal.id,
                AgentDealInvitation.agent_id == agent_profile_id,
            )
        )
        invitation = invitation_result.scalar_one_or_none()
        if invitation is None:
            raise ValueError("Only the agent invited to this deal may start the negotiation")
        # P2.3: auto-resolve the pending invitation on first negotiation action.
        if invitation.status == InvitationStatus.PENDING:
            invitation.status = InvitationStatus.ACCEPTED
        neg = AgentNegotiation(deal_id=deal.id, agent_id=agent_profile_id)
        db.add(neg)
    elif neg.agent_id != agent_profile_id:
        raise ValueError("Only the mandated agent may update negotiation terms")
    elif neg.status != NegotiationStatus.IN_PROGRESS:
        raise ValueError("Negotiation is no longer in progress")

    for k, v in updates.items():
        if v is not None:
            setattr(neg, k, v)

    # Commission is naturally negotiated as a percentage ("2% of the fee") —
    # derive the absolute amount from the deal's agreed fee whenever a
    # percentage is set and no explicit amount came with it, so downstream
    # tracking (AgentCommission, deal.agent_commission_amount) isn't silently
    # blank (or stale, after a counter) just because nobody typed the figure.
    if neg.commission_pct is not None and deal.agreed_fee and (
            neg.commission_amount is None or (updates.get("commission_pct") is not None
                                              and updates.get("commission_amount") is None)):
        neg.commission_amount = (neg.commission_pct * deal.agreed_fee).quantize(Decimal("0.01"))
    # A new proposal is the agent's, and waits for the club's answer again.
    neg.proposed_by = "AGENT"
    neg.club_agreement = AgreementStatus.PENDING

    await db.flush()
    await record_round(db, deal, "COMMISSION", "AGENT", _commission_terms(neg),
                       note=note, actor_user_id=actor_user_id)
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="NEGOTIATION_TERMS_UPDATED",
        actor_user_id=actor_user_id,
        payload={k: str(v) for k, v in updates.items() if v is not None},
        description="Agent updated commission terms",
    )
    return neg


# The commission is negotiated between the buying club and the player's agent;
# the selling club takes no part, so neither can commit it to paying (ADR 0012).
COMMISSION_PAYERS = ("BUYER", "PLAYER")


def _check_payer(payer) -> None:
    if payer is not None and getattr(payer, "value", payer) not in COMMISSION_PAYERS:
        raise ValueError("The commission is paid by the buying club or the player: "
                         "the selling club isn't part of this negotiation")


def _commission_terms(neg) -> dict:
    return {"commission_pct": neg.commission_pct, "commission_amount": neg.commission_amount,
            "commission_payer": neg.commission_payer, "additional_conditions": neg.additional_conditions}


async def _open_negotiation(db: AsyncSession, deal: Deal):
    from app.agents.models import NegotiationStatus

    if deal.stage != DealStage.AGENT_NEGOTIATION:
        raise ValueError("Deal is not in AGENT_NEGOTIATION stage")
    neg = await get_agent_negotiation(db, deal.id)
    if neg is None:
        raise ValueError("No agent negotiation record found")
    if neg.status != NegotiationStatus.IN_PROGRESS:
        raise ValueError("Negotiation is no longer in progress")
    return neg


async def club_respond_to_negotiation(
    db: AsyncSession,
    deal: Deal,
    club_id: uuid.UUID,
    agreement: "AgreementStatus",  # type: ignore[name-defined]
    actor_user_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> "AgentNegotiation":  # type: ignore[name-defined]
    """Buying club agrees the agent's commission proposal, or declines, which
    ends the transfer (the club counters with `club_counter_commission`)."""
    from app.agents.models import AgreementStatus, NegotiationStatus

    if club_id != deal.buyer_club_id:
        raise PermissionError("Only the buying club negotiates the agent's commission")
    neg = await _open_negotiation(db, deal)
    if agreement == AgreementStatus.AGREED and neg.proposed_by == "BUYER":
        raise ValueError("That's your counter: the agent answers it")
    if agreement == AgreementStatus.AGREED:
        await _require_commission_budget(db, deal, neg.commission_amount, neg.commission_payer)

    neg.club_agreement = agreement
    deal.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="NEGOTIATION_CLUB_RESPONDED",
        actor_user_id=actor_user_id,
        payload={"agreement": agreement.value},
        description=f"Buying club {agreement.value.lower()} the commission terms",
    )

    if agreement == AgreementStatus.DECLINED:
        neg.status = NegotiationStatus.COLLAPSED
        await collapse_deal(
            db, deal, actor_club_id=deal.buyer_club_id, is_staff=True, actor_user_id=actor_user_id, reason=reason,
        )

    return neg


async def club_counter_commission(
    db: AsyncSession,
    deal: Deal,
    club_id: uuid.UUID,
    *,
    commission_pct: Decimal | None = None,
    commission_amount: Decimal | None = None,
    commission_payer: "CommissionPayer",  # type: ignore[name-defined]
    note: str | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> "AgentNegotiation":  # type: ignore[name-defined]
    """The buying club counters the agent's commission (ADR 0012): its terms go
    on the table and the agent accepts them or proposes again. Supports either a
    percentage of agreed_fee or a flat commission_amount (for £0 deals)."""
    from app.agents.models import AgreementStatus

    if club_id != deal.buyer_club_id:
        raise PermissionError("Only the buying club negotiates the agent's commission")
    neg = await _open_negotiation(db, deal)
    if neg.commission_pct is None and neg.commission_amount is None:
        raise ValueError("The agent hasn't proposed his commission yet")
    if neg.club_agreement != AgreementStatus.PENDING:
        raise ValueError("The commission is already agreed")
    if commission_pct is None and commission_amount is None:
        raise ValueError("Provide either a commission percentage or a flat commission amount")
    if commission_pct is not None and not (Decimal(0) <= commission_pct < Decimal(1)):
        raise ValueError("Commission must be between 0% and 100%")
    if commission_amount is not None and commission_amount < Decimal(0):
        raise ValueError("Commission amount must be non-negative")
    _check_payer(commission_payer)

    neg.commission_pct = commission_pct
    neg.commission_payer = commission_payer
    if commission_amount is not None:
        neg.commission_amount = commission_amount.quantize(Decimal("0.01"))
    elif commission_pct is not None and deal.agreed_fee:
        neg.commission_amount = (commission_pct * deal.agreed_fee).quantize(Decimal("0.01"))
    else:
        neg.commission_amount = None
    await _require_commission_budget(db, deal, neg.commission_amount, neg.commission_payer)
    neg.proposed_by = "BUYER"
    neg.club_agreement = AgreementStatus.PENDING
    await db.flush()
    await record_round(db, deal, "COMMISSION", "BUYER", _commission_terms(neg), note=note, actor_user_id=actor_user_id)
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="NEGOTIATION_COUNTERED",
        actor_user_id=actor_user_id,
        payload={
            "commission_pct": str(commission_pct) if commission_pct is not None else None,
            "commission_amount": str(neg.commission_amount) if neg.commission_amount is not None else None,
            "commission_payer": _plain(commission_payer),
            "note": note,
        },
        description="Buying club countered the agent's commission",
    )
    return neg


async def agent_accept_counter(
    db: AsyncSession, deal: Deal, agent_profile_id: uuid.UUID, *, actor_user_id: uuid.UUID | None = None,
) -> "AgentNegotiation":  # type: ignore[name-defined]
    """The agent accepts the buying club's counter: the commission is agreed."""
    from app.agents.models import AgreementStatus

    neg = await _open_negotiation(db, deal)
    if neg.agent_id != agent_profile_id:
        raise ValueError("Only the mandated agent may answer the club's counter")
    if neg.proposed_by != "BUYER" or neg.club_agreement != AgreementStatus.PENDING:
        raise ValueError("There's no counter from the club to accept")
    neg.club_agreement = AgreementStatus.AGREED
    deal.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="NEGOTIATION_AGENT_ACCEPTED",
        actor_user_id=actor_user_id,
        description="Agent accepted the buying club's commission counter",
    )
    return neg


def _require_party(
    deal: Deal, club_id: uuid.UUID | None, is_staff: bool = False, is_mandated_agent: bool = False,
) -> None:
    if is_staff or is_mandated_agent:
        return
    parties = {deal.buyer_club_id}
    if deal.seller_club_id:
        parties.add(deal.seller_club_id)
    if club_id not in parties:
        raise ValueError("You are not a party to this deal")


# ── TRA-56: loan deal update ──────────────────────────────────────────────────


_TERMS_AGREED_ON_THE_OFFER = {
    "deal_type", "loan_start", "loan_end", "loan_fee",
    "option_to_buy", "obligation_to_buy", "obligation_conditions",
    "sell_on_pct",
}

# The deal room used to be where the payment schedule, add-ons and sell-on were
# set — after the seller had accepted, by either club alone. They are agreed on
# the offer now (offers/service.validate_structure) and copied onto the deal at
# acceptance; here they are only displayed and tracked.
_STRUCTURE_AGREED_ON_THE_OFFER = (
    "The payment schedule, add-ons and sell-on are agreed on the offer and "
    "cannot be changed on the deal — collapse it and re-approach to change them"
)


async def set_fee_visibility(
    db: AsyncSession,
    deal: Deal,
    *,
    actor_club_id: uuid.UUID | None,
    is_staff: bool = False,
    fee_undisclosed: bool,
    actor_user_id: uuid.UUID | None = None,
) -> Deal:
    """D1: toggle whether this deal's fee is hidden ("Undisclosed") on the
    members' transfer feed and excluded from transfer-analytics totals."""
    if deal.status == DealStatus.COLLAPSED:
        raise ValueError("Fee visibility cannot be changed on a collapsed deal")
    if not is_staff:
        parties = {p for p in (deal.buyer_club_id, deal.seller_club_id) if p is not None}
        if actor_club_id is None or actor_club_id not in parties:
            raise PermissionError("Not a party to this deal")
    deal.fee_undisclosed = bool(fee_undisclosed)
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL",
        entity_id=deal.id,
        action="DEAL_FEE_VISIBILITY_UPDATED",
        actor_user_id=actor_user_id,
        payload={"fee_undisclosed": deal.fee_undisclosed},
        description="Transfer fee marked undisclosed" if deal.fee_undisclosed else "Transfer fee marked disclosed",
    )
    return deal


async def update_deal(
    db: AsyncSession,
    deal: Deal,
    *,
    actor_club_id: uuid.UUID,
    is_staff: bool = False,
    updates: dict,
    actor_user_id: uuid.UUID | None = None,
) -> Deal:
    """Update the sell-on percentage while the deal is still at AGREEMENT.

    The deal's type and loan terms are **not** editable here. They were agreed
    on the offer — negotiated through its counters, and for a loan approved
    against the club's spending threshold — and accepting it is what created
    this deal. Either club could previously change them alone, with no
    validation, which re-opened the original loan defect (the seller agrees to
    one deal and is then asked to run another) and let `loan_fee` drift from
    the `agreed_fee` and budget committed at acceptance. To change them, the
    clubs collapse the deal and re-approach.
    """
    if deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("Only IN_PROGRESS deals can be updated")
    _require_party(deal, actor_club_id, is_staff)

    locked = sorted(set(updates) & _TERMS_AGREED_ON_THE_OFFER)
    if locked:
        raise ValueError(
            f"{', '.join(locked)} {'was' if len(locked) == 1 else 'were'} agreed on the offer "
            "and cannot be changed on the deal — collapse it and re-approach to change them"
        )
    if deal.stage not in (DealStage.AGREEMENT, DealStage.PERSONAL_TERMS):
        raise ValueError("Deal terms can only be updated before PAPERWORK stage")
    if "sell_on_pct" in updates and deal.deal_type == DealType.LOAN:
        raise ValueError("A loan pays no sell-on — the player is not being sold")

    # TRA-81: capture a pre-edit baseline version the first time this deal's terms are touched.
    from app.deals.room_service import create_terms_version, list_terms_versions
    if not await list_terms_versions(db, deal.id):
        await create_terms_version(db, deal, changed_by_user_id=None)

    for k, v in updates.items():
        setattr(deal, k, v)
    await db.flush()

    await create_terms_version(db, deal, changed_by_user_id=actor_user_id)
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="DEAL_STRUCTURE_UPDATED",
        actor_user_id=actor_user_id,
        payload={k: str(v) for k, v in updates.items()},
        description="Deal structure updated — see version history for the full diff",
    )
    return deal


# ── TRA-57: deal clauses ──────────────────────────────────────────────────────


async def add_clause(
    db: AsyncSession,
    deal: Deal,
    *,
    actor_club_id: uuid.UUID,
    clause_type: ClauseType,
    trigger_description: str,
    amount: Decimal,
    cap: Decimal | None,
    actor_user_id: uuid.UUID | None = None,
) -> DealClause:
    """Refused: add-ons are agreed on the offer (`_STRUCTURE_AGREED_ON_THE_OFFER`).

    Kept as a function so the endpoint answers with the reason rather than a
    404. Tracking an agreed clause — triggered, paid — is `update_clause_status`.
    """
    if deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("Clauses can only be added to in-progress deals")
    _require_party(deal, actor_club_id)
    raise ValueError(_STRUCTURE_AGREED_ON_THE_OFFER)


_ALLOWED_CLAUSE_TRANSITIONS: dict[ClauseStatus, frozenset[ClauseStatus]] = {
    ClauseStatus.PENDING: frozenset({ClauseStatus.TRIGGERED, ClauseStatus.PAID}),
    ClauseStatus.TRIGGERED: frozenset({ClauseStatus.PAID}),
    ClauseStatus.PAID: frozenset(),
}


async def update_clause_status(
    db: AsyncSession,
    deal: Deal,
    clause_id: uuid.UUID,
    *,
    actor_club_id: uuid.UUID,
    is_staff: bool = False,
    new_status: ClauseStatus,
    actor_user_id: uuid.UUID | None = None,
) -> DealClause:
    _require_party(deal, actor_club_id, is_staff)
    if deal.status != DealStatus.COMPLETED:
        raise ValueError("Clause status can only be updated on completed deals")
    result = await db.execute(
        select(DealClause).where(DealClause.id == clause_id, DealClause.deal_id == deal.id)
    )
    clause = result.scalar_one_or_none()
    if clause is None:
        raise ValueError("Clause not found")
    if new_status not in _ALLOWED_CLAUSE_TRANSITIONS.get(clause.status, frozenset()):
        raise ValueError(f"Cannot move clause from {clause.status.value} to {new_status.value}")
    clause.status = new_status
    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="CLAUSE_STATUS_UPDATED",
        actor_user_id=actor_user_id,
        payload={"clause_type": clause.clause_type.value, "new_status": new_status.value},
        description=f"{clause.clause_type.value.title()} clause marked {new_status.value}",
    )
    return clause


# ── TRA-58: instalment schedule ───────────────────────────────────────────────


async def set_instalments(
    db: AsyncSession,
    deal: Deal,
    *,
    actor_club_id: uuid.UUID,
    items: list[dict],
    actor_user_id: uuid.UUID | None = None,
) -> list[DealInstalment]:
    """Refused: the payment schedule is agreed on the offer
    (`_STRUCTURE_AGREED_ON_THE_OFFER`). Recording a payment made is
    `mark_instalment_paid`."""
    if deal.status != DealStatus.IN_PROGRESS:
        raise ValueError("Instalments can only be set on in-progress deals")
    _require_party(deal, actor_club_id)
    raise ValueError(_STRUCTURE_AGREED_ON_THE_OFFER)


async def mark_instalment_paid(
    db: AsyncSession,
    deal: Deal,
    instalment_id: uuid.UUID,
    *,
    actor_club_id: uuid.UUID,
    is_staff: bool = False,
    actor_user_id: uuid.UUID | None = None,
) -> DealInstalment:
    """Mark one instalment as paid on a COMPLETED deal; moves inst.amount from
    buyer's transfer_committed → transfer_spent and credits the seller."""
    _require_party(deal, actor_club_id, is_staff)
    if deal.status != DealStatus.COMPLETED:
        raise ValueError("Instalments can only be marked paid on completed deals")
    result = await db.execute(
        select(DealInstalment).where(
            DealInstalment.id == instalment_id,
            DealInstalment.deal_id == deal.id,
        )
    )
    inst = result.scalar_one_or_none()
    if inst is None:
        raise ValueError("Instalment not found")
    await _lock(db, inst, "paid", "paid_at")
    if inst.paid:
        raise ValueError("Instalment already marked as paid")

    inst.paid = True
    inst.paid_at = datetime.now(timezone.utc)

    buyer_fin = await clubs_module.service.get_finance_for_update(db, deal.buyer_club_id)
    if buyer_fin:
        buyer_fin.transfer_committed = max(Decimal("0"), buyer_fin.transfer_committed - inst.amount)
        buyer_fin.transfer_spent += inst.amount

    # Item 7: seller is credited as each instalment actually lands, not the
    # full fee up front at deal completion.
    if deal.seller_club_id:
        seller_fin = await clubs_module.service.get_finance_for_update(db, deal.seller_club_id)
        if seller_fin:
            seller_fin.transfer_budget_total += inst.amount

    await db.flush()
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="INSTALMENT_PAID",
        actor_user_id=actor_user_id,
        payload={"amount": str(inst.amount), "due_date": inst.due_date.isoformat()},
        description=f"Instalment of {inst.amount:,.0f} marked paid",
    )
    return inst


async def deal_agent(db: AsyncSession, deal) -> dict | None:
    """The player's agent on this deal: the one invited to it, else the agent
    of his active mandate (exclusive first), as `maybe_invite_agent_for_deal`
    picks him."""
    from app.agents.models import AgentDealInvitation
    from app.auth.models import AgentProfile
    from app.mandates.models import Mandate, MandateStatus

    agent_id = (await db.execute(
        select(AgentDealInvitation.agent_id).where(AgentDealInvitation.deal_id == deal.id)
        .order_by(AgentDealInvitation.created_at.desc()).limit(1)
    )).scalar_one_or_none()
    if agent_id is None:
        agent_id = (await db.execute(
            select(Mandate.agent_id).where(Mandate.player_id == deal.player_id, Mandate.status == MandateStatus.ACTIVE)
            .order_by(Mandate.exclusive.desc(), Mandate.created_at.desc()).limit(1)
        )).scalar_one_or_none()
    if agent_id is None:
        return None
    row = (await db.execute(
        select(AgentProfile.id, AgentProfile.display_name, AgentProfile.agency_name).where(AgentProfile.id == agent_id)
    )).one_or_none()
    return {"id": row[0], "display_name": row[1], "agency_name": row[2]} if row else None
