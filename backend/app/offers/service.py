"""M4 — Offer negotiation service layer."""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import clubs as clubs_module
from app.audit import service as audit_service
from app.common.filters import apply_date_range
from app.common.schemas import WhoseMove
from app.deals.models import Deal, DealStage, DealStatus, DealType
from app.offers.models import Offer, OfferEvent, OfferEventType, OfferMessage, OfferStatus
from app.sales.models import BidderVisibility

_OFFER_EXPIRY_DAYS = 7
_TERMINAL = {OfferStatus.ACCEPTED, OfferStatus.REJECTED, OfferStatus.WITHDRAWN, OfferStatus.EXPIRED}


def _is_terminal(status: OfferStatus) -> bool:
    return status in _TERMINAL


def compute_offer_whose_move(offer: Offer, viewer_club_id: uuid.UUID | None) -> WhoseMove:
    """B1: mirrors offerWhoseMove() in frontend/src/lib/whoseMove.ts exactly."""
    if _is_terminal(offer.status):
        return WhoseMove.NEITHER
    return WhoseMove.THEIR if offer.last_actor_club_id == viewer_club_id else WhoseMove.YOUR


def _add_ons_total(add_ons: dict | None) -> Decimal:
    """Sum the numeric entries of a freeform add_ons dict.

    Item 3: add_ons has no fixed schema (clubs can put anything in it), so
    only values that actually look like a monetary amount count toward
    budget reservation — non-numeric entries (flags, notes) are ignored.
    """
    if not add_ons:
        return Decimal("0")
    total = Decimal("0")
    for value in add_ons.values():
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float, Decimal)):
            total += Decimal(str(value))
    return total


def _as_json(item) -> dict:
    """A structure entry as stored: plain JSON, whether it arrived as a
    request model or (from an approval replay) as a dict already."""
    if hasattr(item, "model_dump"):
        return item.model_dump(mode="json")
    return {k: (str(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v, date) else v)
            for k, v in dict(item).items()}


def _clauses_total(clauses: list | None) -> Decimal:
    """What every add-on would pay once — the most a club can be on the hook
    for under them, which is what is reserved and approved."""
    return sum((Decimal(str(_as_json(c)["amount"])) for c in clauses or []), Decimal("0"))


def validate_structure(
    *,
    deal_type: DealType,
    fee_amount: Decimal | None,
    instalments: list | None,
    clauses: list | None,
    sell_on_pct: Decimal | None,
) -> None:
    """The payment schedule, add-ons and sell-on an offer proposes.

    These were only ever set in the deal room after the seller had accepted —
    by either club alone — so a seller could accept £30m and then see it
    spread over four years. They belong to the offer, negotiated through its
    counters like every other term.
    """
    if deal_type == DealType.LOAN:
        if instalments or clauses or sell_on_pct is not None:
            raise ValueError(
                "A loan has no payment schedule, add-ons or sell-on — those belong to a transfer"
            )
        return
    if sell_on_pct is not None and not (Decimal("0") < sell_on_pct <= Decimal("1")):
        raise ValueError("Sell-on must be between 0 and 1 — it is a fraction, not a percentage")
    if instalments:
        rows = [_as_json(i) for i in instalments]
        total = sum((Decimal(str(r["amount"])) for r in rows), Decimal("0"))
        if fee_amount is None or total != fee_amount:
            raise ValueError(
                f"The payment schedule totals £{total:,.0f} — it must add up to the fee"
                + (f" (£{fee_amount:,.0f})" if fee_amount is not None else "")
            )
        today = datetime.now(timezone.utc).date()
        if any(date.fromisoformat(str(r["due_date"])) < today for r in rows):
            raise ValueError("A payment in the schedule is due in the past")
    for c in (_as_json(c) for c in clauses or []):
        if c.get("cap") is not None and Decimal(str(c["cap"])) < Decimal(str(c["amount"])):
            raise ValueError(f"An add-on's cap is below its amount: {c['trigger_description']}")


def _reservation(
    *,
    deal_type: DealType,
    fee_amount: Decimal | None,
    loan_fee: Decimal | None,
    add_ons: dict | None,
    wage_weekly: Decimal | None,
    wage_split_pct: Decimal | None,
    clauses: list | None = None,
) -> tuple[Decimal, Decimal]:
    """What a buying club must have free to hold this offer: (transfer, weekly wage).

    Two things this centralises that were previously wrong or absent:

    A loan's money is `loan_fee`, not `fee_amount` — the two are mutually
    exclusive and validation enforces that — so reserving against `fee_amount`
    would reserve nothing at all for a loan.

    **Wage has never been reserved by any offer path.** `reserve_budget` has
    accepted a `wage_weekly` argument with a real affordability check behind it
    (`clubs/service.py:414`) since it was written, and not one of the six budget
    calls in this module ever passed one — so a club could commit to wages it
    had no room for and only find out at completion, when `_complete_deal` adds
    the wage regardless. That is a permanent-transfer bug that loans merely
    surfaced; it is fixed here for every offer type.

    For a loan the buyer carries only their agreed share, so a loan with no fee
    still costs real budget. A null split means the loanee pays all of it.
    """
    if deal_type == DealType.LOAN:
        transfer = (loan_fee or Decimal("0")) + _add_ons_total(add_ons)
        share = wage_split_pct if wage_split_pct is not None else Decimal("1")
        wage = (wage_weekly or Decimal("0")) * share
    else:
        # Add-ons are contingent, but a club must be able to pay them if they
        # fall due, so they are held alongside the fee — as the free-form
        # add_ons always were.
        transfer = (fee_amount or Decimal("0")) + _add_ons_total(add_ons) + _clauses_total(clauses)
        wage = wage_weekly or Decimal("0")
    return transfer, wage.quantize(Decimal("0.01"))


def _offer_reservation(offer: Offer, **overrides) -> tuple[Decimal, Decimal]:
    """`_reservation` for an existing offer, with named fields overridden."""
    fields = {
        "deal_type": offer.deal_type,
        "fee_amount": offer.fee_amount,
        "loan_fee": offer.loan_fee,
        "add_ons": offer.add_ons,
        "wage_weekly": offer.wage_weekly,
        "wage_split_pct": offer.wage_split_pct,
        "clauses": offer.clauses,
    }
    fields.update({k: v for k, v in overrides.items() if v is not None})
    return _reservation(**fields)


def approval_amount(
    *,
    deal_type: DealType,
    fee_amount: Decimal | None,
    loan_fee: Decimal | None,
    option_to_buy: Decimal | None,
    obligation_to_buy: bool,
    clauses: list | None = None,
) -> Decimal | None:
    """The figure a spending-approval threshold (D7) is tested against.

    A permanent offer's is its transfer fee, as it always was. A loan carries no
    `fee_amount` — validation forbids one — so testing that field let every loan
    past the threshold, however much it committed the club to. A loan's
    commitment is its loan fee plus, when it carries an obligation to buy, the
    purchase price: an obligation is a sale agreed now and paid later. An option
    is not counted, because it is a right the club may never use.
    """
    if deal_type == DealType.LOAN:
        total = loan_fee or Decimal("0")
        if obligation_to_buy and option_to_buy is not None:
            total += option_to_buy
        return total
    # A permanent offer commits the fee and, if they fall due, its add-ons —
    # the same figure it reserves.
    if clauses:
        return (fee_amount or Decimal("0")) + _clauses_total(clauses)
    return fee_amount


_MAX_LOAN_MONTHS = 18


async def validate_offer_terms(
    db: AsyncSession,
    *,
    player_id: uuid.UUID,
    deal_type: DealType,
    fee_amount: Decimal | None,
    loan_start: date | None,
    loan_end: date | None,
    loan_fee: Decimal | None,
    wage_split_pct: Decimal | None,
    option_to_buy: Decimal | None,
    obligation_to_buy: bool,
    recall_allowed: bool,
    obligation_conditions: str | None = None,
) -> None:
    """Re-check the loan rules the request schema already checked.

    Deliberately duplicated rather than trusted from the schema layer: every
    other money guard in this module is enforced here too, and `create_offer`
    is callable from paths that never see an `OfferCreateRequest`.
    """
    if deal_type not in (DealType.PERMANENT, DealType.LOAN):
        raise ValueError(
            f"An offer may only be PERMANENT or LOAN, not {deal_type.value} — "
            "free transfers and pre-contracts are created by the signing paths, not offered"
        )

    if deal_type == DealType.PERMANENT:
        if any(v is not None for v in (loan_start, loan_end, loan_fee, wage_split_pct, option_to_buy)):
            raise ValueError("Loan terms are not valid on a permanent offer")
        if obligation_to_buy or recall_allowed or obligation_conditions:
            raise ValueError("Loan terms are not valid on a permanent offer")
        # A missing fee used to be offered as "No fee — a free transfer or a
        # swap". Neither holds: an out-of-contract player is signed through the
        # free-agent and pre-contract paths, not offered for, and a swap cannot
        # be recorded here at all. A contracted player's transfer always names
        # a fee — £0 is allowed, with a reason (see create_offer).
        if fee_amount is None:
            raise ValueError(
                "A permanent transfer needs a fee — enter £0 if his club is to release him for nothing"
            )
        return

    # ── LOAN ────────────────────────────────────────────────────────────────
    if fee_amount is not None:
        raise ValueError("A loan's money is its loan fee — leave the transfer fee empty")
    if loan_start is None or loan_end is None:
        raise ValueError("A loan needs both a start and an end date")
    if loan_end <= loan_start:
        raise ValueError("A loan must end after it starts")
    if loan_end > loan_start + timedelta(days=_MAX_LOAN_MONTHS * 31):
        raise ValueError(f"A loan may not run longer than {_MAX_LOAN_MONTHS} months")
    if wage_split_pct is not None and not (Decimal("0") <= wage_split_pct <= Decimal("1")):
        raise ValueError("Wage split must be between 0 and 1 — it is a fraction, not a percentage")
    if obligation_to_buy and option_to_buy is None:
        raise ValueError("An obligation to buy needs a price — set the option-to-buy amount")
    if obligation_conditions and not obligation_to_buy:
        raise ValueError("Conditions apply to an obligation to buy — make it an obligation, or remove them")

    # You cannot loan a player past the point you control him. Without this the
    # phase-3 return path would find an expired parent contract and correctly,
    # but very surprisingly, make him a free agent.
    parent = await _parent_contract(db, player_id)
    parent_end = parent.end_date if parent is not None else None
    if parent_end is not None and loan_end > parent_end:
        raise ValueError(
            f"The loan ends {loan_end}, after the player's contract expires "
            f"({parent_end}) — shorten the loan or extend the contract first"
        )


