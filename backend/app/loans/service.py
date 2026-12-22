"""Loan lifecycle — feature_spec/loan-transfers.md phase 2.

Two operations live here: starting a loan (called from `_complete_deal` when a
LOAN deal completes) and ending one. Ending is deliberately a single function
with a reason, because every way a loan can end — running to term, an early
recall, the parent selling the player — has to unwind the same finance and the
same contracts. Phase 3's expiry job and recall endpoint call `end_loan` too.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import clubs as clubs_module
from app.audit import service as audit_service
from app.clubs.models import Club
from app.loans.models import LoanEndReason, LoanStatus, PlayerLoan
from app.notifications import service as notif_service
from app.notifications.models import NotificationType
from app.players.models import Contract, Player

# How far ahead both clubs are warned that a loan is running out. Two weeks is
# enough to plan a return or open a renewal without becoming background noise.
LOAN_ENDING_SOON_DAYS = 14


async def _notify_both_clubs(
    db: AsyncSession,
    loan: PlayerLoan,
    *,
    type: NotificationType,
    message: str,
) -> None:
    """Both sides of a loan care about every event in its life."""
    club_ids = [cid for cid in (loan.parent_club_id, loan.loanee_club_id) if cid is not None]
    if not club_ids:
        return
    clubs = (
        await db.execute(select(Club).where(Club.id.in_(club_ids)))
    ).scalars().all()
    for club in clubs:
        if club.user_id is None:
            continue
        await notif_service.create_notification(
            db,
            recipient_user_id=club.user_id,
            type=type,
            message=message,
            link=f"/players/market/{loan.player_id}",
            related_player_id=loan.player_id,
        )


async def get_active_loan(db: AsyncSession, player_id: uuid.UUID) -> PlayerLoan | None:
    """The loan currently holding this player's registration, if any."""
    result = await db.execute(
        select(PlayerLoan).where(
            PlayerLoan.player_id == uuid.UUID(str(player_id)),
            PlayerLoan.status == LoanStatus.ACTIVE,
        )
    )
    return result.scalars().first()


async def get_active_loans_for_players(
    db: AsyncSession, player_ids: list[uuid.UUID]
) -> dict[uuid.UUID, PlayerLoan]:
    """Active loans for a list of players in one query — no N+1 for squad views."""
    if not player_ids:
        return {}
    ids = [uuid.UUID(str(p)) for p in player_ids]
    result = await db.execute(
        select(PlayerLoan).where(
            PlayerLoan.player_id.in_(ids), PlayerLoan.status == LoanStatus.ACTIVE
        )
    )
    return {row.player_id: row for row in result.scalars()}


async def start_loan(
    db: AsyncSession,
    *,
    deal,
    player: Player,
    parent_contract: Contract | None,
    loanee_contract: Contract,
    loanee_wage_share: Decimal,
) -> PlayerLoan:
    """Record the loan created by a completing LOAN deal.

    The contract swap itself is done by the caller (`_complete_deal`), because
    it has to happen in the same unit of work as the finance settlement. This
    function records what happened, including the pointer back to the parent's
    suspended contract that makes the return a restore.
    """
    loan = PlayerLoan(
        player_id=uuid.UUID(str(player.id)),
        deal_id=uuid.UUID(str(deal.id)),
        parent_club_id=deal.seller_club_id,
        loanee_club_id=deal.buyer_club_id,
        parent_contract_id=parent_contract.id if parent_contract else None,
        loanee_contract_id=loanee_contract.id,
        start_date=deal.loan_start,
        end_date=deal.loan_end,
        loan_fee=deal.loan_fee,
        wage_split_pct=deal.wage_split_pct,
        loanee_wage_share=loanee_wage_share,
        option_to_buy=deal.option_to_buy,
        obligation_to_buy=deal.obligation_to_buy,
        obligation_conditions=deal.obligation_conditions if deal.obligation_to_buy else None,
        recall_allowed=deal.recall_allowed,
        status=LoanStatus.ACTIVE,
    )
    db.add(loan)
    await db.flush()

    await audit_service.emit(
        db,
        entity_type="LOAN", entity_id=loan.id,
        action="LOAN_STARTED",
        payload={
            "player_id": str(player.id),
            "parent_club_id": str(deal.seller_club_id),
            "loanee_club_id": str(deal.buyer_club_id),
            "end_date": str(deal.loan_end),
            "loanee_wage_share": str(loanee_wage_share),
        },
        description=f"Loan started — returns {deal.loan_end}",
    )
    await _notify_both_clubs(
        db, loan,
        type=NotificationType.LOAN_STARTED,
        message=f"{player.name} is on loan until {deal.loan_end:%d %b %Y}",
    )
    return loan


