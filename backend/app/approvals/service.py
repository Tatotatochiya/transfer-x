"""Spending-authority approvals — capture, decide, execute (Phase 5 / D7).

Capture happens inside the four money-committing actions after their request
validation; execution replays the stored payload through the *same* service
calls, so budget and the offer's state are all re-validated
fresh. A stale approval fails soft into APPROVED_FAILED with a reason — never
a 500, never a partial execution.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.models import ApprovalActionType, ApprovalStatus, PendingApproval
from app.auth.models import User
from app.clubs.models import Club
from app.notifications.models import NotificationType

logger = logging.getLogger(__name__)

APPROVAL_TTL_HOURS = 24


# ── Capture ───────────────────────────────────────────────────────────────────


async def approval_required(
    db: AsyncSession, *, current_user: User, club: Club, amount: Decimal | None
) -> bool:
    """The escalation rule on its own, read-only: a MANAGER-role caller, a club
    threshold set, and `amount` (None counts as zero) at or above it. Owners,
    sporting directors and superusers are never escalated. `maybe_capture`
    decides with this, and Lite's money panel previews with it, so the two
    cannot disagree."""
    if current_user.is_superuser:
        return False
    from app.clubs import service as clubs_service
    from app.clubs.models import ClubFinance

    role = await clubs_service.get_club_membership_role(db, uuid.UUID(str(current_user.id)))
    if role != "MANAGER":
        return False
    threshold = (await db.execute(
        select(ClubFinance.approval_threshold).where(ClubFinance.club_id == uuid.UUID(str(club.id)))
    )).scalar_one_or_none()
    amount = amount if amount is not None else Decimal("0")
    return threshold is not None and Decimal(amount) >= threshold


async def maybe_capture(
    db: AsyncSession,
    *,
    current_user: User,
    club: Club,
    action_type: ApprovalActionType,
    amount: Decimal | None,
    payload: dict,
    summary: str | None = None,
) -> PendingApproval | None:
    """Capture the action as a pending approval if it must be escalated,
    else return None (caller executes normally).

    Escalates only when: the caller is MANAGER-role staff (owner and
    SPORTING_DIRECTOR are exempt — D7), the club has a threshold set, and
    amount ≥ threshold. Superusers are never escalated (bypass-first).

    `amount` may be None: an offer with no transfer fee is legitimate (free
    transfer, loan, swap) and is treated as zero, which is what it is in
    threshold terms — there is no fee to approve. Coerced here rather than at
    each call site so a nullable amount can never reach `Decimal(None)`.
    """
    if not await approval_required(db, current_user=current_user, club=club, amount=amount):
        return None
    amount = amount if amount is not None else Decimal("0")

    approval = PendingApproval(
        club_id=uuid.UUID(str(club.id)),
        action_type=action_type,
        payload_json=payload,
        amount=Decimal(str(amount)),
        requested_by_user_id=uuid.UUID(str(current_user.id)),
        status=ApprovalStatus.PENDING,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=APPROVAL_TTL_HOURS),
        summary=summary,
    )
    db.add(approval)
    await db.flush()
    await _notify_approvers(db, approval, club)
    return approval


async def _notify_approvers(db: AsyncSession, approval: PendingApproval, club: Club) -> None:
    """Approval requests reach everyone who can decide them: the owner and
    every staff role holding APPROVE_ACTIONS in the capability matrix
    (SPORTING_DIRECTOR, and FINANCE since D5; TX-11). Not the requester."""
    from app.clubs.capabilities import ROLE_CAPABILITIES, Capability
    from app.clubs.models import ClubStaff, StaffRole
    from app.notifications.service import create_notification

    approver_roles = [r for r in StaffRole if Capability.APPROVE_ACTIONS in ROLE_CAPABILITIES.get(r.value, frozenset())]
    recipient_ids = [club.user_id]
    staff_result = await db.execute(
        select(ClubStaff.user_id).where(
            ClubStaff.club_id == uuid.UUID(str(club.id)),
            ClubStaff.role.in_(approver_roles),
        )
    )
    recipient_ids += [uuid.UUID(str(uid)) for uid in staff_result.scalars()]
    requested_by = uuid.UUID(str(approval.requested_by_user_id)) if approval.requested_by_user_id else None
    recipient_ids = list(dict.fromkeys(uid for uid in recipient_ids if uid != requested_by))
    from app.notifications import copy as push_copy

    push = await push_copy.approval_requested(db, approval, club)
    from app.auth.models import User

    requester = await db.get(User, approval.requested_by_user_id) if approval.requested_by_user_id else None
    for uid in recipient_ids:
        await create_notification(
            db,
            recipient_user_id=uid,
            type=NotificationType.APPROVAL_REQUESTED,
            message=f"Approval needed: {approval.summary or approval.action_type.value} (£{approval.amount:,.0f})"
            + (f" · asked by {requester.full_name}" if requester is not None and requester.full_name else ""),
            # This approval: a phone opens its decision sheet (Lite).
            link=f"/club/approvals?id={approval.id}",
            **push,
        )


async def _notify_requester(
    db: AsyncSession, approval: PendingApproval, message: str
) -> None:
    from app.notifications.service import create_notification

    await create_notification(
        db,
        recipient_user_id=uuid.UUID(str(approval.requested_by_user_id)),
        type=NotificationType.APPROVAL_DECIDED,
        message=message,
        link="/club/approvals",
    )


# ── Queries ───────────────────────────────────────────────────────────────────


async def get_approval(
    db: AsyncSession, approval_id: uuid.UUID, club_id: uuid.UUID
) -> PendingApproval | None:
    result = await db.execute(
        select(PendingApproval).where(
            PendingApproval.id == uuid.UUID(str(approval_id)),
            PendingApproval.club_id == uuid.UUID(str(club_id)),
        )
    )
    return result.scalar_one_or_none()


async def list_approvals(
    db: AsyncSession,
    club_id: uuid.UUID,
    *,
    status: ApprovalStatus | None = None,
    requested_by_user_id: uuid.UUID | None = None,
) -> list[PendingApproval]:
    q = select(PendingApproval).where(PendingApproval.club_id == uuid.UUID(str(club_id)))
    if status is not None:
        q = q.where(PendingApproval.status == status)
    if requested_by_user_id is not None:
        q = q.where(PendingApproval.requested_by_user_id == uuid.UUID(str(requested_by_user_id)))
    result = await db.execute(q.order_by(PendingApproval.created_at.desc()))
    return list(result.scalars())


def _require_pending(approval: PendingApproval) -> None:
    """The status machine is one-way — any second transition is a conflict."""
    if approval.status != ApprovalStatus.PENDING:
        raise PermissionError(f"Approval already {approval.status.value}")


# ── Decisions ─────────────────────────────────────────────────────────────────


async def reject_approval(
    db: AsyncSession, approval: PendingApproval, decided_by: User, reason: str | None
) -> PendingApproval:
    _require_pending(approval)
    approval.status = ApprovalStatus.REJECTED
    approval.decided_by_user_id = uuid.UUID(str(decided_by.id))
    approval.decided_at = datetime.now(timezone.utc)
    approval.failure_reason = reason
    await db.flush()
    await _notify_requester(
        db, approval,
        f"Your {approval.action_type.value.replace('_', ' ').lower()} (£{approval.amount:,.0f}) was rejected"
        + (f": {reason}" if reason else ""),
    )
    return approval


async def cancel_approval(db: AsyncSession, approval: PendingApproval, actor: User) -> PendingApproval:
    """Requester withdraws their own pending request."""
    if uuid.UUID(str(approval.requested_by_user_id)) != uuid.UUID(str(actor.id)):
        raise PermissionError("Only the requester can cancel their own approval request")
    _require_pending(approval)
    approval.status = ApprovalStatus.CANCELLED
    approval.decided_at = datetime.now(timezone.utc)
    await db.flush()
    return approval


async def approve_and_execute(
    db: AsyncSession, approval: PendingApproval, decided_by: User
) -> PendingApproval:
    """Execute the captured action with everything re-validated fresh (D7).

    Success → APPROVED_EXECUTED; any domain failure (offer no longer open,
    budget insufficient, window shut, entity deleted) → APPROVED_FAILED with
    the reason recorded and both parties notified. A request past its
    `expires_at` → EXPIRED, whether or not the job has got to it (review
    B-05). Never raises for domain failures; raises PermissionError only for
    status-machine violations.
    """
    # Lock the approval row so two approvers cannot execute the same approval
    # concurrently, and wrap replay in a savepoint so a mid-execution domain
    # failure rolls back partial mutations before recording APPROVED_FAILED.
    await db.refresh(approval, attribute_names=["status", "decided_at"], with_for_update=True)
    _require_pending(approval)
    if _is_past_expiry(approval):
        await _expire(db, approval)
        return approval
    approval.decided_by_user_id = uuid.UUID(str(decided_by.id))
    approval.decided_at = datetime.now(timezone.utc)

    try:
        async with db.begin_nested():
            await _execute(db, approval)
    except (ValueError, PermissionError) as exc:
        approval.status = ApprovalStatus.APPROVED_FAILED
        approval.failure_reason = str(exc)
        await db.flush()
        await _notify_requester(
            db, approval,
            f"Approved, but execution failed: {exc}",
        )
        from app.notifications.service import create_notification
        await create_notification(
            db,
            recipient_user_id=uuid.UUID(str(decided_by.id)),
            type=NotificationType.APPROVAL_DECIDED,
            message=f"Execution failed after your approval: {exc}",
            link="/club/approvals",
        )
        return approval

    approval.status = ApprovalStatus.APPROVED_EXECUTED
    await db.flush()
    await _notify_requester(
        db, approval,
        f"Your {approval.action_type.value.replace('_', ' ').lower()} (£{approval.amount:,.0f}) was approved and executed",
    )
    return approval


async def _execute(db: AsyncSession, approval: PendingApproval) -> None:
    """Replay the stored payload through the same service calls the direct
    path uses — their validations (and only theirs) decide success."""
    payload = approval.payload_json or {}
    club_id = uuid.UUID(str(approval.club_id))

    if approval.action_type in (ApprovalActionType.PLACE_BID, ApprovalActionType.ACCEPT_BID):
        # Auctions are retired (ADR 0011); migration 0109 cancelled the
        # pending ones, and this covers any that slipped through.
        raise ValueError("Auctions are no longer offered, so this bid can't go ahead")

    if approval.action_type == ApprovalActionType.CREATE_OFFER:
        from app.notifications.service import notify_club
        from app.offers import service as offers_service

        # Router-level guards, re-checked fresh (D7).
        player_id = uuid.UUID(payload["player_id"])
        existing = await offers_service.get_active_offer_for_buyer(db, player_id, club_id)
        if existing:
            raise ValueError("The club already has an active offer for this player")
        from app.deals import service as deals_service
        if await deals_service.blocking_deal_for_player(db, player_id) is not None:
            raise ValueError("This player already has a transfer deal in progress")

        from app.deals.models import DealType

        def _dec(key: str) -> Decimal | None:
            # Payloads captured before this was fixed stored a missing fee as
            # the string "None", which Decimal() cannot parse.
            value = payload.get(key)
            return Decimal(value) if value not in (None, "None") else None

        def _day(key: str):
            value = payload.get(key)
            return datetime.fromisoformat(value).date() if value else None

        offer = await offers_service.create_offer(
            db,
            player_id=player_id,
            from_club_id=club_id,
            to_club_id=uuid.UUID(payload["to_club_id"]) if payload.get("to_club_id") else None,
            sale_id=uuid.UUID(payload["sale_id"]) if payload.get("sale_id") else None,
            fee_amount=_dec("fee_amount"),
            # Offers never name a wage now; an approval saved before that
            # rule could still hold one, which is dropped rather than refused.
            wage_weekly=None,
            contract_years=payload.get("contract_years"),
            contract_end_date=_day("contract_end_date"),
            add_ons=payload.get("add_ons"),
            expires_at=datetime.fromisoformat(payload["expires_at"])
            if payload.get("expires_at") else None,
            is_anonymous=payload.get("is_anonymous", False),
            deal_type=DealType(payload.get("deal_type", DealType.PERMANENT.value)),
            loan_start=_day("loan_start"),
            loan_end=_day("loan_end"),
            loan_fee=_dec("loan_fee"),
            wage_split_pct=_dec("wage_split_pct"),
            option_to_buy=_dec("option_to_buy"),
            obligation_to_buy=payload.get("obligation_to_buy", False),
            recall_allowed=payload.get("recall_allowed", False),
            no_fee_reason=payload.get("no_fee_reason"),
            obligation_conditions=payload.get("obligation_conditions"),
            instalments=payload.get("instalments") or [],
            clauses=payload.get("clauses") or [],
            sell_on_pct=_dec("sell_on_pct"),
            actor_user_id=approval.requested_by_user_id,
        )
        if offer.to_club_id:
            from app.notifications import copy as push_copy

            await notify_club(
                db,
                uuid.UUID(str(offer.to_club_id)),
                type=NotificationType.OFFER_RECEIVED,
                message="You have received a new offer",
                link=f"/offers/{offer.id}",
                related_player_id=offer.player_id,
                **await push_copy.offer_received(db, offer),
            )

    elif approval.action_type == ApprovalActionType.ACCEPT_OFFER:
        from app.notifications.service import notify_club
        from app.offers import service as offers_service

        offer = await offers_service.get_offer_by_id(db, uuid.UUID(payload["offer_id"]))
        if offer is None:
            raise ValueError("The offer no longer exists")
        await offers_service.accept_offer(db, offer, actor_club_id=club_id)
        other_club_id = offer.to_club_id if str(club_id) == str(offer.from_club_id) else offer.from_club_id
        if other_club_id:
            await notify_club(
                db,
                uuid.UUID(str(other_club_id)),
                type=NotificationType.OFFER_ACCEPTED,
                message="Your offer has been accepted",
                link=f"/offers/{offer.id}",
                related_player_id=offer.player_id,
            )

    elif approval.action_type == ApprovalActionType.COUNTER_OFFER:
        from app.notifications import copy as push_copy
        from app.notifications.service import notify_club
        from app.offers import service as offers_service

        offer = await offers_service.get_offer_by_id(db, uuid.UUID(payload["offer_id"]))
        if offer is None:
            raise ValueError("The offer no longer exists")
        previous = push_copy.offer_amount(offer)[0]
        before = await offers_service.competition_positions(db, offer.player_id)

        def _dec(key: str) -> Decimal | None:
            v = payload.get(key)
            return Decimal(v) if v not in (None, "None") else None

        def _day(key: str):
            v = payload.get(key)
            return datetime.fromisoformat(v).date() if v else None

        await offers_service.counter_offer(
            db,
            offer,
            actor_club_id=club_id,
            fee_amount=_dec("fee_amount"),
            # Offers never name a wage now; an approval saved before that
            # rule could still hold one, which is dropped rather than refused.
            wage_weekly=None,
            contract_years=payload.get("contract_years"),
            contract_end_date=_day("contract_end_date"),
            add_ons=payload.get("add_ons"),
            expires_at=datetime.fromisoformat(payload["expires_at"]) if payload.get("expires_at") else None,
            loan_start=_day("loan_start"),
            loan_end=_day("loan_end"),
            loan_fee=_dec("loan_fee"),
            wage_split_pct=_dec("wage_split_pct"),
            option_to_buy=_dec("option_to_buy"),
            obligation_to_buy=payload.get("obligation_to_buy"),
            recall_allowed=payload.get("recall_allowed"),
            obligation_conditions=payload.get("obligation_conditions"),
            remove_option_to_buy=bool(payload.get("remove_option_to_buy")),
            instalments=payload.get("instalments"),
            clauses=payload.get("clauses"),
            sell_on_pct=_dec("sell_on_pct"),
            remove_sell_on=bool(payload.get("remove_sell_on")),
        )
        if str(club_id) == str(offer.from_club_id):
            await db.flush()
            await offers_service.notify_competition(db, offer.player_id, before, actor_club_id=club_id)
        other_club_id = offer.to_club_id if str(club_id) == str(offer.from_club_id) else offer.from_club_id
        if other_club_id:
            await notify_club(
                db,
                uuid.UUID(str(other_club_id)),
                type=NotificationType.OFFER_COUNTERED,
                message=await push_copy.countered_message(db, offer, recipient_club_id=other_club_id),
                link=f"/offers/{offer.id}",
                related_player_id=offer.player_id,
                **await push_copy.offer_countered(db, offer, recipient_club_id=other_club_id, previous=previous),
            )

    elif approval.action_type == ApprovalActionType.IMPROVE_OFFER:
        from app.notifications import copy as push_copy
        from app.notifications.service import notify_club
        from app.offers import service as offers_service

        offer = await offers_service.get_offer_by_id(db, uuid.UUID(payload["offer_id"]))
        if offer is None:
            raise ValueError("The offer no longer exists")
        previous = push_copy.offer_amount(offer)[0]
        before = await offers_service.competition_positions(db, offer.player_id)

        def _dec(key: str) -> Decimal | None:
            v = payload.get(key)
            return Decimal(v) if v not in (None, "None") else None

        await offers_service.improve_own_offer(
            db,
            offer,
            actor_club_id=club_id,
            fee_amount=_dec("fee_amount"),
            # Offers never name a wage now; an approval saved before that
            # rule could still hold one, which is dropped rather than refused.
            wage_weekly=None,
            add_ons=payload.get("add_ons"),
            loan_fee=_dec("loan_fee"),
        )
        await db.flush()
        await offers_service.notify_competition(db, offer.player_id, before, actor_club_id=club_id)
        if offer.to_club_id:
            await notify_club(
                db,
                uuid.UUID(str(offer.to_club_id)),
                type=NotificationType.OFFER_COUNTERED,
                message=await push_copy.countered_message(db, offer, recipient_club_id=offer.to_club_id, raised=True),
                link=f"/offers/{offer.id}",
                related_player_id=offer.player_id,
                **await push_copy.offer_countered(
                    db, offer, recipient_club_id=offer.to_club_id, previous=previous, raised=True,
                ),
            )

    elif approval.action_type == ApprovalActionType.TRIGGER_RELEASE_CLAUSE:
        from app.deals import service as deals_service
        from app.players import service as players_service

        player_id = uuid.UUID(payload["player_id"])
        player = await players_service.get_player_by_id(db, player_id)
        if player is None:
            raise ValueError("Player no longer exists")
        if await deals_service.blocking_deal_for_player(db, player_id) is not None:
            raise ValueError("This player already has a transfer deal in progress")
        await players_service.trigger_release_clause(db, player, buyer_club_id=club_id)

    elif approval.action_type == ApprovalActionType.EXERCISE_OPTION:
        from app.loans import service as loans_service
        from app.loans.models import PlayerLoan

        loan = (
            await db.execute(
                select(PlayerLoan).where(PlayerLoan.id == uuid.UUID(payload["loan_id"]))
            )
        ).scalar_one_or_none()
        if loan is None:
            raise ValueError("The loan no longer exists")
        # Re-validated fresh (D7): the loan may have ended, been recalled or
        # already converted while the approval was pending.
        try:
            await loans_service.exercise_option(db, loan, actor_club_id=club_id)
        except PermissionError as exc:
            raise ValueError(str(exc)) from exc

    else:  # pragma: no cover — enum is exhaustive
        raise ValueError(f"Unknown approval action type {approval.action_type}")


# ── Expiry job ────────────────────────────────────────────────────────────────


def _is_past_expiry(approval: PendingApproval) -> bool:
    expires = approval.expires_at
    if expires.tzinfo is None:  # SQLite drops tzinfo
        expires = expires.replace(tzinfo=timezone.utc)
    return expires <= datetime.now(timezone.utc)


async def _expire(db: AsyncSession, approval: PendingApproval) -> None:
    approval.status = ApprovalStatus.EXPIRED
    approval.decided_at = datetime.now(timezone.utc)
    await db.flush()
    await _notify_requester(
        db, approval,
        f"Your {approval.action_type.value.replace('_', ' ').lower()} "
        f"(£{approval.amount:,.0f}) expired without a decision",
    )


async def expire_stale_approvals(db: AsyncSession) -> int:
    """Hourly job: PENDING approvals past their expires_at → EXPIRED, requester notified."""
    result = await db.execute(
        select(PendingApproval).where(PendingApproval.status == ApprovalStatus.PENDING)
    )
    count = 0
    for approval in result.scalars():
        if _is_past_expiry(approval):
            await _expire(db, approval)
            count += 1
    return count
