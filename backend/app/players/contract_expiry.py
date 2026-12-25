"""End contracts once their last day has passed (review B-01).

Nothing did this: the player stayed CONTRACTED, his wage stayed on the club's
bill, and nobody could sign him, because the pre-contract path refuses an
expired contract and the free-agent path refuses a contracted player.

A contract still runs on its end date; it's ended the day after. Left alone,
for a later run to pick up:
- a player on loan: the loan's own job ends it first (loans/service), and it
  doesn't restore a parent contract that has run out;
- a player in an agreed transfer, permanent or loan: it completes, or falls
  through at the window's close, and his contract ends the next day;
- a confirmed pre-contract: `execute_due_pre_contracts` moves him.
"""
import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.players.models import Contract, Player

logger = logging.getLogger(__name__)


async def expire_contracts(db: AsyncSession, today: date | None = None) -> int:
    """Daily job. Returns how many contracts ended. Each is done in its own
    savepoint, so one that fails doesn't hold up the rest. Caller commits."""
    today = today or datetime.now(timezone.utc).date()
    due = (await db.execute(
        select(Contract.id, Contract.player_id)
        .where(Contract.is_active.is_(True), Contract.end_date.is_not(None), Contract.end_date < today)
        .order_by(Contract.end_date, Contract.id)
    )).all()
    ended = 0
    for contract_id, player_id in due:
        try:
            async with db.begin_nested():
                ended += await _end_contract(db, contract_id, player_id, today)
        except Exception:
            logger.exception("Couldn't end contract %s", contract_id)
    return ended


async def _must_wait(db: AsyncSession, player_id: uuid.UUID) -> bool:
    from app.deals.models import Deal, DealStatus, DealType
    from app.deals.service import OPEN_DEAL_STATUSES
    from app.loans.service import get_active_loan

    if await get_active_loan(db, player_id) is not None:
        return True
    deals = (await db.execute(
        select(Deal).where(Deal.player_id == player_id, Deal.status.in_(OPEN_DEAL_STATUSES))
    )).scalars()
    return any(
        d.deal_type not in (DealType.FREE_TRANSFER, DealType.PRE_CONTRACT) or d.status == DealStatus.PENDING_COMPLETION
        for d in deals
    )


async def _end_contract(db: AsyncSession, contract_id: uuid.UUID, player_id: uuid.UUID, today: date) -> int:
    from app.audit import service as audit_service
    from app.clubs import service as clubs_service
    from app.enquiries.models import Enquiry, EnquiryStatus
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.offers.service import close_offers_for_ended_contract
    from app.players.service import normalize_player_status
    from app.sales.models import Sale, SaleStatus
    from app.sales.service import withdraw_sale

    player = (await db.execute(
        select(Player).where(Player.id == player_id).with_for_update()
    )).scalar_one()
    contract = (await db.execute(
        select(Contract).where(Contract.id == contract_id).with_for_update().execution_options(populate_existing=True)
    )).scalar_one()
    # Renewed or ended since the list was read.
    if not contract.is_active or contract.end_date is None or contract.end_date >= today:
        return 0
    if await _must_wait(db, player.id):
        return 0

    await close_offers_for_ended_contract(db, player)
    for sale in (await db.execute(
        select(Sale).where(Sale.player_id == player.id, Sale.status == SaleStatus.OPEN)
    )).scalars().all():
        await withdraw_sale(db, sale, None)
    for enquiry in (await db.execute(
        select(Enquiry).where(Enquiry.player_id == player.id, Enquiry.status == EnquiryStatus.OPEN)
    )).scalars():
        enquiry.status = EnquiryStatus.CLOSED

    contract.is_active = False
    if contract.wage_weekly:
        await clubs_service.release_budget(db, contract.club_id, Decimal("0"), contract.wage_weekly)
    # These name the club he has just left. Kept, they'd read as a club
    # outside TransferEx still holding him (ADR 0003), so he couldn't sign.
    player.team_name = None
    player.world_team_id = None
    await db.flush()
    await normalize_player_status(db, player)

    ended_on = f"{contract.end_date.day} {contract.end_date:%B %Y}"
    await audit_service.emit(
        db, entity_type="PLAYER", entity_id=player.id, action="CONTRACT_EXPIRED",
        payload={"contract_id": str(contract.id), "club_id": str(contract.club_id),
                 "end_date": contract.end_date.isoformat(),
                 "wage_weekly": str(contract.wage_weekly) if contract.wage_weekly else None},
        description=f"{player.name}'s contract ended on {ended_on}; he is now a free agent",
    )
    await notif_service.notify_club(
        db, contract.club_id, type=NotificationType.REGISTRATION_UPDATED, related_player_id=player.id,
        message=f"{player.name}'s contract ended on {ended_on}. He has left your squad as a free agent, "
                "and his wage is off your budget.",
        link=f"/players/market/{player.id}",
    )
    return 1