async def start_real_world_loan(
    db: AsyncSession,
    *,
    player: Player,
    start_date,
    end_date,
    wage_split_pct: Decimal = Decimal("0"),
    parent_club_id: uuid.UUID | None = None,
    loanee_club_id: uuid.UUID | None = None,
    parent_world_team_id: uuid.UUID | None = None,
    loanee_world_team_id: uuid.UUID | None = None,
    loanee_wage_weekly: Decimal | None = None,
) -> PlayerLoan:
    """Record a real-world loan (no TransferEx deal).

    Supports all three directions:
      - TransferEx -> TransferEx: suspends parent contract, creates active loanee contract.
      - TransferEx -> Outside: keeps parent contract active (parent still owns & can sell).
      - Outside -> TransferEx: creates active loanee contract with parent_club_id=None
        so the loanee has him in their squad without ownership or sell rights.
    """
    from app.players.models import PlayerStatus

    parent_contract: Contract | None = None
    loanee_contract: Contract | None = None
    loanee_wage_share = Decimal("0")

    active_contract = (
        await db.execute(
            select(Contract).where(Contract.player_id == player.id, Contract.is_active.is_(True))
        )
    ).scalars().first()

    if parent_club_id is not None and loanee_club_id is not None:
        # TransferEx -> TransferEx
        parent_contract = active_contract
        if parent_contract is not None:
            parent_contract.is_active = False
            if parent_contract.wage_weekly and wage_split_pct > 0:
                loanee_wage_share = (parent_contract.wage_weekly * wage_split_pct).quantize(Decimal("0.01"))
                parent_fin = await clubs_module.service.get_finance_for_update(db, parent_club_id)
                if parent_fin:
                    parent_fin.wage_reserved_weekly = max(
                        Decimal("0"), parent_fin.wage_reserved_weekly - loanee_wage_share
                    )
        loanee_contract = Contract(
            player_id=player.id,
            club_id=loanee_club_id,
            is_active=True,
            start_date=start_date,
            end_date=end_date,
            wage_weekly=loanee_wage_share if loanee_wage_share > 0 else None,
            notes="Loan registration from real-world move; terms to confirm.",
        )
        db.add(loanee_contract)
        await db.flush()
        if loanee_wage_share > 0:
            loanee_fin = await clubs_module.service.get_finance_for_update(db, loanee_club_id)
            if loanee_fin:
                loanee_fin.wage_reserved_weekly += loanee_wage_share
        player.current_club_id = loanee_club_id
        player.status = PlayerStatus.CONTRACTED
    elif parent_club_id is not None and loanee_club_id is None:
        # TransferEx -> Outside: parent keeps active contract & ownership.
        parent_contract = active_contract
    elif parent_club_id is None and loanee_club_id is not None:
        # Outside -> TransferEx: loanee gets squad registration, zero ownership.
        # Its wage, when staff enter one, is held against its wage budget and
        # released by end_loan like any loanee share (TX-23).
        if loanee_wage_weekly is not None and loanee_wage_weekly > 0:
            loanee_wage_share = Decimal(loanee_wage_weekly).quantize(Decimal("0.01"))
        loanee_contract = Contract(
            player_id=player.id,
            club_id=loanee_club_id,
            is_active=True,
            start_date=start_date,
            end_date=end_date,
            wage_weekly=loanee_wage_share if loanee_wage_share > 0 else None,
            notes="Incoming loan from outside club; not owned by this club.",
        )
        db.add(loanee_contract)
        await db.flush()
        if loanee_wage_share > 0:
            loanee_fin = await clubs_module.service.get_finance_for_update(db, loanee_club_id)
            if loanee_fin:
                loanee_fin.wage_reserved_weekly += loanee_wage_share
        player.current_club_id = loanee_club_id
        player.status = PlayerStatus.CONTRACTED
    else:
        raise ValueError("A loan must involve at least one TransferEx club.")

    loan = PlayerLoan(
        player_id=player.id,
        deal_id=None,
        parent_club_id=parent_club_id,
        loanee_club_id=loanee_club_id,
        parent_world_team_id=parent_world_team_id,
        loanee_world_team_id=loanee_world_team_id,
        parent_contract_id=parent_contract.id if parent_contract else None,
        loanee_contract_id=loanee_contract.id if loanee_contract else None,
        start_date=start_date,
        end_date=end_date,
        wage_split_pct=wage_split_pct if wage_split_pct > 0 else None,
        loanee_wage_share=loanee_wage_share,
        status=LoanStatus.ACTIVE,
    )
    db.add(loan)
    await db.flush()
    return loan


