"""M4 — Deal lifecycle endpoints."""

import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import service as audit_service
from app.auth.models import User
from app.clubs import service as clubs_service
from app.common.schemas import Paginated
from app.database import get_db
from app.deals import room_service, service
from app.deals.models import ClauseStatus, DealStage, DealStatus, DealType
from app.deals.schemas import (
    DealCancellationAnswer,
    DealCancellationRequest,
    DealCollapseRequest,
    AgentNegotiationResponse,
    CommissionCounterRequest,
    ClubTransferStat,
    CompletedStats,
    CreateClauseRequest,
    CreateInstalmentsRequest,
    DealClauseResponse,
    DealInstalmentResponse,
    DealNoteRequest,
    DealNoteResponse,
    DealResponse,
    MedicalCheckResponse,
    NegotiationRespondRequest,
    PlayerConsentRequest,
    OngoingStats,
    PersonalTermsResponse,
    PositionBreakdown,
    SetFeeVisibilityRequest,
    SetPersonalTermsRequest,
    TermProposalResponse,
    TermsRespondRequest,
    TransferActivityItem,
    TransferAnalytics,
    UpdateClauseStatusRequest,
    UpdateDealRequest,
    UpdateNegotiationTermsRequest,
    UpsertMedicalCheckRequest,
)
from app.clubs.capabilities import (
    Capability,
    ensure_any_club_capability,
    ensure_club_capability,
    require_any_club_capability,
    require_club_capability,
)
from app.deps import get_current_user
from app.notifications import service as notif_service
from app.notifications.models import NotificationType
from app.players import service as players_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["deals"])

# TRA-151: deal lifecycle writes — MANAGER and above; SCOUT/READONLY get 403.
# Mixed-caller endpoints (advance, personal terms) check inside their club branch.
_deal_write = require_club_capability(Capability.DEAL_WRITE)
_deal_or_finance_write = require_any_club_capability(Capability.DEAL_WRITE, Capability.FINANCE_WRITE)


async def _get_club_or_403(db: AsyncSession, user: User):
    # TRA-146: owner-or-staff — staff act for their club here; write endpoints
    # are role-gated by DEAL_WRITE, so this resolver widening grants no writes
    # to SCOUT/READONLY (the D4 sequencing invariant).
    club = await clubs_service.get_club_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    return club


async def _notify_deal_parties(db: AsyncSession, deal_id: uuid.UUID) -> None:
    """Push DEAL_UPDATED to everyone on the deal (deals/live.py)."""
    from app.deals.live import deal_updated

    await deal_updated(db, deal_id)


async def _db_notify_deal_parties(
    db: AsyncSession,
    deal,
    *,
    ntype: NotificationType,
    message: str,
) -> None:
    """Create DB notifications for both parties of a deal, role-routed per club
    (TRA-152). Must be called before commit."""
    player_id = deal.player_id
    deal_link = f"/deals/{deal.id}"
    for club_id in [deal.buyer_club_id, deal.seller_club_id]:
        if club_id is None:
            continue
        await notif_service.notify_club(
            db,
            uuid.UUID(str(club_id)),
            type=ntype,
            message=message,
            link=deal_link,
            related_player_id=player_id,
        )


async def _notify_personal_terms_sent(
    db: AsyncSession, deal, pt, *, consent_was_reset: bool = False
) -> None:
    """TRA-76: notify the player and mandated agent that personal terms are ready for review.

    Item 9: editing terms silently reset a player's prior AGREED consent back to
    PENDING with no indication anything changed. When consent_was_reset is True,
    say so explicitly instead of sending the generic first-proposal message.
    """
    from app.auth.models import AgentProfile, PlayerProfile

    pp_result = await db.execute(select(PlayerProfile).where(PlayerProfile.player_id == deal.player_id))
    player_profile = pp_result.scalar_one_or_none()
    if player_profile is not None:
        message = (
            "The proposed terms have changed, which resets your previous agreement — "
            "please review and respond again"
            if consent_was_reset
            else "Personal terms have been proposed for your transfer — review and respond"
        )
        await notif_service.create_notification(
            db,
            recipient_user_id=player_profile.user_id,
            type=NotificationType.DEAL_PERSONAL_TERMS_SENT,
            message=message,
            link="/player/profile",
            related_player_id=deal.player_id,
        )

    if pt.agent_id is not None:
        agent_result = await db.execute(select(AgentProfile).where(AgentProfile.id == pt.agent_id))
        agent = agent_result.scalar_one_or_none()
        if agent is not None:
            await notif_service.create_notification(
                db,
                recipient_user_id=agent.user_id,
                type=NotificationType.DEAL_PERSONAL_TERMS_SENT,
                message="Personal terms saved — awaiting player consent",
                link=f"/deals/{deal.id}",
                related_player_id=deal.player_id,
            )


async def _get_deal_or_404(db: AsyncSession, deal_id: uuid.UUID):
    deal = await service.get_deal_by_id(db, deal_id)
    if deal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deal not found")
    return deal


def _is_seller_only(deal, viewer_club_id: uuid.UUID | None) -> bool:
    return (
        viewer_club_id is not None
        and deal.seller_club_id is not None
        and viewer_club_id == deal.seller_club_id
        and viewer_club_id != deal.buyer_club_id
    )


async def _viewer_club_id(db: AsyncSession, current_user) -> uuid.UUID | None:
    if current_user is None or current_user.is_superuser:
        return None
    club = await clubs_service.get_club_for_user(db, current_user.id)
    return club.id if club else None


async def _can_read_medical_notes(db: AsyncSession, deal, current_user) -> bool:
    """Medical notes are health data (TX-04). The buying club runs the
    medical: its members who run the deal (OWNER, SPORTING_DIRECTOR, MANAGER:
    the DEAL_WRITE roles) read the notes, as do the player and staff. The
    selling club, agents, and scouts, finance and read-only staff see the
    status only. Callers have already checked the user is a participant."""
    from app.auth.models import UserType
    from app.clubs.capabilities import ROLE_CAPABILITIES, Capability

    if current_user is None:
        return False
    if current_user.is_superuser or current_user.user_type == UserType.PLAYER:
        return True
    if current_user.user_type != UserType.CLUB:
        return False
    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None or club.id != deal.buyer_club_id:
        return False
    role = await clubs_service.get_club_membership_role(db, current_user.id)
    return role is not None and Capability.DEAL_WRITE in ROLE_CAPABILITIES.get(role, frozenset())


