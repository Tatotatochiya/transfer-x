"""Spending-authority approval endpoints (Phase 5).

Decision endpoints are APPROVE_ACTIONS (owner + sporting director); the
requester may cancel their own pending request; the threshold policy is
TEAM_MANAGE (owner only).
"""
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals import service
from app.approvals.models import ApprovalActionType, ApprovalStatus, PendingApproval
from app.approvals.schemas import (
    ApprovalPolicyResponse,
    ApprovalPolicyUpdateRequest,
    ApprovalRejectRequest,
    PendingApprovalResponse,
)
from app.auth.models import User
from app.clubs import service as clubs_service
from app.clubs.capabilities import Capability, ensure_club_capability, require_club_capability
from app.clubs.models import ClubFinance
from app.database import get_db
from app.deps import get_current_user

router = APIRouter(tags=["approvals"])

_approve_actions = require_club_capability(Capability.APPROVE_ACTIONS)
_team_manage = require_club_capability(Capability.TEAM_MANAGE)


async def _get_club_or_403(db: AsyncSession, user: User):
    club = await clubs_service.get_club_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    return club


async def _compute_budget_after(
    db: AsyncSession,
    club_id: uuid.UUID,
    approval: PendingApproval,
    finance: ClubFinance | None,
) -> Decimal | None:
    """The transfer budget left if this pending approval executes. Negative
    when it would overspend (TX-10): the approver needs the shortfall, not "£0".

    Measured as the offer paths reserve it (`offers.service._reservation`:
    fee or loan fee plus add-ons and clauses), so it matches what executing
    would take:
    - CREATE_OFFER: the new offer's reservation.
    - IMPROVE_OFFER, buyer COUNTER_OFFER, buyer ACCEPT_OFFER: the offer's
      reservation on the new terms, less what it already holds (a lower
      counter frees budget).
    - EXERCISE_OPTION, TRIGGER_RELEASE_CLAUSE: the price.
    - Seller-side ACCEPT_OFFER / COUNTER_OFFER bring cash in rather than spending
      transfer budget, so budget_after is None.
    """
    if finance is None or approval.status != ApprovalStatus.PENDING:
        return None

    from app.deals.models import DealType
    from app.offers import service as offers_service

    payload = approval.payload_json or {}

    def _dec(key: str) -> Decimal | None:
        v = payload.get(key)
        return Decimal(str(v)) if v not in (None, "None") else None

    action = approval.action_type
    if action == ApprovalActionType.CREATE_OFFER:
        transfer, _ = offers_service._reservation(
            deal_type=DealType(payload.get("deal_type", DealType.PERMANENT.value)),
            fee_amount=_dec("fee_amount"), loan_fee=_dec("loan_fee"), add_ons=payload.get("add_ons"),
            wage_weekly=_dec("wage_weekly"), wage_split_pct=_dec("wage_split_pct"), clauses=payload.get("clauses"),
        )
        return finance.transfer_remaining - transfer

    if action in (ApprovalActionType.EXERCISE_OPTION, ApprovalActionType.TRIGGER_RELEASE_CLAUSE):
        return finance.transfer_remaining - approval.amount

    if action in (
        ApprovalActionType.IMPROVE_OFFER,
        ApprovalActionType.COUNTER_OFFER,
        ApprovalActionType.ACCEPT_OFFER,
    ):
        raw_offer_id = payload.get("offer_id")
        if not raw_offer_id:
            return None
        try:
            offer = await offers_service.get_offer_by_id(db, uuid.UUID(str(raw_offer_id)))
        except ValueError:
            return None
        if offer is None:
            return None
        # Only the buying club spends transfer budget; selling club receives funds.
        if str(offer.from_club_id) != str(club_id):
            return None
        if action == ApprovalActionType.ACCEPT_OFFER:
            transfer, _ = offers_service._offer_reservation(offer)  # the seller's counter, as it stands
        else:
            transfer, _ = offers_service._offer_reservation(
                offer, fee_amount=_dec("fee_amount"), loan_fee=_dec("loan_fee"), add_ons=payload.get("add_ons"),
                wage_weekly=_dec("wage_weekly"), wage_split_pct=_dec("wage_split_pct"), clauses=payload.get("clauses"),
            )
        already_reserved = offer.reserved_transfer_amount or Decimal("0")
        return finance.transfer_remaining - (transfer - already_reserved)

    return None