async def _parent_contract(db: AsyncSession, player_id: uuid.UUID):
    """The player's active contract — the parent club's, before any loan."""
    from app.players.models import Contract

    return (
        await db.execute(
            select(Contract).where(
                Contract.player_id == player_id,
                Contract.is_active == True,  # noqa: E712
            )
        )
    ).scalars().first()


async def loan_wage_basis(db: AsyncSession, player_id: uuid.UUID) -> Decimal:
    """The weekly wage a loan's split is a share of: the player's own contract.

    The buyer used to type this, and the loan was then built on whatever they
    typed — a blank meant the borrowing club paid £0, and a wrong figure became
    the wage on his loan contract. It is the parent's contract wage, so it is
    read from there. A contract with no wage on record refuses the loan rather
    than proceeding on £0: the finance of every later step depends on it.
    """
    parent = await _parent_contract(db, player_id)
    if parent is None or not parent.wage_weekly:
        raise ValueError(
            "His contract has no wage on record, so a loan's wage share cannot be worked out — "
            "his club needs to record it first"
        )
    return parent.wage_weekly


def reject_client_loan_wage(deal_type: DealType, wage_weekly: Decimal | None) -> None:
    """No offer names a wage. A loan's wage is his contract wage: clubs
    negotiate the share (`wage_split_pct`), not the salary. A permanent
    transfer's wage is agreed with the player in personal terms, after the
    clubs agree the fee (D2; product owner, 2026-12-22), and is reserved
    against the buyer's wage budget then (deals/service._apply_consented_terms)."""
    if deal_type == DealType.LOAN and wage_weekly is not None:
        raise ValueError(
            "A loan's wage is his current contract wage — propose the share you pay, not a figure"
        )
    if deal_type == DealType.PERMANENT and wage_weekly is not None:
        raise ValueError(
            "The wage is agreed with the player in personal terms, once the clubs agree a fee"
        )


def _load_options():
    return [
        selectinload(Offer.player),
        selectinload(Offer.from_club),
        selectinload(Offer.to_club),
        selectinload(Offer.messages).selectinload(OfferMessage.sender_club),
        selectinload(Offer.events),
    ]


async def get_offer_by_id(db: AsyncSession, offer_id: uuid.UUID) -> Offer | None:
    result = await db.execute(
        select(Offer).where(Offer.id == offer_id).options(*_load_options())
    )
    return result.scalar_one_or_none()


async def get_active_offer_for_buyer(
    db: AsyncSession,
    player_id: uuid.UUID,
    from_club_id: uuid.UUID,
) -> Offer | None:
    """Return an active (SENT or COUNTERED) offer this club already has for the player."""
    result = await db.execute(
        select(Offer)
        .where(
            Offer.player_id == player_id,
            Offer.from_club_id == from_club_id,
            Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED]),
        )
        .options(*_load_options())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_offers(
    db: AsyncSession,
    *,
    club_id: uuid.UUID,
    direction: str = "all",  # "sent" | "received" | "all"
    status: OfferStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 30,
) -> tuple[list[Offer], int]:
    from sqlalchemy import func, or_

    q = select(Offer).options(*_load_options())
    if direction == "sent":
        q = q.where(Offer.from_club_id == club_id)
    elif direction == "received":
        q = q.where(Offer.to_club_id == club_id)
    else:
        q = q.where(or_(Offer.from_club_id == club_id, Offer.to_club_id == club_id))
    if status:
        q = q.where(Offer.status == status)
    q = apply_date_range(q, Offer.last_action_at, date_from, date_to)

    total_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()
    rows = await db.execute(
        q.order_by(Offer.last_action_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars()), total


async def list_offers_for_sale(
    db: AsyncSession,
    sale_id: uuid.UUID,
) -> list[Offer]:
    """Return all offers tied to a specific sale, eager-loading from_club."""
    result = await db.execute(
        select(Offer)
        .where(Offer.sale_id == sale_id)
        .options(selectinload(Offer.from_club))
        .order_by(Offer.fee_amount.desc().nullsfirst(), Offer.created_at.asc())
    )
    return list(result.scalars())


async def check_new_offer(
    db: AsyncSession,
    *,
    player_id: uuid.UUID,
    deal_type: DealType,
    fee_amount: Decimal | None,
    wage_weekly: Decimal | None,
    loan_start: date | None,
    loan_end: date | None,
    loan_fee: Decimal | None,
    wage_split_pct: Decimal | None,
    option_to_buy: Decimal | None,
    obligation_to_buy: bool,
    recall_allowed: bool,
    no_fee_reason: str | None,
    obligation_conditions: str | None = None,
    sale_id: uuid.UUID | None = None,
    instalments: list | None = None,
    clauses: list | None = None,
    sell_on_pct: Decimal | None = None,
    from_club_id: uuid.UUID | None = None,
) -> None:
    """Every rule a new offer's terms must pass. Separate from `create_offer`
    so the router can run it before capturing a spending approval — otherwise
    an invalid offer is queued for an approver and only fails once approved."""
    # An offer needs a club on TransferEx to answer it. Most of the market plays
    # for clubs that are not on the platform, and an offer to one of them was
    # created with no receiving club — sent, reserved against the buyer's
    # budget, and impossible for anyone ever to accept.
    from app.players import service as players_service
    from app.players.models import PlayerStatus

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise ValueError("Player not found")
    if await players_service.get_owning_club_id(db, player) is None:
        if player.status == PlayerStatus.FREE_AGENT:
            raise ValueError("He is a free agent — sign him from his page rather than making an offer")
        raise ValueError(
            "He plays for a club that is not on TransferEx, so no one could answer an offer. "
            "Shortlist him to follow his form and contract."
        )

    # Either club may be out of the leagues TransferEx runs this season.
    from app.clubs import service as clubs_service

    await clubs_service.check_playable(db, await players_service.get_owning_club_id(db, player), theirs=True)
    await clubs_service.check_playable(db, from_club_id)

    # His listing may shut this club out (by name or league). It applies to
    # any offer while he's listed, not only one made against the listing.
    if from_club_id is not None:
        from app.sales import service as sales_service

        await sales_service.check_buyer_not_excluded(db, player_id, from_club_id)

    obligation_conditions = (obligation_conditions or "").strip() or None
    reject_client_loan_wage(deal_type, wage_weekly)
    if (
        deal_type == DealType.PERMANENT
        and fee_amount is not None
        and fee_amount == 0
        and not (no_fee_reason or "").strip()
    ):
        raise ValueError(
            "A £0 offer needs a reason the selling club can read — "
            "for example, releasing him to clear his wages"
        )
    await validate_offer_terms(
        db,
        player_id=player_id,
        deal_type=deal_type,
        fee_amount=fee_amount,
        loan_start=loan_start,
        loan_end=loan_end,
        loan_fee=loan_fee,
        wage_split_pct=wage_split_pct,
        option_to_buy=option_to_buy,
        obligation_to_buy=obligation_to_buy,
        recall_allowed=recall_allowed,
        obligation_conditions=obligation_conditions,
    )
    validate_structure(
        deal_type=deal_type,
        fee_amount=fee_amount,
        instalments=instalments,
        clauses=clauses,
        sell_on_pct=sell_on_pct,
    )
    if deal_type == DealType.LOAN:
        await loan_wage_basis(db, player_id)

    # Made against a listing: it must be that player's listing, and the kind
    # of deal the listing invites.
    if sale_id is not None:
        from app.sales import service as sales_service

        sale = await sales_service.get_sale_by_id(db, sale_id)
        if sale is None or sale.player_id != player_id:
            raise ValueError("That listing is not for this player")
        sales_service.check_offer_matches_listing(sale, is_loan=deal_type == DealType.LOAN)


async def create_offer(
    db: AsyncSession,
    *,
    player_id: uuid.UUID,
    from_club_id: uuid.UUID,
    to_club_id: uuid.UUID | None = None,
    sale_id: uuid.UUID | None = None,
    fee_amount: Decimal | None = None,
    wage_weekly: Decimal | None = None,
    contract_years: int | None = None,
    contract_end_date=None,
    add_ons: dict | None = None,
    expires_at: datetime | None = None,
    is_anonymous: bool = False,
    deal_type: DealType = DealType.PERMANENT,
    loan_start: date | None = None,
    loan_end: date | None = None,
    loan_fee: Decimal | None = None,
    wage_split_pct: Decimal | None = None,
    option_to_buy: Decimal | None = None,
    obligation_to_buy: bool = False,
    recall_allowed: bool = False,
    no_fee_reason: str | None = None,
    obligation_conditions: str | None = None,
    instalments: list | None = None,
    clauses: list | None = None,
    sell_on_pct: Decimal | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> Offer:
    """Create and immediately send an offer. Reserves budget from from_club,
    and closes the enquiry it follows.

    `no_fee_reason` is required when a permanent offer's fee is £0, and is
    posted as the offer's first message so the selling club reads why.
    """
    if to_club_id and to_club_id == from_club_id:
        raise ValueError("Cannot make an offer to your own club")

    from app.players import service as players_service

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise ValueError("Player not found")
    owning_club_id = await players_service.get_owning_club_id(db, player)
    if owning_club_id is not None:
        if to_club_id is not None and to_club_id != owning_club_id:
            raise ValueError("The offer must be addressed to the club that owns the player")
        to_club_id = owning_club_id
        if to_club_id == from_club_id:
            raise ValueError("Cannot make an offer to your own club")

    await check_new_offer(
        db,
        player_id=player_id,
        deal_type=deal_type,
        fee_amount=fee_amount,
        wage_weekly=wage_weekly,
        loan_start=loan_start,
        loan_end=loan_end,
        loan_fee=loan_fee,
        wage_split_pct=wage_split_pct,
        option_to_buy=option_to_buy,
        obligation_to_buy=obligation_to_buy,
        recall_allowed=recall_allowed,
        no_fee_reason=no_fee_reason,
        obligation_conditions=obligation_conditions,
        sale_id=sale_id,
        instalments=instalments,
        clauses=clauses,
        sell_on_pct=sell_on_pct,
        from_club_id=from_club_id,
    )
    reason = (no_fee_reason or "").strip()
    instalments = sorted((_as_json(i) for i in instalments or []), key=lambda r: r["due_date"])
    clauses = [_as_json(c) for c in clauses or []]
    obligation_conditions = (obligation_conditions or "").strip() or None

    if deal_type == DealType.LOAN:
        wage_weekly = await loan_wage_basis(db, player_id)

    now = datetime.now(timezone.utc)
    # By default an offer lasts until the buying club's window closes (product
    # ADR 0014); with no windows set up for it, a week.
    if expires_at is None:
        from app.transfer_window import service as window_service

        expires_at = await window_service.window_close_for(db, from_club_id, now)
    exp = expires_at or (now + timedelta(days=_OFFER_EXPIRY_DAYS))

    offer = Offer(
        player_id=player_id,
        sale_id=sale_id,
        from_club_id=from_club_id,
        to_club_id=to_club_id,
        fee_amount=fee_amount,
        wage_weekly=wage_weekly,
        contract_years=contract_years,
        contract_end_date=contract_end_date,
        add_ons=add_ons or {},
        status=OfferStatus.SENT,
        expires_at=exp,
        reserved_transfer_amount=Decimal("0"),
        reserved_wage_weekly=Decimal("0"),
        last_actor_club_id=from_club_id,  # buyer sent it → seller's turn
        is_anonymous=is_anonymous,
        deal_type=deal_type,
        loan_start=loan_start,
        loan_end=loan_end,
        loan_fee=loan_fee,
        wage_split_pct=wage_split_pct,
        option_to_buy=option_to_buy,
        obligation_to_buy=obligation_to_buy,
        recall_allowed=recall_allowed,
        obligation_conditions=obligation_conditions,
        instalments=instalments,
        clauses=clauses,
        sell_on_pct=sell_on_pct,
    )

    # Reserve budget immediately on send — transfer and wage both, see _reservation.
    reserve, wage_reserve = _reservation(
        deal_type=deal_type,
        fee_amount=fee_amount,
        loan_fee=loan_fee,
        add_ons=add_ons,
        wage_weekly=wage_weekly,
        wage_split_pct=wage_split_pct,
        clauses=clauses,
    )
    if reserve > 0 or wage_reserve > 0:
        await clubs_module.service.reserve_budget(
            db, club_id=from_club_id, transfer_amount=reserve, wage_weekly=wage_reserve
        )
        offer.reserved_transfer_amount = reserve
        offer.reserved_wage_weekly = wage_reserve

    db.add(offer)
    await db.flush()

    await audit_service.emit(
        db,
        entity_type="OFFER", entity_id=offer.id,
        action="OFFER_CREATED",
        payload={"fee_amount": str(fee_amount) if fee_amount else None, "player_id": str(player_id)},
        description=f"Offer created by club {from_club_id}",
    )

    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.CREATED,
        actor_club_id=from_club_id,
        payload={},
    ))
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.SENT,
        actor_club_id=from_club_id,
        payload={"fee_amount": str(fee_amount) if fee_amount else None},
    ))
    await db.flush()

    # Why a £0 offer names no fee, where the selling club reads everything
    # else about the negotiation — and on the record.
    if deal_type == DealType.PERMANENT and fee_amount == 0:
        await add_message(db, offer, sender_club_id=from_club_id, sender_user_id=actor_user_id, body=f"Why £0: {reason}")

    from app.enquiries.service import close_for_offer

    await close_for_offer(db, offer, actor_user_id=actor_user_id)
    return offer