_MEDICAL_VIEW_EVERY = timedelta(hours=1)


async def _record_medical_notes_view(db: AsyncSession, deal, current_user) -> None:
    """Health data: who read a deal's medical notes is kept in the audit log
    (TX-04 follow-up). Once an hour per person and deal, as the deal page
    reloads itself often. A failure never stops the page."""
    from app.audit.models import AuditEvent

    try:
        since = datetime.now(timezone.utc) - _MEDICAL_VIEW_EVERY
        seen = (await db.execute(select(AuditEvent.id).where(
            AuditEvent.entity_type == "deal", AuditEvent.entity_id == deal.id,
            AuditEvent.action == "MEDICAL_NOTES_VIEWED", AuditEvent.actor_user_id == current_user.id,
            AuditEvent.created_at >= since,
        ).limit(1))).first()
        if seen is None:
            await audit_service.emit(
                db, entity_type="deal", entity_id=deal.id, action="MEDICAL_NOTES_VIEWED",
                actor_user_id=current_user.id, description="Read the medical notes",
            )
            await db.commit()
    except Exception:
        logger.exception("Could not record a medical notes view on deal %s", deal.id)
        await db.rollback()


def _medical_response(mc, *, notes: bool) -> MedicalCheckResponse | None:
    if mc is None:
        return None
    out = MedicalCheckResponse.model_validate(mc)
    if not notes:
        out.notes = None
    return out


async def _build_deal_response(
    db: AsyncSession,
    deal,
    *,
    caller_user_type: str | None = None,
    viewer_club_id: uuid.UUID | None = None,
    current_user=None,
) -> DealResponse:
    """TRA-137: field-scoped like `_build_neg_response` — commission terms (what
    the buying club pays the agent) are hidden from the player and from the
    selling club, matching `term_proposals`. Personal terms (D2, TX-02) are
    the buying club's and the player's business: the selling club sees that
    they exist and where they stand, not the wage, bonus or length. Pass
    `current_user` (or `viewer_club_id`) so the right fields are hidden.
    Everything else here is already gated to real participants by the caller.
    """
    if current_user is not None:
        caller_user_type = caller_user_type or current_user.user_type.value
        if viewer_club_id is None:
            viewer_club_id = await _viewer_club_id(db, current_user)
    is_player = caller_user_type == "PLAYER"
    is_seller_only = _is_seller_only(deal, viewer_club_id)
    hide_commission = is_player or is_seller_only
    hide_terms = is_seller_only
    # On a loan the wage and its split are a term between the clubs.
    hide_wage = hide_terms and deal.deal_type != DealType.LOAN
    personal_terms = None
    if deal.personal_terms is not None:
        personal_terms = await _build_personal_terms_response(db, deal.personal_terms, deal, redact=hide_terms)
    collapse_reason, collapsed_by = await service.collapse_details(db, deal)
    return DealResponse(
        id=deal.id,
        sale_id=deal.sale_id,
        bid_id=deal.bid_id,
        offer_id=deal.offer_id,
        buyer_club_id=deal.buyer_club_id,
        seller_club_id=deal.seller_club_id,
        player_id=deal.player_id,
        agreed_fee=deal.agreed_fee,
        agreed_wage_weekly=None if hide_wage else deal.agreed_wage_weekly,
        status=deal.status,
        stage=deal.stage,
        deal_type=deal.deal_type,
        is_release_clause=bool(deal.is_release_clause),
        effective_date=deal.effective_date,
        fee_undisclosed=bool(deal.fee_undisclosed),
        loan_start=deal.loan_start,
        loan_end=deal.loan_end,
        loan_fee=deal.loan_fee,
        wage_split_pct=deal.wage_split_pct,
        recall_allowed=deal.recall_allowed,
        option_to_buy=deal.option_to_buy,
        obligation_to_buy=deal.obligation_to_buy,
        obligation_conditions=deal.obligation_conditions,
        signing_bonus=None if hide_terms else deal.signing_bonus,
        contract_length_years=None if hide_terms else deal.contract_length_years,
        contract_end_date=None if hide_terms else deal.contract_end_date,
        agreement_signed_by_buyer_at=deal.agreement_signed_by_buyer_at,
        agreement_signed_by_seller_at=deal.agreement_signed_by_seller_at,
        registration_submitted_at=deal.registration_submitted_at,
        paperwork=service.paperwork_steps(deal),
        sell_on_pct=deal.sell_on_pct,
        clauses=deal.clauses,
        instalments=deal.instalments,
        agent_commission_pct=None if hide_commission else deal.agent_commission_pct,
        agent_commission_amount=None if hide_commission else deal.agent_commission_amount,
        commission_payer=None if hide_commission else deal.commission_payer,
        commission_agent_id=None if hide_commission else deal.commission_agent_id,
        personal_terms=personal_terms,
        medical_check=_medical_response(deal.medical_check, notes=bool(
            deal.medical_check is not None and deal.medical_check.notes
            and await _can_read_medical_notes(db, deal, current_user))),
        notes=deal.notes,
        completed_at=deal.completed_at,
        created_at=deal.created_at,
        updated_at=deal.updated_at,
        is_auction_deal=deal.is_auction_deal,
        buyer_club=deal.buyer_club,
        seller_club=deal.seller_club,
        player=deal.player,
        agent=await service.deal_agent(db, deal),
        deal_notes=deal.deal_notes,
        sla_deadline=deal.sla_deadline,
        sla_escalated_at=deal.sla_escalated_at,
        expires_at=deal.expires_at,
        whose_move=service.compute_deal_whose_move(
            deal, viewer_club_id, held=bool(await service.completion_holds(db, [deal]))),
        collapse_reason=collapse_reason,
        collapsed_by_club_id=collapsed_by,
        # TX-17: between the two clubs (and staff); not shown to the player or agent.
        **({
            "cancellation_requested_by_club_id": deal.cancellation_requested_by_club_id,
            "cancellation_reason": deal.cancellation_reason,
            "cancellation_requested_at": deal.cancellation_requested_at,
        } if (viewer_club_id is not None and viewer_club_id in (deal.buyer_club_id, deal.seller_club_id))
            or getattr(current_user, "is_superuser", False) else {}),
    )