async def end_loan(
    db: AsyncSession,
    loan: PlayerLoan,
    *,
    reason: LoanEndReason,
    restore_parent: bool = True,
) -> PlayerLoan:
    """End a loan and unwind it.

    `restore_parent=False` is for the cases where the player is not going back
    — the parent sold him, or the loanee bought him. There the caller is about
    to run a permanent transfer that will create the new owner's contract, so
    restoring the parent's would immediately be undone and would briefly leave
    two active contracts, which `normalize_player_status` cannot represent.

    The parent's contract is only restored if it has not expired in the
    meantime. If it has, the player becomes a free agent — correct, and the
    single path in this feature that can turn a squad player into one, which is
    why offer validation refuses a loan that outlasts the parent contract.
    """
    if loan.status != LoanStatus.ACTIVE:
        raise ValueError(f"Loan is already {loan.status.value}")

    now = datetime.now(timezone.utc)
    today = now.date()

    player = (
        await db.execute(select(Player).where(Player.id == loan.player_id))
    ).scalar_one()

    # Loanee: stop paying their share and give up the registration.
    if loan.loanee_club_id is not None:
        loanee_fin = await clubs_module.service.get_finance_for_update(db, loan.loanee_club_id)
        if loanee_fin and loan.loanee_wage_share > 0:
            loanee_fin.wage_reserved_weekly = max(
                Decimal("0"), loanee_fin.wage_reserved_weekly - loan.loanee_wage_share
            )
    if loan.loanee_contract_id is not None:
        await db.execute(
            update(Contract)
            .where(Contract.id == loan.loanee_contract_id)
            .values(is_active=False)
        )

    parent_contract = None
    if loan.parent_contract_id is not None:
        parent_contract = (
            await db.execute(select(Contract).where(Contract.id == loan.parent_contract_id))
        ).scalar_one_or_none()

    # For a TransferEx -> Outside loan, loanee_contract_id is None and the parent
    # contract stayed active throughout, so only restore when it was suspended.
    if restore_parent and loan.parent_club_id is not None:
        expired = (
            parent_contract is not None
            and parent_contract.end_date is not None
            and parent_contract.end_date < today
        )
        if parent_contract is not None and not expired and not parent_contract.is_active:
            parent_contract.is_active = True
            # The parent picks the share back up. Their finance kept only the
            # portion they were paying during the loan, so this restores the
            # difference rather than the whole wage.
            parent_fin = await clubs_module.service.get_finance_for_update(
                db, loan.parent_club_id
            )
            if parent_fin and loan.loanee_wage_share > 0:
                parent_fin.wage_reserved_weekly += loan.loanee_wage_share
    elif not restore_parent and loan.parent_club_id is not None:
        # Not going home: release whatever the parent was still carrying, since
        # the permanent transfer about to run reads the seller's *active*
        # contract for that figure and will find none.
        parent_fin = await clubs_module.service.get_finance_for_update(
            db, loan.parent_club_id
        )
        if parent_fin and parent_contract is not None and parent_contract.wage_weekly:
            retained = max(
                Decimal("0"), parent_contract.wage_weekly - loan.loanee_wage_share
            )
            if retained > 0:
                parent_fin.wage_reserved_weekly = max(
                    Decimal("0"), parent_fin.wage_reserved_weekly - retained
                )

    loan.status = (
        LoanStatus.CONVERTED
        if reason in (LoanEndReason.OPTION_EXERCISED, LoanEndReason.OBLIGATION, LoanEndReason.PARENT_SOLD)
        else LoanStatus.RECALLED
        if reason == LoanEndReason.RECALLED
        else LoanStatus.COMPLETED
    )
    loan.ended_at = now
    loan.end_reason = reason.value
    await db.flush()

    # TX-23: an inbound loan from an outside club ends with him going back to
    # it, never as a free agent. The data feed may have moved him to the
    # loanee meanwhile, so put his world team back from the loan record.
    inbound = loan.parent_club_id is None and loan.loanee_club_id is not None
    if restore_parent and inbound and loan.parent_world_team_id is not None:
        from app.world.models import WorldTeam

        parent_team = await db.get(WorldTeam, loan.parent_world_team_id)
        player.world_team_id = loan.parent_world_team_id
        if parent_team is not None:
            player.team_name = parent_team.name

    # Only normalize when the player is actually settling somewhere now. In the
    # not-going-home cases the caller creates the new owner's contract straight
    # after, and normalizing here would briefly mark him a free agent.
    if restore_parent and inbound and loan.parent_world_team_id is None and not player.team_name \
            and player.world_team_id is None:
        # An older inbound loan with no parent club on record: he is still
        # somebody's, so he is external, not free (TX-23). Staff fix the club.
        from app.players.models import PlayerStatus

        player.status = PlayerStatus.EXTERNAL
        player.current_club_id = None
    elif restore_parent:
        from app.players import service as players_service

        await players_service.normalize_player_status(db, player)

    await audit_service.emit(
        db,
        entity_type="LOAN", entity_id=loan.id,
        action="LOAN_ENDED",
        payload={"reason": reason.value, "status": loan.status.value},
        description=f"Loan ended — {reason.value.lower().replace('_', ' ')}",
    )

    if reason == LoanEndReason.RECALLED:
        message = f"{player.name} has been recalled by his parent club"
        notif_type = NotificationType.LOAN_RECALLED
    elif reason == LoanEndReason.PARENT_SOLD:
        message = f"{player.name}'s loan has ended — his parent club has sold him"
        notif_type = NotificationType.LOAN_ENDED
    elif reason == LoanEndReason.OBLIGATION_NOT_MET:
        message = (
            f"{player.name}'s loan has ended and he returns to his club: both clubs confirmed "
            "the obligation's conditions were not met"
        )
        notif_type = NotificationType.LOAN_ENDED
    else:
        message = f"{player.name}'s loan has ended"
        notif_type = NotificationType.LOAN_ENDED
    await _notify_both_clubs(db, loan, type=notif_type, message=message)

    return loan