async def _lock_offer(db: AsyncSession, offer: Offer) -> None:
    """Re-read the offer's row with SELECT … FOR UPDATE and hold the lock to
    commit (audit H3). Accept, counter, improve, reject and withdraw each check
    the offer's status and turn before acting; without the lock two of them
    can both pass the check — two accepts creating two deals, or an accept
    racing a withdrawal over the same reservation. Every column is re-read
    (not the relationships, which stay as loaded)."""
    from sqlalchemy import inspect as sa_inspect

    columns = [attr.key for attr in sa_inspect(Offer).column_attrs]
    await db.refresh(offer, attribute_names=columns, with_for_update=True)


# The terms a counter or a raised offer replaces, kept on its event so both
# clubs can see what changed (the offer row only ever holds the latest terms).
SNAPSHOT_TERMS = (
    "fee_amount", "wage_weekly", "contract_years", "contract_end_date", "loan_fee", "wage_split_pct",
    "loan_start", "loan_end", "option_to_buy", "obligation_to_buy", "recall_allowed", "sell_on_pct",
    "instalments", "clauses", "add_ons", "obligation_conditions",
)

_SNAPSHOT_DECIMALS = {"fee_amount", "wage_weekly", "loan_fee", "wage_split_pct", "option_to_buy", "sell_on_pct"}
_SNAPSHOT_DATES = {"contract_end_date", "loan_start", "loan_end"}


def terms_snapshot(offer: Offer) -> dict:
    """The offer's terms as JSON: money as strings, dates as ISO, lists and dicts as stored."""
    out = {}
    for field in SNAPSHOT_TERMS:
        v = getattr(offer, field)
        out[field] = v if v is None or isinstance(v, (bool, int, list, dict)) else str(v)
    return out


def _restore_terms(offer: Offer, snapshot: dict) -> None:
    """Put back terms from `terms_snapshot`. Only the fields it holds."""
    from datetime import date as _date

    for field, v in snapshot.items():
        if field not in SNAPSHOT_TERMS:
            continue
        if v is not None and field in _SNAPSHOT_DECIMALS:
            v = Decimal(str(v))
        elif v is not None and field in _SNAPSHOT_DATES:
            v = _date.fromisoformat(str(v)[:10])
        setattr(offer, field, v)


def standing_moves(events) -> list:
    """The moves that still stand, oldest first: the offer, each counter and
    each raise, less any counter the selling club took back (TX-08)."""
    out: list = []
    for e in events:
        if e.event_type in (OfferEventType.SENT, OfferEventType.COUNTERED, OfferEventType.IMPROVED):
            out.append(e)
        elif e.event_type == OfferEventType.COUNTER_RETRACTED:
            for i in range(len(out) - 1, -1, -1):
                if out[i].event_type == OfferEventType.COUNTERED and out[i].actor_club_id == e.actor_club_id:
                    del out[i]
                    break
    return out


def last_change(offer: Offer) -> dict | None:
    """The latest counter or raise: who made it and the terms it replaced.

    Events written before the snapshot was kept carry only the new fee, so
    for those the previous fee is rebuilt from the events before it."""
    events = standing_moves(offer.events)
    changes = [e for e in events if e.event_type != OfferEventType.SENT]
    if not changes:
        return None
    last = changes[-1]
    previous = (last.payload or {}).get("previous")
    if previous is None:
        fee = None
        for e in events:
            if e is last:
                break
            if (e.payload or {}).get("fee_amount") is not None:
                fee = e.payload["fee_amount"]
        previous = {"fee_amount": fee} if fee is not None else {}
    return {"kind": last.event_type.value, "actor_club_id": last.actor_club_id, "previous": previous}