# ── Members-only transfer feed & analytics (D1) ───────────────────────────────


def _to_transfer_activity_item(deal) -> TransferActivityItem:
    item = TransferActivityItem.model_validate(deal)
    if deal.fee_undisclosed:
        item.agreed_fee = None
        item.fee_undisclosed = True
    return item


@router.get("/transfers/analytics", response_model=TransferAnalytics)
async def get_transfer_analytics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """D1: members-only transfer analytics; undisclosed fees are excluded from fee totals."""
    data = await service.get_transfer_analytics(db)

    def _to_item(deal) -> TransferActivityItem | None:
        if deal is None:
            return None
        return _to_transfer_activity_item(deal)

    def _to_club_stat(raw) -> ClubTransferStat | None:
        if raw is None:
            return None
        from app.deals.schemas import ClubSummary
        return ClubTransferStat(
            club=ClubSummary.model_validate(raw["club"]),
            count=raw["count"],
            total_spend=raw["total_spend"],
        )

    c = data["completed"]
    o = data["ongoing"]
    return TransferAnalytics(
        completed=CompletedStats(
            total_count=c["total_count"],
            total_spend=c["total_spend"],
            avg_fee=c["avg_fee"],
            highest_fee_deal=_to_item(c["highest_fee_deal"]),
            top_transfers=[_to_transfer_activity_item(d) for d in c["top_transfers"]],
            most_active_buyer=_to_club_stat(c["most_active_buyer"]),
            most_active_seller=_to_club_stat(c["most_active_seller"]),
            by_position=[PositionBreakdown(**p) for p in c["by_position"]],
            by_deal_type=c.get("by_deal_type", {}),
            auction_count=c["auction_count"],
            offer_count=c["offer_count"],
            recent_30d_count=c["recent_30d_count"],
            recent_30d_spend=c["recent_30d_spend"],
        ),
        ongoing=OngoingStats(
            total_count=o["total_count"],
            by_stage=o["by_stage"],
            total_committed_fees=o["total_committed_fees"],
        ),
    )