async def recall_player(
    db: AsyncSession, loan: PlayerLoan, *, actor_club_id: uuid.UUID
) -> PlayerLoan:
    """Parent club ends a loan early. Only if the terms allowed it.

    Not window-gated: a loan ending is the agreement running its course, and
    blocking it outside a transfer window would strand players at the wrong club
    indefinitely (D8).
    """
    if loan.parent_club_id != actor_club_id:
        raise PermissionError("Only the parent club can recall a player")
    if not loan.recall_allowed:
        raise ValueError("This loan was agreed without a recall option")
    return await end_loan(db, loan, reason=LoanEndReason.RECALLED)


async def _start_conversion(db: AsyncSession, loan: PlayerLoan, *, player: Player):
    """Create the permanent deal a loan turns into.

    Shared by the two ways that happens — the loanee exercising an option, and
    an obligation crystallising at expiry — because the mechanics are identical
    and only the trigger differs.

    The deal runs the ordinary flow: budget checks, medical, paperwork,
    completion. It was already agreed in principle, so it needs no
    re-negotiation, but it emphatically still needs the normal gates — a club
    that cannot fund the option when it falls due should have the deal collapse
    like any other, not have the platform move a player it has not paid for.

    The loan deliberately stays ACTIVE while that deal runs. The player keeps
    playing for the loanee under the loan he is already on, and the loan is
    ended by `_complete_deal` when the purchase actually completes. Ending it
    here would deactivate his registration and leave him with no active
    contract at all for however many days the deal takes.
    """
    from app.deals.models import Deal, DealStage, DealStatus, DealType

    fee = loan.option_to_buy or Decimal("0")
    from app.deals.service import require_no_committed_deal

    await require_no_committed_deal(db, loan.player_id)  # TX-13

    # The wage he is already on at the loanee is the natural starting point;
    # personal terms can still move it in the deal room.
    loanee_contract = None
    if loan.loanee_contract_id is not None:
        loanee_contract = (
            await db.execute(select(Contract).where(Contract.id == loan.loanee_contract_id))
        ).scalar_one_or_none()

    deal = Deal(
        buyer_club_id=loan.loanee_club_id,
        seller_club_id=loan.parent_club_id,
        player_id=loan.player_id,
        agreed_fee=fee,
        agreed_wage_weekly=loanee_contract.wage_weekly if loanee_contract else None,
        deal_type=DealType.PERMANENT,
        status=DealStatus.IN_PROGRESS,
        stage=DealStage.PERSONAL_TERMS,
    )
    db.add(deal)
    from app.deals.service import set_window_expiry
    await set_window_expiry(db, deal)  # collapses at the window's close (ADR 0014)
    await db.flush()

    # Reserve (checking affordability) then commit the fee against the buyer,
    # exactly as accepting an offer would. Calling commit_budget directly would
    # skip the affordability check and deduct unrelated offers' reservations.
    if fee > 0:
        await clubs_module.service.reserve_budget(
            db, club_id=loan.loanee_club_id, transfer_amount=fee
        )
        await clubs_module.service.commit_budget(
            db, club_id=loan.loanee_club_id, transfer_amount=fee
        )

    loan.conversion_deal_id = deal.id
    await db.flush()

    await audit_service.emit(
        db,
        entity_type="LOAN", entity_id=loan.id,
        action="LOAN_CONVERSION_STARTED",
        payload={
            "deal_id": str(deal.id),
            "fee": str(fee),
            "obligation": loan.obligation_to_buy,
        },
        description=(
            "Obligation to buy triggered at expiry"
            if loan.obligation_to_buy
            else "Option to buy exercised"
        ),
    )
    # A conditional obligation only gets here once both clubs have confirmed
    # its conditions were met (resolve_conditional_obligation).
    message = (
        f"{player.name}'s loan is becoming permanent — "
        f"{'obligation' if loan.obligation_to_buy else 'option'} triggered at "
        f"{fee:,.0f}"
    )
    if is_conditional_obligation(loan):
        message += ", both clubs having confirmed its conditions were met"
    await _notify_both_clubs(db, loan, type=NotificationType.LOAN_CONVERTED, message=message)
    return deal