async def counter_offer(
    db: AsyncSession,
    offer: Offer,
    *,
    actor_club_id: uuid.UUID,
    fee_amount: Decimal | None,
    wage_weekly: Decimal | None = None,
    contract_years: int | None = None,
    contract_end_date=None,
    add_ons: dict | None = None,
    expires_at: datetime | None = None,
    loan_start: date | None = None,
    loan_end: date | None = None,
    loan_fee: Decimal | None = None,
    wage_split_pct: Decimal | None = None,
    option_to_buy: Decimal | None = None,
    obligation_to_buy: bool | None = None,
    recall_allowed: bool | None = None,
    obligation_conditions: str | None = None,
    remove_option_to_buy: bool = False,
    instalments: list | None = None,
    clauses: list | None = None,
    sell_on_pct: Decimal | None = None,
    remove_sell_on: bool = False,
) -> Offer:
    """Counter an offer with new terms. Either party can counter.

    A term left as None is unchanged. The merged terms are validated exactly as
    a new offer's are: before this, a counter was never validated at all, so it
    could give a loan a transfer fee, a 500% wage split, or an end date past
    the player's contract — none of which `create_offer` would have allowed.
    """
    await _lock_offer(db, offer)
    _check_not_expired(offer)
    if _is_terminal(offer.status):
        raise ValueError(f"This offer has already been {offer.status.value.lower()} — it can no longer be countered")
    if offer.status not in (OfferStatus.SENT, OfferStatus.COUNTERED):
        raise ValueError("Only SENT or COUNTERED offers can be countered")

    # Validate actor is a party to the offer
    _require_party(offer, actor_club_id)
    _require_turn(offer, actor_club_id)
    reject_client_loan_wage(offer.deal_type, wage_weekly)

    changes = {
        "fee_amount": fee_amount,
        "wage_weekly": wage_weekly,
        "loan_start": loan_start,
        "loan_end": loan_end,
        "loan_fee": loan_fee,
        "wage_split_pct": wage_split_pct,
        "option_to_buy": option_to_buy,
        "obligation_to_buy": obligation_to_buy,
        "recall_allowed": recall_allowed,
        # "" clears the conditions; None leaves them as they are.
        "obligation_conditions": (
            (obligation_conditions.strip() or "") if obligation_conditions is not None else None
        ),
    }
    changes = {k: v for k, v in changes.items() if v is not None}
    # Removing the option removes the obligation it priced: an obligation
    # needs a price, and one with none is not a term either club can hold.
    if remove_option_to_buy:
        changes.pop("option_to_buy", None)
        changes["obligation_to_buy"] = False
    # Dropping the obligation drops what it was conditional on.
    if changes.get("obligation_to_buy") is False and offer.obligation_conditions:
        changes["obligation_conditions"] = ""
    # Structure: a list (empty included) replaces what was there.
    if instalments is not None:
        changes["instalments"] = sorted((_as_json(i) for i in instalments), key=lambda r: r["due_date"])
    if clauses is not None:
        changes["clauses"] = [_as_json(c) for c in clauses]
    if sell_on_pct is not None:
        changes["sell_on_pct"] = sell_on_pct

    def _merged(field: str):
        return changes.get(field, getattr(offer, field))

    # A new fee against an unchanged schedule would leave the schedule adding
    # up to the old fee — refused by the check below, with a message saying so.
    validate_structure(
        deal_type=offer.deal_type,
        fee_amount=_merged("fee_amount"),
        instalments=_merged("instalments"),
        clauses=_merged("clauses"),
        sell_on_pct=None if remove_sell_on else _merged("sell_on_pct"),
    )

    await validate_offer_terms(
        db,
        player_id=offer.player_id,
        deal_type=offer.deal_type,
        fee_amount=_merged("fee_amount"),
        loan_start=_merged("loan_start"),
        loan_end=_merged("loan_end"),
        loan_fee=_merged("loan_fee"),
        wage_split_pct=_merged("wage_split_pct"),
        option_to_buy=None if remove_option_to_buy else _merged("option_to_buy"),
        obligation_to_buy=bool(_merged("obligation_to_buy")),
        recall_allowed=bool(_merged("recall_allowed")),
        obligation_conditions=_merged("obligation_conditions") or None,
    )

    # D2: Selling clubs negotiate transfer terms, not the player's new contract.
    if (
        actor_club_id != offer.from_club_id
        and offer.deal_type == DealType.PERMANENT
        and any(v is not None for v in (wage_weekly, contract_years, contract_end_date))
    ):
        raise ValueError("Personal terms (wage and contract length) are agreed with the player in the deal room, not between clubs")

    # If from_club counters (buyer raises their offer), adjust reservation.
    # Item 3: add_ons now counts toward the reservation too, so recompute
    # whenever either the fee or the add_ons change, not just the fee.
    # A wage or loan-fee change moves the reservation as well, so those count too.
    if actor_club_id == offer.from_club_id and any(
        v is not None for v in (fee_amount, add_ons, wage_weekly, loan_fee, wage_split_pct, clauses)
    ):
        old_reserve = offer.reserved_transfer_amount
        old_wage_reserve = offer.reserved_wage_weekly
        new_reserve, new_wage_reserve = _offer_reservation(
            offer,
            fee_amount=fee_amount,
            add_ons=add_ons,
            clauses=changes.get("clauses"),
            wage_weekly=wage_weekly,
            loan_fee=loan_fee,
            wage_split_pct=wage_split_pct,
        )
        delta = new_reserve - old_reserve
        wage_delta = new_wage_reserve - old_wage_reserve
        # Take the increases first so an insufficient-budget failure aborts
        # before anything has been given back.
        if delta > 0 or wage_delta > 0:
            await clubs_module.service.reserve_budget(
                db,
                club_id=actor_club_id,
                transfer_amount=max(Decimal("0"), delta),
                wage_weekly=max(Decimal("0"), wage_delta),
            )
        if delta < 0 or wage_delta < 0:
            await clubs_module.service.release_budget(
                db,
                club_id=actor_club_id,
                transfer_amount=max(Decimal("0"), -delta),
                wage_weekly=max(Decimal("0"), -wage_delta),
            )
        offer.reserved_transfer_amount = new_reserve
        offer.reserved_wage_weekly = new_wage_reserve

    # Update terms. `deal_type` is deliberately absent: countering a loan with
    # a permanent offer is a different proposal, not a counter.
    previous = terms_snapshot(offer)
    previous_status = offer.status.value
    if fee_amount is not None:
        offer.fee_amount = fee_amount
    if wage_weekly is not None:
        offer.wage_weekly = wage_weekly
    if loan_fee is not None:
        offer.loan_fee = loan_fee
    if wage_split_pct is not None:
        offer.wage_split_pct = wage_split_pct
    if loan_start is not None:
        offer.loan_start = loan_start
    if loan_end is not None:
        offer.loan_end = loan_end
    if option_to_buy is not None:
        offer.option_to_buy = option_to_buy
    if remove_option_to_buy:
        offer.option_to_buy = None
    if "obligation_to_buy" in changes:
        offer.obligation_to_buy = changes["obligation_to_buy"]
    if recall_allowed is not None:
        offer.recall_allowed = recall_allowed
    if "obligation_conditions" in changes:
        offer.obligation_conditions = changes["obligation_conditions"] or None
    if "instalments" in changes:
        offer.instalments = changes["instalments"]
    if "clauses" in changes:
        offer.clauses = changes["clauses"]
    if "sell_on_pct" in changes:
        offer.sell_on_pct = changes["sell_on_pct"]
    if remove_sell_on:
        offer.sell_on_pct = None
    if contract_years is not None:
        offer.contract_years = contract_years
    if contract_end_date is not None:
        offer.contract_end_date = contract_end_date
    if add_ons is not None:
        offer.add_ons = add_ons
    if expires_at is not None:
        offer.expires_at = expires_at

    offer.status = OfferStatus.COUNTERED
    offer.last_actor_club_id = actor_club_id  # ball is now with the other party
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.COUNTERED,
        actor_club_id=actor_club_id,
        # Every term the counter changed, not just the fee — a loan counter
        # changes no fee at all, and its audit entry used to record nothing.
        payload={
            "previous": previous,
            "previous_status": previous_status,  # what a retracted counter returns to (TX-08)
            "fee_amount": str(fee_amount) if fee_amount else None,
            "changes": {
                **{
                    k: v if isinstance(v, (bool, list)) else str(v)
                    for k, v in changes.items()
                },
                **({"option_to_buy": None} if remove_option_to_buy else {}),
                **({"sell_on_pct": None} if remove_sell_on else {}),
            },
        },
    ))
    await db.flush()
    return offer