@router.get("/transfers", response_model=Paginated[TransferActivityItem])
async def list_transfers(
    page: int = 1,
    page_size: int = 30,
    position: str | None = None,
    deal_type: DealType | None = None,
    is_auction: bool | None = None,
    club_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """D1: members-only feed of completed transfers (undisclosed fees masked as null)."""
    deals, total = await service.list_transfer_activity(
        db, page=page, page_size=page_size,
        position=position, deal_type=deal_type, is_auction=is_auction, club_id=club_id,
    )
    items = [_to_transfer_activity_item(d) for d in deals]
    return Paginated(items=items, total=total, page=page, page_size=page_size)


# ── List + detail ─────────────────────────────────────────────────────────────


@router.get("/deals", response_model=Paginated[DealResponse])
async def list_deals(
    deal_status: DealStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 30,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    club = await _get_club_or_403(db, current_user)
    deals, total = await service.list_deals(
        db, club_id=club.id, status=deal_status, date_from=date_from, date_to=date_to,
        page=page, page_size=page_size,
    )
    return Paginated(
        items=[await _build_deal_response(db, d, viewer_club_id=club.id, current_user=current_user) for d in deals],
        total=total, page=page, page_size=page_size,
    )


@router.get("/deals/{deal_id}", response_model=DealResponse)
async def get_deal(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """TRA-137: any legitimate participant (buyer/seller club, mandated agent,
    the player, staff) can load the deal — not just clubs."""
    deal = await _get_deal_or_404(db, deal_id)
    if not await room_service.is_deal_participant(db, deal, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    viewer = await clubs_service.get_club_for_user(db, current_user.id)
    resp = await _build_deal_response(
        db, deal, caller_user_type=current_user.user_type.value,
        viewer_club_id=viewer.id if viewer else None, current_user=current_user,
    )
    if resp.medical_check is not None and resp.medical_check.notes:
        await _record_medical_notes_view(db, deal, current_user)
    return resp


@router.get("/deals/{deal_id}/real-world")
async def deal_real_world(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """What completion waits on besides the deal's own steps. `hold`: API-
    Football has the player at another club, and TransferEx staff check his
    registration first; `note`: a loan elsewhere (nothing waits); `window`:
    the buying club's transfer window is closed, so it completes when the
    next opens (`window_opens_at`, and `window_country` when that window is one
    country's own). Same access as the deal."""
    from app.deals.models import DealStatus
    from app.players import real_world
    from app.transfer_window import service as window_service

    deal = await _get_deal_or_404(db, deal_id)
    if not await room_service.is_deal_participant(db, deal, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    if deal.status not in (DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION):
        return {"hold": None, "note": None, "window": None, "window_opens_at": None, "window_country": None}
    opening = await window_service.next_opening(db, deal)
    return {
        **await real_world.deal_notice(db, deal),
        "window": await window_service.completion_hold(db, deal),
        "window_opens_at": window_service._utc(opening.opens_at).isoformat() if opening else None,
        "window_country": opening.country if opening else None,
    }


# ── Stage advancement ─────────────────────────────────────────────────────────


@router.post("/deals/{deal_id}/advance", response_model=DealResponse)
async def advance_deal(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.auth.models import AgentProfile, UserType

    deal = await _get_deal_or_404(db, deal_id)

    actor_club_id: uuid.UUID | None = None
    is_mandated_agent = False
    if current_user.is_superuser:
        pass  # staff needs no club — is_staff already bypasses the party check below
    elif current_user.user_type == UserType.AGENT and deal.stage == DealStage.AGENT_NEGOTIATION:
        neg = await service.get_agent_negotiation(db, deal.id)
        if neg is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No negotiation found")
        profile_r = await db.execute(select(AgentProfile).where(AgentProfile.user_id == current_user.id))
        profile = profile_r.scalar_one_or_none()
        if profile is None or profile.id != neg.agent_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the mandated agent")
        is_mandated_agent = True
    else:
        club = await _get_club_or_403(db, current_user)
        # TRA-151: mixed-caller endpoint — capability checked in the club branch
        # only (agents are authorized by the mandate check above).
        await ensure_club_capability(db, current_user, Capability.DEAL_WRITE)
        actor_club_id = club.id

    try:
        await service.advance_deal(
            db, deal, actor_club_id=actor_club_id, is_staff=current_user.is_superuser,
            is_mandated_agent=is_mandated_agent, actor_user_id=current_user.id,
        )
        if deal.status == DealStatus.COMPLETED:
            player_name = deal.player.name if deal.player else "the player"
            await _db_notify_deal_parties(
                db, deal,
                ntype=NotificationType.DEAL_COMPLETED,
                message=f"Transfer of {player_name} completed",
            )
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    deal = await service.get_deal_by_id(db, deal_id)
    await _notify_deal_parties(db, deal_id)
    return await _build_deal_response(db, deal, current_user=current_user)


# ── Collapse ──────────────────────────────────────────────────────────────────


@router.post("/deals/{deal_id}/collapse", response_model=DealResponse)
async def collapse_deal(
    deal_id: uuid.UUID,
    body: DealCollapseRequest | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        await service.collapse_deal(
            db, deal, actor_club_id=club.id, is_staff=current_user.is_superuser,
            actor_user_id=current_user.id, reason=body.reason if body else None,
        )
        player_name = deal.player.name if deal.player else "the player"
        await _db_notify_deal_parties(
            db, deal,
            ntype=NotificationType.DEAL_COLLAPSED,
            message=f"Deal for {player_name} has collapsed",
        )
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    deal = await service.get_deal_by_id(db, deal_id)
    await _notify_deal_parties(db, deal_id)
    return await _build_deal_response(db, deal, current_user=current_user)


# ── Mutual cancellation (TX-17) ───────────────────────────────────────────────


async def _cancellation_step(db, current_user, deal_id, step) -> DealResponse:
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)
    try:
        collapsed = await step(club, deal)
        if collapsed:
            player_name = deal.player.name if deal.player else "the player"
            await _db_notify_deal_parties(
                db, deal, ntype=NotificationType.DEAL_COLLAPSED,
                message=f"Both clubs agreed to cancel the transfer of {player_name}",
            )
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    deal = await service.get_deal_by_id(db, deal_id)
    await _notify_deal_parties(db, deal_id)
    return await _build_deal_response(db, deal, current_user=current_user)


@router.post("/deals/{deal_id}/cancellation", response_model=DealResponse)
async def request_cancellation(
    deal_id: uuid.UUID,
    body: DealCancellationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """Ask the other club to cancel a confirmed transfer, with a reason."""
    async def step(club, deal):
        await service.request_cancellation(db, deal, actor_club_id=club.id, actor_user_id=current_user.id, reason=body.reason)
        return False
    return await _cancellation_step(db, current_user, deal_id, step)


@router.post("/deals/{deal_id}/cancellation/answer", response_model=DealResponse)
async def answer_cancellation(
    deal_id: uuid.UUID,
    body: DealCancellationAnswer,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """The other club agrees (the transfer is cancelled) or declines."""
    async def step(club, deal):
        await service.answer_cancellation(db, deal, actor_club_id=club.id, actor_user_id=current_user.id,
                                          agree=body.agree, note=body.note)
        return body.agree
    return await _cancellation_step(db, current_user, deal_id, step)


@router.delete("/deals/{deal_id}/cancellation", response_model=DealResponse)
async def withdraw_cancellation(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """Take back your own request."""
    async def step(club, deal):
        await service.withdraw_cancellation(db, deal, actor_club_id=club.id, actor_user_id=current_user.id)
        return False
    return await _cancellation_step(db, current_user, deal_id, step)


# ── Notes ─────────────────────────────────────────────────────────────────────


@router.post("/deals/{deal_id}/notes", response_model=DealNoteResponse, status_code=status.HTTP_201_CREATED)
async def add_note(
    deal_id: uuid.UUID,
    body: DealNoteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        note = await service.add_note(db, deal, author_club_id=club.id, body=body.body)
        await db.commit()
        await db.refresh(note)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealNoteResponse.model_validate(note)


# ── Staff endpoints ───────────────────────────────────────────────────────────


@router.post("/deals/{deal_id}/staff/complete", response_model=DealResponse)
async def staff_complete_deal(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff only")
    deal = await _get_deal_or_404(db, deal_id)

    try:
        await service.staff_complete(db, deal, actor_user_id=current_user.id)
        player_name = deal.player.name if deal.player else "the player"
        await _db_notify_deal_parties(
            db, deal,
            ntype=NotificationType.DEAL_COMPLETED,
            message=f"Transfer of {player_name} completed",
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    deal = await service.get_deal_by_id(db, deal_id)
    await _notify_deal_parties(db, deal_id)
    return await _build_deal_response(db, deal, current_user=current_user)


@router.post("/deals/{deal_id}/staff/collapse", response_model=DealResponse)
async def staff_collapse_deal(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff only")
    deal = await _get_deal_or_404(db, deal_id)

    try:
        await service.staff_collapse(db, deal, actor_user_id=current_user.id)
        player_name = deal.player.name if deal.player else "the player"
        await _db_notify_deal_parties(
            db, deal,
            ntype=NotificationType.DEAL_COLLAPSED,
            message=f"Deal for {player_name} has collapsed",
        )
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    deal = await service.get_deal_by_id(db, deal_id)
    await _notify_deal_parties(db, deal_id)
    return await _build_deal_response(db, deal, current_user=current_user)


# ── TRA-56: update deal terms (loan / sell-on) ────────────────────────────────


@router.patch("/deals/{deal_id}", response_model=DealResponse)
async def update_deal(
    deal_id: uuid.UUID,
    body: UpdateDealRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        updates = body.model_dump(exclude_unset=True)
        await service.update_deal(
            db, deal,
            actor_club_id=club.id,
            is_staff=current_user.is_superuser,
            updates=updates,
            actor_user_id=current_user.id,
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    deal = await service.get_deal_by_id(db, deal_id)
    return await _build_deal_response(db, deal, current_user=current_user)


# ── TRA-57: deal clauses ──────────────────────────────────────────────────────


@router.post(
    "/deals/{deal_id}/clauses",
    response_model=DealClauseResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_clause(
    deal_id: uuid.UUID,
    body: CreateClauseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        clause = await service.add_clause(
            db, deal,
            actor_club_id=club.id,
            clause_type=body.clause_type,
            trigger_description=body.trigger_description,
            amount=body.amount,
            cap=body.cap,
            actor_user_id=current_user.id,
        )
        await db.commit()
        await db.refresh(clause)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealClauseResponse.model_validate(clause)


@router.get("/deals/{deal_id}/clauses", response_model=list[DealClauseResponse])
async def list_clauses(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)
    parties = {deal.buyer_club_id, deal.seller_club_id}
    if club.id not in parties and not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    return [DealClauseResponse.model_validate(c) for c in deal.clauses]


@router.patch("/deals/{deal_id}/clauses/{clause_id}/status", response_model=DealClauseResponse)
async def update_clause_status(
    deal_id: uuid.UUID,
    clause_id: uuid.UUID,
    body: UpdateClauseStatusRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_or_finance_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        clause = await service.update_clause_status(
            db, deal, clause_id,
            actor_club_id=club.id,
            is_staff=current_user.is_superuser,
            new_status=body.status,
            actor_user_id=current_user.id,
        )
        if clause.status == ClauseStatus.TRIGGERED:
            player_name = deal.player.name if deal.player else "the player"
            await _db_notify_deal_parties(
                db, deal,
                ntype=NotificationType.DEAL_CLAUSE_TRIGGERED,
                message=f"{clause.clause_type.value.title()} clause triggered on {player_name}'s transfer — £{clause.amount:,.0f} owed",
            )
        await db.commit()
        await db.refresh(clause)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealClauseResponse.model_validate(clause)


# ── TRA-58: instalment schedule ───────────────────────────────────────────────


@router.post(
    "/deals/{deal_id}/instalments",
    response_model=list[DealInstalmentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def set_instalments(
    deal_id: uuid.UUID,
    body: CreateInstalmentsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    items = [{"due_date": i.due_date, "amount": i.amount} for i in body.instalments]
    try:
        instalments = await service.set_instalments(
            db, deal, actor_club_id=club.id, items=items, actor_user_id=current_user.id,
        )
        await db.commit()
        for inst in instalments:
            await db.refresh(inst)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return [DealInstalmentResponse.model_validate(i) for i in instalments]


@router.get("/deals/{deal_id}/instalments", response_model=list[DealInstalmentResponse])
async def list_instalments(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)
    parties = {deal.buyer_club_id, deal.seller_club_id}
    if club.id not in parties and not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    return [DealInstalmentResponse.model_validate(i) for i in deal.instalments]


# ── TRA-61: medical check ────────────────────────────────────────────────────


@router.get("/deals/{deal_id}/medical-check", response_model=MedicalCheckResponse)
async def get_medical_check(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deal = await _get_deal_or_404(db, deal_id)
    if not await room_service.is_deal_participant(db, deal, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    mc = await service.get_medical_check(db, deal.id)
    if mc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No medical check found")
    out = _medical_response(mc, notes=await _can_read_medical_notes(db, deal, current_user))
    if out is not None and out.notes:
        await _record_medical_notes_view(db, deal, current_user)
    return out


@router.put("/deals/{deal_id}/medical-check", response_model=MedicalCheckResponse)
async def upsert_medical_check(
    deal_id: uuid.UUID,
    body: UpsertMedicalCheckRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """Record the medical: the buying club at the paperwork stage (it runs the
    medical), or staff at any time. A passed medical may complete the
    paperwork checklist and confirm the deal."""
    deal = await _get_deal_or_404(db, deal_id)
    club = None if current_user.is_superuser else await _get_club_or_403(db, current_user)
    try:
        mc = await service.upsert_medical_check(
            db, deal, status=body.status, notes=body.notes,
            is_staff=current_user.is_superuser,
            actor_club_id=club.id if club else None,
            actor_user_id=current_user.id,
        )
        await db.commit()
        await db.refresh(mc)
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return mc


@router.post("/deals/{deal_id}/paperwork/{step}", response_model=DealResponse)
async def complete_paperwork_step(
    deal_id: uuid.UUID,
    step: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """A club ticks one of its own paperwork steps: `sign-agreement` or
    `submit-registration`. The last step confirms the deal."""
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)
    try:
        await service.complete_paperwork_step(
            db, deal, step, actor_club_id=club.id, actor_user_id=current_user.id,
        )
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    deal = await service.get_deal_by_id(db, deal_id)
    return await _build_deal_response(db, deal, viewer_club_id=club.id, current_user=current_user)


# ── TRA-60: personal terms ───────────────────────────────────────────────────


async def _build_personal_terms_response(db: AsyncSession, pt, deal, *, redact: bool = False) -> PersonalTermsResponse:
    """`redact`: for the selling club (D2, TX-02), which sees where the terms
    stand but not the wage, bonus, length or the signed copy."""
    return PersonalTermsResponse(
        id=pt.id,
        deal_id=pt.deal_id,
        agent_id=pt.agent_id,
        wage_weekly=None if redact else pt.wage_weekly,
        signing_bonus=None if redact else pt.signing_bonus,
        length_years=None if redact else pt.length_years,
        contract_end_date=None if redact else pt.contract_end_date,
        player_consent=pt.player_consent,
        proposed_by=pt.proposed_by or "BUYER",
        player_has_account=await players_service.player_has_account(db, deal.player_id),
        agreed_at=pt.agreed_at,
        created_at=pt.created_at,
        buyer_club_id=deal.buyer_club_id,
        buyer_club_name=deal.buyer_club.name if deal.buyer_club else "Unknown club",
        consent_evidence_attachment_id=None if redact else pt.consent_evidence_attachment_id,
    )


@router.get("/deals/{deal_id}/personal-terms", response_model=PersonalTermsResponse)
async def get_personal_terms(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deal = await _get_deal_or_404(db, deal_id)
    if not await room_service.is_deal_participant(db, deal, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    pt = await service.get_personal_terms(db, deal.id)
    if pt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No personal terms found")
    redact = _is_seller_only(deal, await _viewer_club_id(db, current_user))
    return await _build_personal_terms_response(db, pt, deal, redact=redact)


@router.get("/deals/{deal_id}/contract-end-dates", response_model=list[date])
async def get_contract_end_dates(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The end dates to offer in personal terms. None for a loan: the
    contract ends with it."""
    deal = await _get_deal_or_404(db, deal_id)
    if not await room_service.is_deal_participant(db, deal, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    return await service.contract_end_dates(db, deal)


@router.put("/deals/{deal_id}/personal-terms", response_model=PersonalTermsResponse)
async def set_personal_terms(
    deal_id: uuid.UUID,
    body: SetPersonalTermsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Propose or counter personal terms (ADR 0012): the buying club, the
    mandated agent, or the player himself answering the club's terms. Staff
    may set them for the buying club."""
    from app.auth.models import AgentProfile, PlayerProfile, UserType

    deal = await _get_deal_or_404(db, deal_id)

    agent_profile_id = None
    side = "BUYER"
    if current_user.user_type == UserType.PLAYER:
        pp = (await db.execute(select(PlayerProfile).where(PlayerProfile.user_id == current_user.id))).scalar_one_or_none()
        if pp is None or pp.player_id != deal.player_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the player for this deal")
        if await service.get_personal_terms(db, deal.id) is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="The buying club or your agent proposes your terms first")
        side = "PLAYER"
    elif current_user.user_type == UserType.AGENT:
        profile_r = await db.execute(select(AgentProfile).where(AgentProfile.user_id == current_user.id))
        profile = profile_r.scalar_one_or_none()
        if profile is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent profile not found")
        neg = await service.get_agent_negotiation(db, deal.id)
        if neg is None or neg.agent_id != profile.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the mandated agent for this deal")
        agent_profile_id = profile.id
        side = "PLAYER"
    elif current_user.user_type == UserType.CLUB:
        # TRA-60: without a mandated agent, the buying club is who proposes personal
        # terms to the player — mirroring how a real club's contract offer works.
        club = await clubs_service.get_club_for_user(db, current_user.id)
        if club is None or club.id != deal.buyer_club_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the buying club can propose personal terms",
            )
        # TRA-151: mixed-caller endpoint — capability checked in the club branch only.
        await ensure_club_capability(db, current_user, Capability.DEAL_WRITE)
    elif not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Buying club, agent, or admin access required")

    try:
        existing_pt = await service.get_personal_terms(db, deal.id)
        consent_was_reset = existing_pt is not None and existing_pt.player_consent == "AGREED"
        pt = await service.set_personal_terms(
            db, deal,
            agent_profile_id=agent_profile_id,
            wage_weekly=body.wage_weekly,
            signing_bonus=body.signing_bonus,
            length_years=body.length_years,
            contract_end_date=body.contract_end_date,
            actor_user_id=current_user.id,
            side=side,
            note=body.note,
        )
        if side == "BUYER":
            await _notify_personal_terms_sent(db, deal, pt, consent_was_reset=consent_was_reset)
        else:
            player_name = deal.player.name if deal.player else "the player"
            await notif_service.notify_club(
                db, deal.buyer_club_id, type=NotificationType.DEAL_PERSONAL_TERMS_SENT,
                message=f"New personal terms from {player_name}'s side: your answer",
                link=f"/deals/{deal.id}", related_player_id=deal.player_id,
            )
        await db.commit()
        await db.refresh(pt)
        await _notify_deal_parties(db, deal.id)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return await _build_personal_terms_response(db, pt, deal)


@router.post("/deals/{deal_id}/personal-terms/player-consent", response_model=PersonalTermsResponse)
async def player_consent_to_terms(
    deal_id: uuid.UUID,
    body: PlayerConsentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Player consents to or declines personal terms. His mandated agent may
    answer for him, account or not (product decision, 2026-09-28).

    When the player has neither an account nor an agent, the buying club
    records his answer: in a real transfer it agrees personal terms with the
    player directly, and without this only TransferEx staff could move the deal
    on. Audited as recorded by the club, and both clubs are notified."""
    from app.auth.models import AgentProfile, PlayerProfile, UserType

    deal = await _get_deal_or_404(db, deal_id)

    if current_user.user_type == UserType.PLAYER:
        pp_r = await db.execute(select(PlayerProfile).where(PlayerProfile.user_id == current_user.id))
        pp = pp_r.scalar_one_or_none()
        if pp is None or pp.player_id != deal.player_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the player for this deal")
    elif current_user.user_type == UserType.AGENT:
        pt = await service.get_personal_terms(db, deal.id)
        if pt is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No personal terms set")
        profile_r = await db.execute(select(AgentProfile).where(AgentProfile.user_id == current_user.id))
        profile = profile_r.scalar_one_or_none()
        if profile is None or pt.agent_id != profile.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the mandated agent")
        # The mandated agent may answer for his client whether or not the
        # player has an account (product decision, 2026-09-28): representing
        # the player is what the mandate is for. The player can still answer
        # himself; whichever answers first decides.
    recorded_by_club = False
    if current_user.user_type not in (UserType.PLAYER, UserType.AGENT) and not current_user.is_superuser:
        club = await _get_club_or_403(db, current_user)
        if club.id != deal.buyer_club_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the buying club can record the player's answer",
            )
        await ensure_club_capability(db, current_user, Capability.DEAL_WRITE)
        pt = await service.get_personal_terms(db, deal.id)
        if pt is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No personal terms set")
        if pt.agent_id is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The player's agent responds on his behalf",
            )
        if await players_service.player_has_account(db, deal.player_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Player has their own account and must respond themselves",
            )
        recorded_by_club = True
        # The club's word alone is not a consent trail: recording an agreement
        # needs the signed terms, uploaded to the deal room by the buying club.
        if body.agreement == "AGREED":
            if body.evidence_attachment_id is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Attach the signed terms to record the player's agreement",
                )
            from app.deals.room_models import CommentAudience

            evidence = await room_service.get_attachment(db, deal.id, body.evidence_attachment_id)
            uploader_club = (
                await clubs_service.get_club_for_user(db, evidence.uploaded_by_user_id)
                if evidence is not None and evidence.uploaded_by_user_id else None
            )
            if (
                evidence is None
                or evidence.audience not in (CommentAudience.SHARED, CommentAudience.BUYER_ONLY)
                or uploader_club is None or uploader_club.id != deal.buyer_club_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="The signed terms must be a document your club uploaded to this deal",
                )

    buyer_name = deal.buyer_club.name if deal.buyer_club else "The buying club"
    try:
        pt = await service.player_consent_to_terms(
            db, deal, body.agreement, actor_user_id=current_user.id, recorded_by_club=recorded_by_club,
            evidence_attachment_id=body.evidence_attachment_id if recorded_by_club else None,
            reason=body.reason,
        )
        player_name = deal.player.name if deal.player else "The player"
        decision = "agreed to" if pt.player_consent == "AGREED" else "declined"
        await _db_notify_deal_parties(
            db, deal,
            ntype=NotificationType.PERSONAL_TERMS_DECISION,
            message=(
                f"{buyer_name} recorded that {player_name} has {decision} the proposed personal terms"
                if recorded_by_club else
                f"{player_name} has {decision} the proposed personal terms"
            ),
        )
        await db.commit()
        await db.refresh(pt)
        await _notify_deal_parties(db, deal.id)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return await _build_personal_terms_response(db, pt, deal)


# ── TRA-127: agent negotiation ────────────────────────────────────────────────


def _build_neg_response(neg, *, caller_user_type: str) -> AgentNegotiationResponse:
    """Return a negotiation response, nulling out fields the caller should not see."""
    is_agent_or_staff = caller_user_type in ("AGENT", "STAFF", "ADMIN")
    is_club = caller_user_type == "CLUB"

    return AgentNegotiationResponse(
        id=neg.id,
        deal_id=neg.deal_id,
        agent_id=neg.agent_id,
        status=neg.status,
        club_agreement=neg.club_agreement,
        proposed_by=neg.proposed_by or "AGENT",
        # Shown to agent/staff + the buying club — personal terms live in
        # PersonalTerms now, not here, so there's no player-side to gate.
        commission_pct=neg.commission_pct if (is_agent_or_staff or is_club) else None,
        commission_amount=neg.commission_amount if (is_agent_or_staff or is_club) else None,
        commission_payer=neg.commission_payer if (is_agent_or_staff or is_club) else None,
        additional_conditions=neg.additional_conditions if (is_agent_or_staff or is_club) else None,
        created_at=neg.created_at,
        agreed_at=neg.agreed_at,
    )


@router.get("/deals/{deal_id}/agent-negotiation", response_model=AgentNegotiationResponse)
async def get_agent_negotiation(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.agents.models import AgentDealInvitation
    from app.auth.models import AgentProfile, UserType

    deal = await _get_deal_or_404(db, deal_id)
    neg = await service.get_agent_negotiation(db, deal.id)

    allowed = bool(current_user.is_superuser)
    if not allowed and current_user.user_type == UserType.CLUB:
        club = await clubs_service.get_club_for_user(db, current_user.id)
        allowed = club is not None and club.id == deal.buyer_club_id
    elif not allowed and current_user.user_type == UserType.AGENT:
        profile = (await db.execute(
            select(AgentProfile).where(AgentProfile.user_id == current_user.id)
        )).scalar_one_or_none()
        if profile is not None:
            if neg is not None and neg.agent_id == profile.id:
                allowed = True
            else:
                inv = (await db.execute(
                    select(AgentDealInvitation.id).where(
                        AgentDealInvitation.deal_id == deal.id,
                        AgentDealInvitation.agent_id == profile.id,
                    )
                )).first()
                allowed = inv is not None

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the buying club, the mandated agent, or staff may view agent commission terms",
        )
    if neg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No negotiation found")
    return _build_neg_response(neg, caller_user_type=current_user.user_type.value)


@router.patch("/deals/{deal_id}/agent-negotiation/terms", response_model=AgentNegotiationResponse)
async def update_negotiation_terms(
    deal_id: uuid.UUID,
    body: UpdateNegotiationTermsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.auth.models import AgentProfile, UserType
    if current_user.user_type != UserType.AGENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent access required")

    profile_result = await db.execute(
        select(AgentProfile).where(AgentProfile.user_id == current_user.id)
    )
    agent_profile = profile_result.scalar_one_or_none()
    if agent_profile is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent profile not found")

    deal = await _get_deal_or_404(db, deal_id)
    updates = body.model_dump(exclude_unset=True)
    note = updates.pop("note", None)

    try:
        neg = await service.upsert_negotiation_terms(db, deal, agent_profile.id, updates,
                                                     actor_user_id=current_user.id, note=note)
        await db.commit()
        await db.refresh(neg)
        await _notify_deal_parties(db, deal.id)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return _build_neg_response(neg, caller_user_type="AGENT")


@router.post("/deals/{deal_id}/agent-negotiation/club-respond", response_model=AgentNegotiationResponse)
async def club_respond_to_negotiation(
    deal_id: uuid.UUID,
    body: NegotiationRespondRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        neg = await service.club_respond_to_negotiation(db, deal, club.id, body.agreement,
                                                        actor_user_id=current_user.id, reason=body.reason)
        await db.commit()
        await db.refresh(neg)
        await _notify_deal_parties(db, deal.id)
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return _build_neg_response(neg, caller_user_type="CLUB")


async def _notify_agent(db: AsyncSession, agent_id, deal, message: str) -> None:
    from app.auth.models import AgentProfile

    agent = await db.get(AgentProfile, agent_id)
    if agent is not None:
        await notif_service.create_notification(
            db, recipient_user_id=agent.user_id, type=NotificationType.NEGOTIATION_MESSAGE,
            message=message, link=f"/deals/{deal.id}", related_player_id=deal.player_id,
        )


@router.post("/deals/{deal_id}/agent-negotiation/club-counter", response_model=AgentNegotiationResponse)
async def club_counter_commission(
    deal_id: uuid.UUID,
    body: CommissionCounterRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """The buying club counters the agent's commission (ADR 0012)."""
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)
    try:
        neg = await service.club_counter_commission(
            db,
            deal,
            club.id,
            commission_pct=body.commission_pct,
            commission_amount=body.commission_amount,
            commission_payer=body.commission_payer,
            note=body.note,
            actor_user_id=current_user.id,
        )
        player_name = deal.player.name if deal.player else "your client"
        await _notify_agent(db, neg.agent_id, deal, f"{club.name} countered your commission for {player_name}")
        await db.commit()
        await db.refresh(neg)
        await _notify_deal_parties(db, deal.id)
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _build_neg_response(neg, caller_user_type="CLUB")


@router.post("/deals/{deal_id}/agent-negotiation/agent-accept", response_model=AgentNegotiationResponse)
async def agent_accept_counter(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The agent accepts the buying club's commission counter."""
    from app.auth.models import AgentProfile, UserType

    if current_user.user_type != UserType.AGENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent access required")
    profile = (await db.execute(select(AgentProfile).where(AgentProfile.user_id == current_user.id))).scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent profile not found")
    deal = await _get_deal_or_404(db, deal_id)
    try:
        neg = await service.agent_accept_counter(db, deal, profile.id, actor_user_id=current_user.id)
        player_name = deal.player.name if deal.player else "the player"
        await notif_service.notify_club(
            db, deal.buyer_club_id, type=NotificationType.NEGOTIATION_MESSAGE,
            message=f"{profile.display_name} accepted your commission counter for {player_name}",
            link=f"/deals/{deal.id}", related_player_id=deal.player_id,
        )
        await db.commit()
        await db.refresh(neg)
        await _notify_deal_parties(db, deal.id)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _build_neg_response(neg, caller_user_type="AGENT")


@router.post("/deals/{deal_id}/personal-terms/club-respond", response_model=PersonalTermsResponse)
async def club_respond_to_terms(
    deal_id: uuid.UUID,
    body: TermsRespondRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_write),
):
    """The buying club agrees the player side's terms, or declines (ending the transfer)."""
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)
    try:
        pt = await service.club_respond_to_terms(db, deal, club.id, body.agreement,
                                                 reason=body.reason, actor_user_id=current_user.id)
        player_name = deal.player.name if deal.player else "The player"
        decision = "agreed" if body.agreement.value == "AGREED" else "declined"
        await _db_notify_deal_parties(
            db, deal, ntype=NotificationType.PERSONAL_TERMS_DECISION,
            message=f"{club.name} {decision} {player_name}'s personal terms",
        )
        if pt.agent_id is not None:
            await _notify_agent(db, pt.agent_id, deal, f"{club.name} {decision} {player_name}'s personal terms")
        await db.commit()
        await db.refresh(pt)
        await _notify_deal_parties(db, deal.id)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return await _build_personal_terms_response(db, pt, deal)


@router.get("/deals/{deal_id}/term-proposals", response_model=list[TermProposalResponse])
async def term_proposals(
    deal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Every round of the commission and personal-terms negotiations, oldest
    first. Commission rounds are the buying club's and the agent's business
    (hidden from the player and the selling club, as the commission is), and
    personal-terms rounds are hidden from the selling club (D2)."""
    from app.auth.models import UserType

    deal = await _get_deal_or_404(db, deal_id)
    if not await room_service.is_deal_participant(db, deal, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a party to this deal")
    # Personal-terms rounds are hidden from the selling club too (D2, TX-02).
    kinds = []
    if current_user.is_superuser or current_user.user_type == UserType.AGENT:
        kinds = ["PERSONAL_TERMS", "COMMISSION"]
    elif current_user.user_type == UserType.CLUB:
        club = await clubs_service.get_club_for_user(db, current_user.id)
        if club is not None and club.id == deal.buyer_club_id:
            kinds = ["PERSONAL_TERMS", "COMMISSION"]
    else:
        kinds = ["PERSONAL_TERMS"]  # the player
    if not kinds:
        return []
    return [TermProposalResponse.model_validate(r) for r in await service.list_term_proposals(db, deal.id, kinds=kinds)]


@router.patch("/deals/{deal_id}/fee-visibility", response_model=DealResponse)
async def set_deal_fee_visibility(
    deal_id: uuid.UUID,
    body: SetFeeVisibilityRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """D1: toggle whether the transfer fee is undisclosed on the members' feed."""
    deal = await _get_deal_or_404(db, deal_id)
    club = None
    if not current_user.is_superuser:
        await ensure_any_club_capability(db, current_user, (Capability.DEAL_WRITE, Capability.FINANCE_WRITE))
        club = await _get_club_or_403(db, current_user)
    try:
        await service.set_fee_visibility(
            db,
            deal,
            actor_club_id=club.id if club else None,
            is_staff=current_user.is_superuser,
            fee_undisclosed=body.fee_undisclosed,
            actor_user_id=current_user.id,
        )
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    deal = await service.get_deal_by_id(db, deal_id)
    return await _build_deal_response(db, deal, viewer_club_id=club.id if club else None, current_user=current_user)


@router.patch("/deals/{deal_id}/instalments/{instalment_id}/paid", response_model=DealInstalmentResponse)
async def mark_instalment_paid(
    deal_id: uuid.UUID,
    instalment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _write: User = Depends(_deal_or_finance_write),
):
    club = await _get_club_or_403(db, current_user)
    deal = await _get_deal_or_404(db, deal_id)

    try:
        inst = await service.mark_instalment_paid(
            db, deal, instalment_id,
            actor_club_id=club.id,
            is_staff=current_user.is_superuser,
            actor_user_id=current_user.id,
        )
        await db.commit()
        await db.refresh(inst)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealInstalmentResponse.model_validate(inst)