def is_conditional_obligation(loan: PlayerLoan) -> bool:
    """An obligation to buy with conditions the platform cannot check."""
    return bool(
        loan.obligation_to_buy and loan.option_to_buy is not None and (loan.obligation_conditions or "").strip()
    )


async def answer_obligation_conditions(
    db: AsyncSession, loan: PlayerLoan, *, actor_club_id: uuid.UUID, met: bool,
    actor_user_id: uuid.UUID | None = None,
) -> str:
    """One club's answer to "were the obligation's conditions met?".

    Either club may answer at any time during the loan, and change its answer
    until the question is settled. Once the loan has reached its end date the
    answers are acted on at once (see resolve_conditional_obligation).
    Returns the outcome: "converted", "returned" or "waiting".
    """
    if loan.status != LoanStatus.ACTIVE:
        raise ValueError(f"Loan is already {loan.status.value}")
    if not is_conditional_obligation(loan):
        raise ValueError("This loan has no conditional obligation to buy")
    if loan.conversion_deal_id is not None:
        raise ValueError("The purchase has already started")
    if actor_club_id == loan.parent_club_id:
        loan.parent_obligation_answer = "MET" if met else "NOT_MET"
        other_club_id = loan.loanee_club_id
    elif actor_club_id == loan.loanee_club_id:
        loan.loanee_obligation_answer = "MET" if met else "NOT_MET"
        other_club_id = loan.parent_club_id
    else:
        raise PermissionError("Only the two clubs in this loan can answer")
    await db.flush()

    player = (await db.execute(select(Player).where(Player.id == loan.player_id))).scalar_one()
    await audit_service.emit(
        db, entity_type="LOAN", entity_id=loan.id, action="OBLIGATION_CONDITIONS_ANSWERED",
        actor_user_id=actor_user_id,
        payload={"club_id": str(actor_club_id), "met": met},
        description=f"A club said the obligation's conditions were {'met' if met else 'not met'}",
    )
    other = (await db.execute(select(Club).where(Club.id == other_club_id))).scalar_one_or_none()
    if other is not None and other.user_id is not None:
        await notif_service.create_notification(
            db, recipient_user_id=other.user_id, type=NotificationType.LOAN_CONVERTED,
            message=(
                f"The other club says the conditions of {player.name}'s obligation to buy were "
                f"{'met' if met else 'not met'} — confirm your answer"
            ),
            link=f"/players/market/{loan.player_id}", related_player_id=loan.player_id,
        )
    if loan.end_date <= datetime.now(timezone.utc).date():
        return await resolve_conditional_obligation(db, loan, player=player)
    return "waiting"