async def improve_own_offer(
    db: AsyncSession,
    offer: Offer,
    *,
    actor_club_id: uuid.UUID,
    fee_amount: Decimal | None = None,
    wage_weekly: Decimal | None = None,
    add_ons: dict | None = None,
    loan_fee: Decimal | None = None,
) -> Offer:
    """Let the buyer sweeten their own pending offer while waiting for a reply.

    Item 2: turn-taking blocked a buyer from raising their own offer while it
    was out for the seller's consideration (e.g. a deadline-day bump). This is
    a narrow, one-directional exception: only the buyer, only upward, and it
    does NOT hand the turn back — the seller still holds the decision either
    way, so last_actor_club_id is left untouched.
    """
    await _lock_offer(db, offer)
    _check_not_expired(offer)
    if offer.status not in (OfferStatus.SENT, OfferStatus.COUNTERED):
        raise ValueError(f"This offer has already been {offer.status.value.lower()} — it can no longer be improved")
    if actor_club_id != offer.from_club_id:
        raise ValueError("Only the buyer can improve their own offer")
    reject_client_loan_wage(offer.deal_type, wage_weekly)

    if offer.deal_type == DealType.LOAN:
        # A loan never carries a transfer fee. Falling back to `fee_amount or 0`
        # here used to give every improved loan a £0 transfer fee.
        if fee_amount is not None:
            raise ValueError("A loan's money is its loan fee — raise the loan fee instead")
        new_fee = None
    else:
        new_fee = fee_amount if fee_amount is not None else (offer.fee_amount or Decimal("0"))
        if offer.instalments and new_fee != (offer.fee_amount or Decimal("0")):
            raise ValueError(
                "This offer has an instalment schedule — counter with updated instalments to change the fee"
            )
    # A raise that leaves the wage alone keeps it as it was: falling back to 0
    # turned an offer with no wage into one proposing £0 a week.
    new_wage = wage_weekly if wage_weekly is not None else offer.wage_weekly
    new_loan_fee = loan_fee if loan_fee is not None else offer.loan_fee
    new_add_ons = dict(offer.add_ons or {})
    if add_ons:
        new_add_ons.update(add_ons)

    old_reserve = offer.reserved_transfer_amount
    old_wage_reserve = offer.reserved_wage_weekly
    new_reserve, new_wage_reserve = _offer_reservation(
        offer,
        fee_amount=new_fee,
        loan_fee=new_loan_fee,
        add_ons=new_add_ons,
        wage_weekly=new_wage,
    )
    # Compare what the seller actually receives, not the raw wage: on a loan the
    # buyer's cost is their agreed share, so the share is what may only go up.
    if new_reserve < old_reserve or new_wage_reserve < old_wage_reserve:
        raise ValueError("Improving an offer can only raise its value, not lower it")

    delta = new_reserve - old_reserve
    wage_delta = new_wage_reserve - old_wage_reserve
    if delta > 0 or wage_delta > 0:
        await clubs_module.service.reserve_budget(
            db, club_id=actor_club_id, transfer_amount=delta, wage_weekly=wage_delta
        )
    offer.reserved_transfer_amount = new_reserve
    offer.reserved_wage_weekly = new_wage_reserve

    previous = terms_snapshot(offer)
    offer.fee_amount = new_fee
    offer.wage_weekly = new_wage
    offer.loan_fee = new_loan_fee
    offer.add_ons = new_add_ons
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.IMPROVED,
        actor_club_id=actor_club_id,
        payload={
            "previous": previous,
            "fee_amount": str(new_fee) if new_fee is not None else None,
            "loan_fee": str(new_loan_fee) if new_loan_fee is not None else None,
        },
    ))
    await db.flush()
    return offer


async def accept_offer(
    db: AsyncSession,
    offer: Offer,
    *,
    actor_club_id: uuid.UUID,
) -> Deal:
    """Accept an offer. Creates a Deal and commits the buyer's reserved budget."""
    await _lock_offer(db, offer)
    _check_not_expired(offer)
    if offer.status not in (OfferStatus.SENT, OfferStatus.COUNTERED):
        raise ValueError(f"This offer has already been {offer.status.value.lower()} — it can no longer be accepted")
    _require_party(offer, actor_club_id)
    _require_turn(offer, actor_club_id)

    # TRA-138: the club this offer names as seller must actually own the player
    if offer.to_club_id is not None:
        from app.players import service as players_service
        from app.players.models import Player

        player_result = await db.execute(select(Player).where(Player.id == offer.player_id))
        player = player_result.scalar_one_or_none()
        owning_club_id = await players_service.get_owning_club_id(db, player) if player else None
        if player is None or owning_club_id != offer.to_club_id:
            raise ValueError("Receiving club does not currently own this player")

    # TX-13: not while he has agreed terms in another transfer.
    from app.deals.service import require_no_committed_deal

    await require_no_committed_deal(db, offer.player_id)

    # True the buyer's reservation up to the terms actually being accepted.
    # A buyer's own counter already re-reserves, but a *seller's* counter does
    # not — deliberately, since refusing a seller's counter because the buyer
    # is short would tell the seller about the buyer's budget, and the buyer
    # has not agreed to anything yet. So this is where it is squared: after a
    # seller's counter the buyer is the one accepting, a shortfall is refused
    # here and reported to them alone, and a lower counter gives back the
    # difference. Before this, accepting a raised counter committed the old,
    # lower figure while the deal recorded the higher agreed fee.
    reserved = offer.reserved_transfer_amount or Decimal("0")
    wage_reserved = offer.reserved_wage_weekly or Decimal("0")
    target, wage_target = _offer_reservation(offer)
    up, wage_up = max(Decimal("0"), target - reserved), max(Decimal("0"), wage_target - wage_reserved)
    down, wage_down = max(Decimal("0"), reserved - target), max(Decimal("0"), wage_reserved - wage_target)
    if up > 0 or wage_up > 0:
        await clubs_module.service.reserve_budget(
            db, club_id=offer.from_club_id, transfer_amount=up, wage_weekly=wage_up
        )
    if down > 0 or wage_down > 0:
        await clubs_module.service.release_budget(
            db, club_id=offer.from_club_id, transfer_amount=down, wage_weekly=wage_down
        )
    reserved, wage_reserved = target, wage_target

    # Commit the reserved budget from buyer — transfer and wage together, or
    # the wage would stay stuck in `reserved` with nothing left to release it.
    if reserved > 0 or wage_reserved > 0:
        await clubs_module.service.commit_budget(
            db,
            club_id=offer.from_club_id,
            transfer_amount=reserved,
            wage_weekly=wage_reserved,
        )
        offer.reserved_transfer_amount = Decimal("0")
        offer.reserved_wage_weekly = Decimal("0")

    offer.status = OfferStatus.ACCEPTED
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.ACCEPTED,
        actor_club_id=actor_club_id,
        payload={},
    ))

    deal = Deal(
        # Carry the originating listing onto the deal: _reopen_sale_after_collapse
        # keys off deal.sale_id, so without this an offer-originated deal could
        # never re-list its sale if it collapsed.
        sale_id=offer.sale_id,
        offer_id=offer.id,
        buyer_club_id=offer.from_club_id,
        seller_club_id=offer.to_club_id,
        player_id=offer.player_id,
        # `agreed_fee` is "the transfer money for this deal, whatever its type",
        # so a loan's fee goes here as well as into `loan_fee`. The duplication
        # is deliberate: collapse_deal releases against agreed_fee, approvals
        # threshold against it, and commission is a share of it — all of which
        # would silently read zero for a loan otherwise. `_complete_deal`
        # already prefers loan_fee when set, and now resolves to the same number.
        agreed_fee=(
            offer.loan_fee if offer.deal_type == DealType.LOAN else offer.fee_amount
        ) or Decimal("0"),
        agreed_wage_weekly=offer.wage_weekly,
        status=DealStatus.IN_PROGRESS,
        # D4: skip vestigial AGREEMENT stage; mandated deals move to
        # AGENT_NEGOTIATION in maybe_invite_agent_for_deal below.
        stage=DealStage.PERSONAL_TERMS,
        deal_type=offer.deal_type,
        loan_start=offer.loan_start,
        loan_end=offer.loan_end,
        loan_fee=offer.loan_fee,
        wage_split_pct=offer.wage_split_pct,
        option_to_buy=offer.option_to_buy,
        obligation_to_buy=offer.obligation_to_buy,
        obligation_conditions=offer.obligation_conditions,
        recall_allowed=offer.recall_allowed,
        sell_on_pct=offer.sell_on_pct,
    )
    db.add(deal)
    # The clubs know each other now, so an enquiry kept open because it was
    # anonymous and the offer wasn't (or the reverse) can close too.
    from app.enquiries.service import close_for_offer

    await close_for_offer(db, offer, accepted=True)
    from app.deals.service import set_window_expiry
    await set_window_expiry(db, deal)  # collapses at the window's close (ADR 0014)
    await db.flush()

    # The structure the clubs agreed becomes the deal's. The deal room only
    # displays and tracks it from here (marking payments made, add-ons met).
    from app.deals.models import ClauseStatus, ClauseType, DealClause, DealInstalment

    for row in offer.instalments or []:
        db.add(DealInstalment(
            deal_id=deal.id,
            due_date=date.fromisoformat(str(row["due_date"])),
            amount=Decimal(str(row["amount"])),
        ))
    for row in offer.clauses or []:
        db.add(DealClause(
            deal_id=deal.id,
            clause_type=ClauseType(row["clause_type"]),
            trigger_description=row["trigger_description"],
            amount=Decimal(str(row["amount"])),
            cap=Decimal(str(row["cap"])) if row.get("cap") is not None else None,
            status=ClauseStatus.PENDING,
        ))
    # The older free-form add_ons: every numeric entry was reserved (and is now
    # committed), so each becomes a clause too — otherwise that money stays
    # committed with nothing on the deal to account for it or release it.
    for key, value in (offer.add_ons or {}).items():
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)) or value <= 0:
            continue
        db.add(DealClause(
            deal_id=deal.id,
            clause_type=ClauseType.OTHER,
            trigger_description=str(key).replace("_", " "),
            amount=Decimal(str(value)),
            status=ClauseStatus.PENDING,
        ))
    await db.flush()

    await audit_service.emit(
        db,
        entity_type="OFFER", entity_id=offer.id,
        action="OFFER_ACCEPTED",
        description=f"Offer accepted — deal {deal.id} created",
    )
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="DEAL_CREATED",
        payload={"agreed_fee": str(deal.agreed_fee), "stage": deal.stage.value},
        description="Deal created from accepted offer",
    )

    # Item 1: the player now has an active deal in progress — every other
    # pending offer for them is moot. Reject those, release their reservations,
    # and tell the rival buyers, instead of leaving them locked up for days.
    await reject_offers_for_player(db, offer.player_id, exclude_offer_id=offer.id)

    # ...and so is the listing the offer was made against, for the same reason.
    if offer.sale_id is not None:
        from app.sales import service as sales_service

        await sales_service.close_sale_after_offer_accepted(
            db, offer.sale_id, actor_club_id=actor_club_id
        )

    # TRA-125: if the player has an active mandate, pull the agent in immediately.
    await maybe_invite_agent_for_deal(db, deal)

    return deal