async def _to_response(
    db: AsyncSession,
    approval: PendingApproval,
    *,
    finance: ClubFinance | None = None,
) -> PendingApprovalResponse:
    resp = PendingApprovalResponse.model_validate(approval)
    requester = await db.get(User, approval.requested_by_user_id) if approval.requested_by_user_id else None
    resp.requested_by_email = requester.email if requester else None
    resp.requested_by_name = requester.full_name if requester else None
    # The player, for links and photos on every approval row and the sheet.
    from app.notifications.copy import approval_player

    resp.player_id, resp.player_name, resp.player_photo_url = await approval_player(db, approval)
    resp.budget_after = await _compute_budget_after(db, approval.club_id, approval, finance)
    return resp


@router.get("/clubs/me/approvals", response_model=list[PendingApprovalResponse])
async def list_approvals(
    approval_status: ApprovalStatus | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """APPROVE_ACTIONS holders see the club's full queue; other members see
    only requests they made themselves (their 'pending approval' page state)."""
    club = await _get_club_or_403(db, current_user)
    try:
        await ensure_club_capability(db, current_user, Capability.APPROVE_ACTIONS)
        requester_filter = None
    except HTTPException:
        requester_filter = current_user.id
    approvals = await service.list_approvals(
        db, club.id, status=approval_status, requested_by_user_id=requester_filter
    )
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club.id))).scalar_one_or_none()
    return [await _to_response(db, a, finance=finance) for a in approvals]


@router.get("/clubs/me/approvals/{approval_id}", response_model=PendingApprovalResponse)
async def get_approval(
    approval_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """One approval, for its decision sheet: the player and the budget after.
    Deciders see any of the club's; others only their own requests."""
    club = await _get_club_or_403(db, current_user)
    approval = await service.get_approval(db, approval_id, club.id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    try:
        await ensure_club_capability(db, current_user, Capability.APPROVE_ACTIONS)
    except HTTPException:
        if approval.requested_by_user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club.id))).scalar_one_or_none()
    return await _to_response(db, approval, finance=finance)


@router.post("/clubs/me/approvals/{approval_id}/approve", response_model=PendingApprovalResponse)
async def approve_approval(
    approval_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _cap: User = Depends(_approve_actions),
):
    club = await _get_club_or_403(db, current_user)
    approval = await service.get_approval(db, approval_id, club.id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    try:
        approval = await service.approve_and_execute(db, approval, current_user)
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await db.refresh(approval)
    if approval.status == ApprovalStatus.EXPIRED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This request has expired, so nothing was done. It needs to be asked for again.",
        )
    return await _to_response(db, approval)


@router.post("/clubs/me/approvals/{approval_id}/reject", response_model=PendingApprovalResponse)
async def reject_approval(
    approval_id: uuid.UUID,
    body: ApprovalRejectRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _cap: User = Depends(_approve_actions),
):
    club = await _get_club_or_403(db, current_user)
    approval = await service.get_approval(db, approval_id, club.id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    try:
        approval = await service.reject_approval(db, approval, current_user, body.reason)
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await db.refresh(approval)
    return await _to_response(db, approval)


@router.post("/clubs/me/approvals/{approval_id}/cancel", response_model=PendingApprovalResponse)
async def cancel_approval(
    approval_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Requester withdraws their own pending request — no capability needed
    beyond membership; the service enforces requester identity."""
    club = await _get_club_or_403(db, current_user)
    approval = await service.get_approval(db, approval_id, club.id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    try:
        approval = await service.cancel_approval(db, approval, current_user)
        await db.commit()
    except PermissionError as exc:
        await db.rollback()
        code = status.HTTP_409_CONFLICT if "already" in str(exc) else status.HTTP_403_FORBIDDEN
        raise HTTPException(status_code=code, detail=str(exc))
    await db.refresh(approval)
    return await _to_response(db, approval)


# ── Threshold policy (TEAM_MANAGE) ────────────────────────────────────────────


@router.get("/clubs/me/approval-policy", response_model=ApprovalPolicyResponse)
async def get_approval_policy(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _cap: User = Depends(_team_manage),
):
    club = await _get_club_or_403(db, current_user)
    threshold = club.finance.approval_threshold if club.finance else None
    return ApprovalPolicyResponse(approval_threshold=threshold)


@router.patch("/clubs/me/approval-policy", response_model=ApprovalPolicyResponse)
async def set_approval_policy(
    body: ApprovalPolicyUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _cap: User = Depends(_team_manage),
):
    """Set (or clear, with null) the club's single approval threshold (D7)."""
    club = await _get_club_or_403(db, current_user)
    if club.finance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club finance record not found")
    if body.approval_threshold is not None and body.approval_threshold < 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Threshold cannot be negative")
    club.finance.approval_threshold = body.approval_threshold
    await db.commit()
    return ApprovalPolicyResponse(approval_threshold=body.approval_threshold)