async def resolve_conditional_obligation(db: AsyncSession, loan: PlayerLoan, *, player: Player) -> str:
    """At or after the loan's end: both clubs said met → the purchase starts;
    both said not met → he returns to his club; otherwise (an answer missing,
    or the clubs disagree) nothing happens and the loan waits for them."""
    answers = (loan.parent_obligation_answer, loan.loanee_obligation_answer)
    if answers == ("MET", "MET"):
        await _start_conversion(db, loan, player=player)
        return "converted"
    if answers == ("NOT_MET", "NOT_MET"):
        await end_loan(db, loan, reason=LoanEndReason.OBLIGATION_NOT_MET)
        return "returned"
    return "waiting"


def awaiting_obligation_decision(loan: PlayerLoan, today=None) -> bool:
    """A conditional obligation past its end date that the clubs have not
    settled: an answer missing, or the two clubs disagree."""
    today = today or datetime.now(timezone.utc).date()
    return (
        loan.status == LoanStatus.ACTIVE
        and is_conditional_obligation(loan)
        and loan.conversion_deal_id is None
        and loan.end_date <= today
    )


async def staff_decide_obligation(
    db: AsyncSession, loan: PlayerLoan, *, met: bool, reason: str, actor_user_id: uuid.UUID | None = None,
) -> str:
    """TransferEx staff settle a conditional obligation the clubs could not:
    one of them never answered, or they disagree. Met starts the purchase;
    not met returns the player. Needs a reason, which both clubs see and the
    audit keeps. Returns "converted" or "returned"."""
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("Give a reason — both clubs see it")
    if not awaiting_obligation_decision(loan):
        raise ValueError("This loan has no unsettled conditional obligation past its end date")

    player = (await db.execute(select(Player).where(Player.id == loan.player_id))).scalar_one()
    await audit_service.emit(
        db, entity_type="LOAN", entity_id=loan.id, action="OBLIGATION_DECIDED_BY_STAFF",
        actor_user_id=actor_user_id,
        payload={
            "met": met, "reason": reason,
            "parent_answer": loan.parent_obligation_answer, "loanee_answer": loan.loanee_obligation_answer,
        },
        description=f"TransferEx decided the obligation's conditions were {'met' if met else 'not met'}: {reason}",
    )
    await _notify_both_clubs(
        db, loan, type=NotificationType.LOAN_CONVERTED if met else NotificationType.LOAN_ENDED,
        message=(
            f"TransferEx has decided the conditions of {player.name}'s obligation to buy were "
            f"{'met — the purchase starts' if met else 'not met — he returns to his club'}. Reason: {reason}"
        ),
    )
    if met:
        await _start_conversion(db, loan, player=player)
        return "converted"
    await end_loan(db, loan, reason=LoanEndReason.OBLIGATION_NOT_MET)
    return "returned"


async def exercise_option(
    db: AsyncSession, loan: PlayerLoan, *, actor_club_id: uuid.UUID
):
    """The loanee buys the player before the loan runs out.

    Never automatic, unlike an obligation (D7): an option is a right, and
    exercising it is a decision the club has to actually take.
    """
    check_can_exercise_option(loan, actor_club_id=actor_club_id)

    player = (
        await db.execute(select(Player).where(Player.id == loan.player_id))
    ).scalar_one()
    return await _start_conversion(db, loan, player=player)