async def reject_offers_for_player(
    db: AsyncSession, player_id: uuid.UUID, *, exclude_offer_id: uuid.UUID | None = None
) -> None:
    """Reject every open offer for this player (except one, if given), release
    the rival buyers' reservations, and notify them.

    Item 1: used whenever the player ends up with a deal via any pathway —
    an accepted offer excludes itself; other deal-creation paths (e.g. item
    14's release-clause trigger) pass no exclusion at all.
    """
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    query = select(Offer).where(
        Offer.player_id == player_id,
        Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED]),
    )
    if exclude_offer_id is not None:
        query = query.where(Offer.id != exclude_offer_id)
    result = await db.execute(query)
    siblings = list(result.scalars())

    for sibling in siblings:
        await _release_offer_budget(db, sibling)
        sibling.status = OfferStatus.REJECTED
        db.add(OfferEvent(
            offer_id=sibling.id,
            event_type=OfferEventType.REJECTED,
            payload={"reason": "player_signed_elsewhere"},
        ))
        await notif_service.notify_club(
            db,
            sibling.from_club_id,
            type=NotificationType.OFFER_REJECTED,
            message="This player has signed elsewhere — your offer has been withdrawn",
            link=f"/offers/{sibling.id}",
            related_player_id=sibling.player_id,
        )

    if siblings:
        await db.flush()


async def maybe_invite_agent_for_deal(db: AsyncSession, deal: Deal) -> None:
    """Check for an active mandate and, if found, transition deal to AGENT_NEGOTIATION.

    Public (not offer-specific) so any deal-creation pathway — accepted offer,
    item 14's release-clause trigger, item 13's free-agent signing — can invite
    the player's agent the same way.
    """
    from app.agents.models import AgentDealInvitation
    from app.auth.models import AgentProfile
    from app.mandates.models import Mandate, MandateStatus
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.players.models import Player

    mandate_result = await db.execute(
        select(Mandate)
        .where(
            Mandate.player_id == deal.player_id,
            Mandate.status == MandateStatus.ACTIVE,
        )
        .order_by(Mandate.exclusive.desc(), Mandate.created_at.desc())
        .limit(1)
    )
    mandate = mandate_result.scalar_one_or_none()
    if mandate is None:
        return

    deal.stage = DealStage.AGENT_NEGOTIATION

    invitation = AgentDealInvitation(deal_id=deal.id, agent_id=mandate.agent_id)
    db.add(invitation)
    await db.flush()

    agent_result = await db.execute(
        select(AgentProfile).where(AgentProfile.id == mandate.agent_id)
    )
    agent = agent_result.scalar_one_or_none()
    if agent is None:
        return

    player_result = await db.execute(
        select(Player).where(Player.id == deal.player_id)
    )
    player = player_result.scalar_one_or_none()
    player_name = player.name if player else "a player"
    fee = deal.agreed_fee or Decimal("0")

    await notif_service.create_notification(
        db,
        recipient_user_id=agent.user_id,
        type=NotificationType.DEAL_AGENT_INVITED,
        message=(
            f"You have been invited to negotiate the transfer of {player_name}. "
            f"Agreed fee: £{fee:,.0f}"
        ),
        link=f"/deals/{deal.id}",
        related_player_id=deal.player_id,
    )


async def reject_offer(
    db: AsyncSession,
    offer: Offer,
    *,
    actor_club_id: uuid.UUID,
) -> Offer:
    """Reject an offer. Releases the buyer's budget reservation."""
    await _lock_offer(db, offer)
    _check_not_expired(offer)
    if offer.status not in (OfferStatus.SENT, OfferStatus.COUNTERED):
        raise ValueError(f"This offer has already been {offer.status.value.lower()} — it can no longer be rejected")
    _require_party(offer, actor_club_id)
    _require_turn(offer, actor_club_id)

    await _release_offer_budget(db, offer)
    offer.status = OfferStatus.REJECTED
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.REJECTED,
        actor_club_id=actor_club_id,
        payload={},
    ))
    await db.flush()
    return offer


async def retract_counter(db: AsyncSession, offer: Offer, *, actor_club_id: uuid.UUID) -> Offer:
    """The selling club takes back its counter (TX-08): the buyer's previous
    terms stand again and the decision is the seller's once more, as if the
    counter hadn't been made. The buyer's offer isn't ended, and nothing moves
    in either budget: a seller's counter never changed the buyer's reservation.

    Only the latest move, only a counter, only while nothing has happened
    since. A counter recorded before its previous terms were kept in full
    can't be taken back: decline the offer or counter again instead."""
    await _lock_offer(db, offer)
    _require_party(offer, actor_club_id)
    if actor_club_id != offer.to_club_id:
        raise ValueError("Only the selling club can retract its counter")
    if offer.status != OfferStatus.COUNTERED or offer.last_actor_club_id != actor_club_id:
        raise ValueError("There's no counter of yours to retract")
    moves = list((await db.execute(
        select(OfferEvent).where(OfferEvent.offer_id == offer.id, OfferEvent.event_type.in_((
            OfferEventType.SENT, OfferEventType.COUNTERED, OfferEventType.IMPROVED, OfferEventType.COUNTER_RETRACTED)))
        .order_by(OfferEvent.created_at, OfferEvent.id)
    )).scalars())
    # Turn-taking already makes the seller's latest counter the last move:
    # any reply from the buyer would have handed the turn back. Only a raise
    # (IMPROVED) can come in without doing that. Event times are coarse (one
    # per transaction), so a raise at or after the counter's time blocks it.
    mine = [e for e in moves if e.event_type == OfferEventType.COUNTERED and e.actor_club_id == actor_club_id]
    if not mine:
        raise ValueError("There's no counter of yours to retract")
    last = mine[-1]
    if any(e.event_type == OfferEventType.IMPROVED and e.created_at >= last.created_at for e in moves):
        raise ValueError("The buyer has raised their offer since your counter, so it can't be taken back. "
                         "Answer their offer instead.")
    payload = last.payload or {}
    previous = payload.get("previous")
    changed = set((payload.get("changes") or {}).keys())
    if not previous or not changed <= set(previous):
        raise ValueError(
            "This counter was made before its previous terms were kept in full, so it can't be "
            "taken back. Counter again, or decline the offer."
        )
    _check_not_expired(offer)

    countered = terms_snapshot(offer)
    _restore_terms(offer, previous)
    # Back to how it stood: SENT, unless the buyer's terms were themselves a counter.
    before = payload.get("previous_status")
    if before is None:  # counters recorded before the status was kept
        earlier = [e for e in standing_moves(moves) if e is not last]
        before = (OfferStatus.COUNTERED.value if any(e.event_type == OfferEventType.COUNTERED for e in earlier)
                  else OfferStatus.SENT.value)
    offer.status = OfferStatus(before)
    offer.last_actor_club_id = offer.from_club_id  # the buyer's terms, the seller's decision
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.COUNTER_RETRACTED,
        actor_club_id=actor_club_id,
        payload={"retracted": countered, "restored": previous},
    ))
    await db.flush()
    await db.refresh(offer, ["events"])  # the loaded history, with the retraction in it
    return offer


async def withdraw_offer(
    db: AsyncSession,
    offer: Offer,
    *,
    actor_club_id: uuid.UUID,
) -> Offer:
    """Withdraw an offer.

    The original sender (from_club) can always withdraw. Item 2: whoever made
    the most recent move — including a seller who just countered — can also
    retract that outstanding proposal without waiting for the other party to
    respond first. A party who is NOT the last actor still can't withdraw;
    their move is reject_offer, which correctly requires the turn.
    """
    await _lock_offer(db, offer)
    _require_party(offer, actor_club_id)
    if actor_club_id != offer.from_club_id and actor_club_id != offer.last_actor_club_id:
        raise ValueError("You can only retract your own most recent offer")
    if _is_terminal(offer.status):
        raise ValueError(f"This offer has already been {offer.status.value.lower()} — it can no longer be withdrawn")

    await _release_offer_budget(db, offer)
    offer.status = OfferStatus.WITHDRAWN
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.WITHDRAWN,
        actor_club_id=actor_club_id,
        payload={},
    ))
    await db.flush()
    return offer


async def staff_withdraw_offer(db: AsyncSession, offer: Offer, *, reason: str) -> Offer:
    """TransferEx staff withdraw an open offer (admin panel). Same effect as
    the buyer withdrawing it: the buyer's reserved fee and wage are released.
    Both clubs are told why. The caller writes the audit event."""
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    await _lock_offer(db, offer)
    if _is_terminal(offer.status):
        raise ValueError(f"This offer has already been {offer.status.value.lower()} — it can no longer be withdrawn")
    await _release_offer_budget(db, offer)
    offer.status = OfferStatus.WITHDRAWN
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.WITHDRAWN,
        actor_club_id=None,
        payload={"admin_action": True, "reason": reason},
    ))
    for club_id in {offer.from_club_id, offer.to_club_id} - {None}:
        await notif_service.notify_club(
            db, uuid.UUID(str(club_id)),
            type=NotificationType.OFFER_WITHDRAWN,
            message=f"TransferEx staff withdrew this offer: {reason}",
            link=f"/offers/{offer.id}",
            related_player_id=offer.player_id,
            group_key=f"offer:{offer.id}",
        )
    await db.flush()
    return offer