def check_can_exercise_option(loan: PlayerLoan, *, actor_club_id: uuid.UUID) -> None:
    """Every reason the option cannot be exercised right now. Separate so the
    router can run it before capturing a spending approval — an approver should
    never be asked to sign off an option that could not be exercised anyway."""
    if loan.loanee_club_id != actor_club_id:
        raise PermissionError("Only the club he is on loan at can exercise the option")
    if loan.status != LoanStatus.ACTIVE:
        raise ValueError(f"Loan is already {loan.status.value}")
    if loan.option_to_buy is None:
        raise ValueError("This loan was agreed without an option to buy")
    if loan.conversion_deal_id is not None:
        raise ValueError("This loan is already being made permanent")
    if loan.end_date < datetime.now(timezone.utc).date():
        raise ValueError("The loan has already ended — the option can no longer be exercised")


async def process_due_loans(db: AsyncSession) -> dict[str, int]:
    """Daily job: return loans that have reached their end date, and warn on
    those about to. An obligation to buy is phase 4 — until then such a loan
    returns like any other and the clubs settle it themselves, which is visible
    rather than silently wrong."""
    now = datetime.now(timezone.utc)
    today = now.date()
    returned = 0
    warned = 0
    converted = 0

    due = (
        await db.execute(
            select(PlayerLoan).where(
                PlayerLoan.status == LoanStatus.ACTIVE, PlayerLoan.end_date <= today
            )
        )
    ).scalars().all()
    for loan in due:
        # An obligation to buy crystallises instead of returning him: the two
        # clubs already agreed he would be bought, so sending him home and
        # asking them to re-do it as a fresh transfer would contradict the
        # terms. The loan stays ACTIVE while that deal runs and is ended by
        # the deal completing — conversion_deal_id is what stops this job
        # starting a second deal on tomorrow's run.
        if is_conditional_obligation(loan):
            # Both clubs must confirm the conditions (product decision,
            # 2026-09-28). Settle it if they have; otherwise ask them, once.
            if loan.conversion_deal_id is None:
                player = (
                    await db.execute(select(Player).where(Player.id == loan.player_id))
                ).scalar_one_or_none()
                if player is not None:
                    outcome = await resolve_conditional_obligation(db, loan, player=player)
                    if outcome == "converted":
                        converted += 1
                    elif outcome == "returned":
                        returned += 1
                    elif loan.obligation_prompted_at is None:
                        await _notify_both_clubs(
                            db, loan, type=NotificationType.LOAN_ENDING_SOON,
                            message=(
                                f"{player.name}'s loan has reached its end. Confirm whether the obligation's "
                                f"conditions were met ({loan.obligation_conditions}) — the purchase starts "
                                "only when both clubs say they were"
                            ),
                        )
                        loan.obligation_prompted_at = now
            continue
        if loan.obligation_to_buy and loan.option_to_buy is not None:
            if loan.conversion_deal_id is None:
                player = (
                    await db.execute(select(Player).where(Player.id == loan.player_id))
                ).scalar_one_or_none()
                if player is not None:
                    await _start_conversion(db, loan, player=player)
                    converted += 1
            continue
        await end_loan(db, loan, reason=LoanEndReason.EXPIRED)
        returned += 1

    soon_cutoff = today + timedelta(days=LOAN_ENDING_SOON_DAYS)
    soon = (
        await db.execute(
            select(PlayerLoan).where(
                PlayerLoan.status == LoanStatus.ACTIVE,
                PlayerLoan.end_date > today,
                PlayerLoan.end_date <= soon_cutoff,
                # Once only, marked on the loan itself. Inferring this from the
                # notifications table meant comparing two independently-defaulted
                # timestamps, which under SQLite is a datetime-vs-string compare
                # that never matches — so the job re-warned every single day.
                PlayerLoan.ending_soon_notified_at.is_(None),
            )
        )
    ).scalars().all()
    for loan in soon:
        player = (
            await db.execute(select(Player).where(Player.id == loan.player_id))
        ).scalar_one_or_none()
        if player is None:
            continue
        await _notify_both_clubs(
            db, loan,
            type=NotificationType.LOAN_ENDING_SOON,
            message=f"{player.name}'s loan ends {loan.end_date:%d %b %Y}",
        )
        loan.ending_soon_notified_at = now
        warned += 1

    return {"returned": returned, "ending_soon_warned": warned, "converted": converted}