async def add_message(
    db: AsyncSession,
    offer: Offer,
    *,
    sender_club_id: uuid.UUID,
    body: str,
    sender_user_id: uuid.UUID | None = None,
) -> OfferMessage:
    """Add a message to an offer thread."""
    _require_party(offer, sender_club_id)
    if _is_terminal(offer.status):
        raise ValueError("Cannot message on a closed offer")

    msg = OfferMessage(
        offer_id=offer.id,
        sender_club_id=sender_club_id,
        sender_user_id=sender_user_id,
        body=body,
    )
    db.add(msg)
    db.add(OfferEvent(
        offer_id=offer.id,
        event_type=OfferEventType.MESSAGE,
        actor_club_id=sender_club_id,
        payload={"body_preview": body[:100]},
    ))
    await db.flush()
    return msg


_ACTIVE_OFFER_STATUSES = {OfferStatus.SENT, OfferStatus.COUNTERED}


def _order_book_club(offer: Offer, my_club_id: uuid.UUID | None):
    """The order book names every club competing for a player, which is exactly
    what an anonymous buyer is avoiding — mask them here too, or the identity
    withheld on the offer itself leaks straight out of the panel beside it.
    Anonymity ends at acceptance, and a club always sees its own entry."""
    from app.sales.schemas import OrderBookClubSummary

    if offer.from_club is None:
        return None
    from app.common.masking import buyer_is_masked, masked_name

    if buyer_is_masked(offer, my_club_id):
        return OrderBookClubSummary(id=None, name=masked_name(offer.from_club), crest_url=None)
    return OrderBookClubSummary(
        id=offer.from_club.id,
        name=offer.from_club.name,
        crest_url=getattr(offer.from_club, "crest_url", None),
    )


def _buyers_own_figure(offer: Offer, events: list[OfferEvent]) -> Decimal | None:
    """The fee (a loan's loan fee) the buying club last put forward.

    An offer row holds the terms on the table, so while the selling club's
    counter waits for an answer, its fee is the seller's ask, not a bid. The
    history says whose each figure was. Events oldest first."""
    field = "loan_fee" if offer.deal_type == DealType.LOAN else "fee_amount"
    on_the_table = getattr(offer, field)
    standing = bid = None
    buyers = False  # is what's on the table the buyer's?
    for e in events:
        payload = e.payload or {}
        previous = payload.get("previous") or {}
        if field in previous:
            standing = None if previous[field] is None else Decimal(str(previous[field]))
            if buyers:
                bid = standing
        if e.event_type == OfferEventType.COUNTER_RETRACTED:
            buyers = True  # the buyer's terms stand again
            continue
        new = (payload.get("changes") or {}).get(field) or payload.get(field)
        if new is not None:
            standing = Decimal(str(new))
        buyers = e.actor_club_id == offer.from_club_id
        if buyers and standing is not None:
            bid = standing
    return on_the_table if buyers or bid is None else bid


async def buyer_bids(db: AsyncSession, offers: list[Offer]) -> dict[uuid.UUID, Decimal | None]:
    """{offer_id: what the buying club itself has bid}, for ranking offers
    against each other. Never rank on `fee_amount`: a seller could counter one
    club and have its rivals told they'd been outbid by a bid nobody made."""
    # Unanswered, it's the buyer's figure; accepted, it's what both agreed.
    plain = (OfferStatus.DRAFT, OfferStatus.SENT, OfferStatus.ACCEPTED)
    moved = [o.id for o in offers if o.status not in plain]
    events: dict[uuid.UUID, list[OfferEvent]] = {}
    if moved:
        for e in (await db.execute(
            select(OfferEvent).where(
                OfferEvent.offer_id.in_(moved),
                OfferEvent.event_type.in_((OfferEventType.SENT, OfferEventType.COUNTERED,
                                           OfferEventType.IMPROVED, OfferEventType.COUNTER_RETRACTED)),
            ).order_by(OfferEvent.created_at, OfferEvent.id)
        )).scalars():
            events.setdefault(e.offer_id, []).append(e)
    return {o.id: _buyers_own_figure(o, events.get(o.id, [])) for o in offers}


def order_book_entries(
    offers: list[Offer], my_club_id: uuid.UUID | None, bids: dict[uuid.UUID, Decimal | None],
) -> list:
    """Order-book rows for offers — shared by the player-scoped competition view
    and the listing's order book, which used to build them separately and had
    drifted: the listing's copy never masked anonymous buyers.

    Live offers first; within them permanent offers ranked by fee, then loans
    ranked by loan fee. A loan and a permanent offer are not the same kind of
    proposal, so a loan is never ranked as if it were a low transfer bid.

    Each row's money is the buying club's own bid (`bids`, from `buyer_bids`).
    A selling club's counter still waiting for an answer is `asked_amount`.
    """
    from app.sales.schemas import OrderBookEntry

    def _key(o: Offer):
        is_loan = o.deal_type == DealType.LOAN
        money = bids[o.id] or 0
        return (o.status not in _ACTIVE_OFFER_STATUSES, is_loan, -float(money))

    entries = []
    rank = 1
    for offer in sorted(offers, key=_key):
        is_active = offer.status in _ACTIVE_OFFER_STATUSES
        is_loan = offer.deal_type == DealType.LOAN
        to_answer = is_active and my_club_id is not None and offer.to_club_id == my_club_id
        bid = bids[offer.id]
        on_the_table = offer.loan_fee if is_loan else offer.fee_amount
        entries.append(OrderBookEntry(
            rank=rank if is_active else 0,
            kind="offer",
            id=offer.id,
            club=_order_book_club(offer, my_club_id),
            fee_amount=offer.fee_amount if is_loan else bid,
            asked_amount=on_the_table if is_active and on_the_table != bid else None,
            # A loan's wage is a term between the clubs; a permanent offer's
            # is the buying club's and the player's business (D2, TX-02).
            wage_weekly=offer.wage_weekly if is_loan else None,
            deal_type=offer.deal_type.value,
            loan_fee=bid if is_loan else offer.loan_fee,
            status=offer.status.value,
            is_countered=offer.status == OfferStatus.COUNTERED,
            is_active=is_active,
            last_action_at=offer.last_action_at,
            expires_at=offer.expires_at if to_answer else None,
            your_move=to_answer and offer.last_actor_club_id != my_club_id,
        ))
        if is_active:
            rank += 1
    return entries


def loan_summary_parts(active_offers: list[Offer]) -> list[str]:
    """The seller's one-line summary counts loan approaches separately, since
    "Best £30m" says nothing about them."""
    loans = sum(1 for o in active_offers if o.deal_type == DealType.LOAN)
    return [f"{loans} loan {'approach' if loans == 1 else 'approaches'}"] if loans else []


# A bid must be at least this share of the asking price (or reference value)
# to see where it stands against rival bids (TX-34: 25% until 2026-12-22,
# when the product owner raised it to half).
SERIOUS_BID_SHARE = Decimal("0.5")


def is_serious_permanent_bid(fee: Decimal | None, reference_price: Decimal | None) -> bool:
    """Reject lowball probes (£1, or under half the asking price or top bid)
    from unlocking rival price bands in the buyer order book."""
    if fee is None or fee <= 0:
        return False
    if reference_price is not None and reference_price > 0:
        return fee >= (reference_price * SERIOUS_BID_SHARE)
    return True


async def competition_positions(db: AsyncSession, player_id: uuid.UUID) -> dict[str, tuple[str, int | None, int]]:
    """{offer_id: (buyer_club_id, rank, of)} for every open offer on a player,
    ranked as the buyer's order book ranks them (`get_offer_competition`): by
    permanent transfer fee, highest first, equal fees sharing a place; loans or
    offers with no fee have no rank. `of` counts every open permanent offer.
    A seller's counter is not a bid, so it changes nobody's place."""
    active = list((await db.execute(select(Offer).where(
        Offer.player_id == player_id, Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED]),
    ))).scalars())
    perm_active = [o for o in active if o.deal_type != DealType.LOAN]
    bids = await buyer_bids(db, perm_active)
    amounts = sorted((b for b in bids.values() if b is not None), reverse=True)
    return {
        str(o.id): (
            str(o.from_club_id),
            amounts.index(bids[o.id]) + 1 if bids.get(o.id) is not None else None,
            len(perm_active),
        )
        for o in active
    }


async def player_visibility(db: AsyncSession, player_id: uuid.UUID) -> str:
    """What bidders for him learn about the other offers: his open listing's
    setting. A club that never listed him never chose to share anything."""
    from app.sales.models import Sale, SaleStatus

    return (await db.execute(
        select(Sale.bidder_visibility).where(Sale.player_id == player_id, Sale.status == SaleStatus.OPEN).limit(1)
    )).scalar_one_or_none() or BidderVisibility.NOTHING


async def offer_visibility(db: AsyncSession, offer: Offer) -> str:
    """The same, for the club that made this offer: the listing it was made
    against, as its offer page shows it."""
    from app.sales.models import Sale

    if offer.sale_id is not None:
        return (await db.execute(select(Sale.bidder_visibility).where(Sale.id == offer.sale_id))).scalar_one()
    return await player_visibility(db, offer.player_id)


def buyer_order_book(
    active_offers: list[Offer],
    entries: list,
    bids: dict[uuid.UUID, Decimal | None],
    my_club_id: uuid.UUID | None,
    *,
    visibility: str,
    asking_price: Decimal | None = None,
    sale_id: uuid.UUID | None = None,
) -> "OrderBookResponse":
    """What a club that isn't the seller sees: its own offer, plus what the
    seller chose to share (review R-05).

    A lone bidder gets the same answer whatever the seller chose, so nothing
    here says "you're the only one". Neither does the low bidder's (TX-34) nor
    a loan's, which don't rank."""
    from app.sales.schemas import OrderBookResponse
    from app.sales.service import _band_width, _compute_tiers

    mine = next((o for o in active_offers if my_club_id is not None and o.from_club_id == my_club_id), None)
    my_entry = next((e for e in entries if mine is not None and e.id == mine.id), None)
    book = OrderBookResponse(
        sale_id=sale_id, role="buyer",
        # Its row number in the full book is a rank too.
        your_entry=my_entry.model_copy(update={"rank": 0}) if my_entry else None,
    )
    others = [o for o in active_offers if o.from_club_id != my_club_id]
    if visibility == BidderVisibility.NOTHING or not others:
        return book
    book.other_interest = True
    if visibility != BidderVisibility.RANKING or mine is None or mine.deal_type == DealType.LOAN:
        return book

    my_bid = bids[mine.id]
    rivals = [bids[o.id] for o in others if o.deal_type != DealType.LOAN and bids[o.id] is not None]
    if my_bid is None or not rivals:
        return book
    amounts = sorted([my_bid, *rivals], reverse=True)
    if not is_serious_permanent_bid(my_bid, asking_price or amounts[0]):
        return book
    book.active_count = len(amounts)
    book.your_rank = amounts.index(my_bid) + 1
    book.is_leading = book.your_rank == 1
    book.your_entry = my_entry.model_copy(update={"rank": book.your_rank})
    book.tiers = _compute_tiers(rivals, my_bid, _band_width(amounts[0]))
    return book


async def notify_competition(
    db: AsyncSession,
    player_id: uuid.UUID,
    before: dict[str, tuple[str, int | None, int]],
    *,
    actor_club_id: uuid.UUID,
) -> None:
    """Tell other buyers when their place among the offers for a player
    changes because of someone else's offer: the first rival appears, or they
    lose the lead. Never who, never how much, and never more than the seller
    lets bidders see on this listing (`offer_visibility`). Call before commit, after
    the offer change has been flushed."""
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.players.models import Player

    after = await competition_positions(db, player_id)
    player = await db.get(Player, player_id)
    name = player.name if player else "the player"
    for offer_id, (club_id, rank, of) in after.items():
        if club_id == str(actor_club_id) or offer_id not in before:
            continue  # the club that acted, or an offer that's new
        _, was_rank, was_of = before[offer_id]
        place = "the leading offer" if rank == 1 else f"{_ordinal(rank)} of {of}" if rank else None
        if was_of == 1 and of > 1:
            title = f"Another club has made an offer for {name}"
            body = f"Yours is now {place}." if place else "Your offer is no longer the only one."
        elif was_rank == 1 and rank != 1:
            title = f"Your offer for {name} is no longer the leading one"
            body = f"Yours is now {place}." if place else ""
        else:
            continue
        offer = await db.get(Offer, uuid.UUID(offer_id))
        visibility = await offer_visibility(db, offer) if offer else BidderVisibility.NOTHING
        if visibility == BidderVisibility.INTEREST and was_of == 1:
            title, body = f"There is other interest in {name}", ""
        elif visibility != BidderVisibility.RANKING:
            continue
        await notif_service.notify_club(
            db, uuid.UUID(club_id), type=NotificationType.OFFER_COMPETITION,
            message=f"{title}. {body}".strip(), link=f"/offers/{offer_id}?tab=bids",
            related_player_id=player_id,
            # The club this buyer is dealing with, the seller: never the rival.
            related_club_id=offer.to_club_id if offer else None,
            title=title, body=body or None, group_key=f"offer:{offer_id}",
        )


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


async def get_offer_competition(
    db: AsyncSession,
    player_id: uuid.UUID,
    my_club_id: uuid.UUID | None,
) -> "OrderBookResponse":
    """Player-scoped order book. Works for both sale-linked and standalone offers."""
    from app.sales.schemas import OrderBookResponse
    from app.sales.service import _fmt_millions

    result = await db.execute(
        select(Offer)
        .where(Offer.player_id == player_id)
        .options(selectinload(Offer.from_club))
        .order_by(Offer.fee_amount.desc().nullsfirst(), Offer.created_at.asc())
    )
    all_offers = list(result.scalars())
    _active = {OfferStatus.SENT, OfferStatus.COUNTERED}

    # The seller's view is of the offers it received. A club bidding for him is
    # a buyer, even if it sold him before: otherwise it would see its rivals.
    received = [o for o in all_offers if my_club_id is not None and o.to_club_id == my_club_id]
    bidding = any(o.from_club_id == my_club_id and o.status in _active for o in all_offers)
    is_seller = bool(received) and not bidding
    if is_seller:
        all_offers = received
    active_offers = [o for o in all_offers if o.status in _active]
    active_count = len(active_offers)

    bids = await buyer_bids(db, all_offers)
    entries = order_book_entries(all_offers, my_club_id, bids)

    if is_seller:
        best = max(
            (bids[o.id] for o in active_offers if bids[o.id] and o.deal_type != DealType.LOAN),
            default=None,
        )
        parts = [f"{active_count} {'club' if active_count == 1 else 'clubs'}"]
        if best:
            parts.append(f"Best {_fmt_millions(best)}")
        parts.extend(loan_summary_parts(active_offers))
        return OrderBookResponse(
            role="seller",
            active_count=active_count,
            entries=entries,
            summary=" · ".join(parts),
        )
    return buyer_order_book(
        active_offers, entries, bids, my_club_id, visibility=await player_visibility(db, player_id),
    )


async def expire_stale_offers(db: AsyncSession) -> int:
    """Batch-expire all SENT/COUNTERED offers past their expires_at."""
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(Offer)
        .where(
            Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED]),
            Offer.expires_at < now,
        )
        .with_for_update(skip_locked=True)
    )
    offers = list(result.scalars())

    count = 0
    for offer in offers:
        await _release_offer_budget(db, offer)
        offer.status = OfferStatus.EXPIRED
        db.add(OfferEvent(
            offer_id=offer.id,
            event_type=OfferEventType.EXPIRED,
            payload={},
        ))
        count += 1

    if count:
        await db.flush()
    return count


async def close_offers_for_ended_contract(db: AsyncSession, player) -> int:
    """His contract ended (players/contract_expiry.py), so there's no club to
    buy him from: his open offers expire, what they held is released, and both
    clubs are told. Returns how many."""
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    offers = list((await db.execute(
        select(Offer).where(Offer.player_id == player.id,
                            Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED])).with_for_update()
    )).scalars())
    for offer in offers:
        await _release_offer_budget(db, offer)
        offer.status = OfferStatus.EXPIRED
        db.add(OfferEvent(
            offer_id=offer.id, event_type=OfferEventType.EXPIRED, payload={"reason": "contract_ended"},
        ))
        await notif_service.notify_club(
            db, offer.from_club_id, type=NotificationType.OFFER_REJECTED,
            message=f"{player.name}'s contract has ended, so your offer is closed and the money it held is released. "
                    "He's a free agent: you can approach him directly",
            link=f"/offers/{offer.id}", related_player_id=offer.player_id,
        )
    if offers:
        await db.flush()
    return len(offers)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _check_not_expired(offer: Offer) -> None:
    if offer.expires_at is None:
        return
    # SQLite returns naive datetimes; treat them as UTC
    exp = offer.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        raise ValueError("Offer has expired")


def _require_party(offer: Offer, club_id: uuid.UUID) -> None:
    if club_id not in (offer.from_club_id, offer.to_club_id):
        raise ValueError("You are not a party to this offer")


def _require_turn(offer: Offer, actor_club_id: uuid.UUID) -> None:
    """Enforce turn order: you cannot act if you were the last to act."""
    if offer.last_actor_club_id is not None and offer.last_actor_club_id == actor_club_id:
        raise ValueError("It is not your turn — waiting for the other party to respond")


async def _release_offer_budget(db: AsyncSession, offer: Offer) -> None:
    reserved = offer.reserved_transfer_amount or Decimal("0")
    wage_reserved = offer.reserved_wage_weekly or Decimal("0")
    if reserved > 0 or wage_reserved > 0:
        await clubs_module.service.release_budget(
            db,
            club_id=offer.from_club_id,
            transfer_amount=reserved,
            wage_weekly=wage_reserved,
        )
        offer.reserved_transfer_amount = Decimal("0")
        offer.reserved_wage_weekly = Decimal("0")


async def pending_acceptance(db: AsyncSession, offer_id: uuid.UUID, club_id: uuid.UUID):
    """The club's acceptance of this offer waiting on an approver, if any
    (a PENDING, unexpired ACCEPT_OFFER approval for it)."""
    from datetime import datetime, timezone

    from app.approvals.models import ApprovalActionType, ApprovalStatus, PendingApproval

    return (await db.execute(
        select(PendingApproval)
        .where(
            PendingApproval.club_id == club_id,
            PendingApproval.action_type == ApprovalActionType.ACCEPT_OFFER,
            PendingApproval.status == ApprovalStatus.PENDING,
            PendingApproval.expires_at > datetime.now(timezone.utc),
            PendingApproval.payload_json["offer_id"].as_string() == str(offer_id),
        )
        .order_by(PendingApproval.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
