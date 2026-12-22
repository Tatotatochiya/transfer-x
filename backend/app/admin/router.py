"""M7 — Admin endpoints (superuser only)."""

import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import audit as admin_audit
from app.admin import service as admin_service
from app.admin.schemas import (
    ActivityItem,
    AdminClubDetailResponse,
    AdminClubFinanceResponse,
    AdminClubResponse,
    AdminClubUpdateRequest,
    AdminCreateClubRequest,
    AdminTransferClubOwnerRequest,
    AdminDealResponse,
    AdminFinancesUpdateRequest,
    AdminPlayerUpdateRequest,
    AdminReasonRequest,
    AdminTransferFeeCreateRequest,
    AdminTransferFeeResponse,
    StaffInvitationResult,
    ViewAsResponse,
    AdminResetLinkRequest,
    AdminResetLinkResponse,
    AdminStatsResponse,
    AdminTwoFactorResetRequest,
    AdminUserResponse,
    AdminUserUpdateRequest,
    BroadcastRequest,
    BroadcastResponse,
    ClubStaffResponse,
    CreateStaffRequest,
    HealthReport,
    ImportSquadRequest,
    ImportSquadResult,
    ImportWorldTeamRequest,
    PaginatedClubs,
    PaginatedUsers,
    UpdateStaffRoleRequest,
)
from app.auth.models import User
from app.clubs import service as clubs_service
from app.clubs.schemas import (
    ClubInvitationCreateRequest,
    ClubInvitationResponse,
    PlayerAccountStatusResponse,
    PlayerInvitationCreateRequest,
    PlayerInvitationResponse,
)
from app.database import get_db
from app.deps import get_current_superuser
from app.world.schemas import BringInDemand
from app.offers.schemas import OfferResponse
from app.players.schemas import ContractResponse, PlayerResponse
from app.sales.schemas import SaleResponse

router = APIRouter(prefix="/admin", tags=["admin"])


# ── Stepping into a stuck deal (admin/deal_tools.py) ─────────────────────────


class DealDeadlineRequest(AdminReasonRequest):
    until: datetime


class DealPaperworkRequest(AdminReasonRequest):
    step: Literal["buyer_signs_agreement", "seller_signs_agreement", "registration_submitted"]


class DealMedicalRequest(AdminReasonRequest):
    outcome: Literal["PASSED", "FAILED", "PENDING"]
    notes: str | None = Field(default=None, max_length=1000)


async def _deal_tool(db: AsyncSession, run) -> dict:
    """Run one deal tool and commit; its state afterwards, for the page."""
    try:
        deal = await run()
    except LookupError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except (ValueError, PermissionError) as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await db.commit()
    return {"id": str(deal.id), "status": deal.status.value, "stage": deal.stage.value,
            "sla_deadline": deal.sla_deadline.isoformat() if deal.sla_deadline else None}


@router.post("/deals/{deal_id}/collapse")
async def admin_collapse_deal(deal_id: uuid.UUID, body: AdminReasonRequest,
                              current_user: User = Depends(get_current_superuser),
                              db: AsyncSession = Depends(get_db)) -> dict:
    """End a stuck deal for both clubs, releasing the buyer's committed budget."""
    from app.admin import deal_tools

    return await _deal_tool(db, lambda: deal_tools.collapse(db, current_user, deal_id, reason=body.reason))


@router.post("/deals/{deal_id}/advance")
async def admin_advance_deal(deal_id: uuid.UUID, body: AdminReasonRequest,
                             current_user: User = Depends(get_current_superuser),
                             db: AsyncSession = Depends(get_db)) -> dict:
    """Move a deal on one stage, by the stage machine's rules."""
    from app.admin import deal_tools

    return await _deal_tool(db, lambda: deal_tools.advance(db, current_user, deal_id, reason=body.reason))


@router.post("/deals/{deal_id}/complete")
async def admin_complete_deal(deal_id: uuid.UUID, body: AdminReasonRequest,
                              current_user: User = Depends(get_current_superuser),
                              db: AsyncSession = Depends(get_db)) -> dict:
    """Complete the transfer now (its last steps happened outside TransferEx)."""
    from app.admin import deal_tools

    return await _deal_tool(db, lambda: deal_tools.complete(db, current_user, deal_id, reason=body.reason))


@router.post("/deals/{deal_id}/deadline")
async def admin_extend_deal_deadline(deal_id: uuid.UUID, body: DealDeadlineRequest,
                                     current_user: User = Depends(get_current_superuser),
                                     db: AsyncSession = Depends(get_db)) -> dict:
    """Move the completion deadline of a deal awaiting completion."""
    from app.admin import deal_tools

    return await _deal_tool(db, lambda: deal_tools.extend_deadline(
        db, current_user, deal_id, until=body.until, reason=body.reason))


@router.post("/deals/{deal_id}/paperwork")
async def admin_record_deal_paperwork(deal_id: uuid.UUID, body: DealPaperworkRequest,
                                      current_user: User = Depends(get_current_superuser),
                                      db: AsyncSession = Depends(get_db)) -> dict:
    """Tick a paperwork step for one club (a signature made on paper, say)."""
    from app.admin import deal_tools

    return await _deal_tool(db, lambda: deal_tools.record_paperwork(
        db, current_user, deal_id, step=body.step, reason=body.reason))


@router.post("/deals/{deal_id}/medical")
async def admin_record_deal_medical(deal_id: uuid.UUID, body: DealMedicalRequest,
                                    current_user: User = Depends(get_current_superuser),
                                    db: AsyncSession = Depends(get_db)) -> dict:
    """Record or correct the medical, e.g. to settle a dispute."""
    from app.admin import deal_tools

    return await _deal_tool(db, lambda: deal_tools.record_medical(
        db, current_user, deal_id, outcome=body.outcome, notes=body.notes, reason=body.reason))


class DealTestRequest(AdminReasonRequest):
    is_test: bool


@router.post("/deals/{deal_id}/test")
async def admin_mark_deal_test(deal_id: uuid.UUID, body: DealTestRequest,
                               current_user: User = Depends(get_current_superuser),
                               db: AsyncSession = Depends(get_db)) -> dict:
    """Mark a deal as a test transfer, or not. A test is left out of
    valuations, comparable transfers and Recent Transfers; nothing else about
    it changes (it isn't undone). Audited with the reason."""
    from app.deals.models import Deal

    deal = await db.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deal not found")
    deal.is_test = body.is_test
    await admin_audit.record(
        db, current_user, "deal.test_marked" if body.is_test else "deal.test_unmarked", entity_type="DEAL",
        entity_id=deal.id, reason=body.reason,
        description=("Marked a deal as a test transfer" if body.is_test else "Unmarked a test transfer"),
        details={"is_test": body.is_test, "status": deal.status.value},
    )
    await db.commit()
    return {"id": str(deal.id), "is_test": deal.is_test}


# ── Outside clubs that clubs have asked TransferEx to bring in ────────────────


@router.get("/bring-in-requests", response_model=list[BringInDemand])
async def bring_in_requests(
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> list[BringInDemand]:
    """The demand for each outside club, most-wanted first (world/bring_in.py)."""
    from app.world import bring_in

    return [BringInDemand(**row) for row in await bring_in.demand(db)]


# ── Real-world moves TransferEx does not have yet ─────────────────────────────


@router.get("/real-world-moves")
async def real_world_moves(
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Contracted players whose club in API-Football's data isn't the one
    TransferEx has them registered to. Reports only; nothing is changed."""
    from app.players import real_world

    return await real_world.list_moves(db)


class RealWorldApplyRequest(AdminReasonRequest):
    player_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


@router.post("/real-world-moves/apply")
async def apply_real_world_moves(
    body: RealWorldApplyRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Correct the registrations of these players to match their real-world
    moves. Each is re-checked and applied on its own: one that can't be (in a
    deal, on loan, already matching) is skipped with the reason, and the
    rest still go through. No money moves; audited with the reason."""
    from app.players import real_world

    applied, skipped = [], []
    for player_id in dict.fromkeys(body.player_ids):
        try:
            async with db.begin_nested():
                applied.append(await real_world.apply_move(db, current_user, player_id, reason=body.reason))
        except (ValueError, LookupError) as exc:
            skipped.append({"player_id": str(player_id), "reason": str(exc)})
    await db.commit()
    return {"applied": applied, "skipped": skipped}


@router.post("/real-world-moves/{player_id}/collapse-and-apply")
async def collapse_and_apply_real_world_move(
    player_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For a player in an open deal who has moved in real life: collapse the
    deal (the buyer's budget is released, both clubs are told why), then
    apply the move. Nothing changes if the move couldn't be applied."""
    from app.players import real_world

    try:
        result = await real_world.collapse_and_apply(db, current_user, player_id, reason=body.reason)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await db.commit()
    return result


class RealWorldRecordLoanRequest(AdminReasonRequest):
    end_date: date
    wage_split_pct: Decimal = Field(default=Decimal("0"), ge=0, le=1)
    # A loan in from an outside club: what the borrowing club pays him a
    # week, held against its wage budget until the loan ends (TX-23).
    loanee_wage_weekly: Decimal | None = Field(default=None, ge=0)


class RealWorldBulkRecordLoanRequest(AdminReasonRequest):
    end_date: date
    wage_split_pct: Decimal = Field(default=Decimal("0"), ge=0, le=1)
    # No wage here: each inbound loan's wage is its own, so it's recorded one at a time.
    player_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


@router.post("/real-world-moves/record-loans")
async def bulk_record_real_world_loans(
    body: RealWorldBulkRecordLoanRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Record multiple real-world loans in one batch, skipping any that fail."""
    from app.players import real_world

    recorded, skipped = [], []
    for player_id in dict.fromkeys(body.player_ids):
        try:
            async with db.begin_nested():
                recorded.append(
                    await real_world.record_loan(
                        db,
                        current_user,
                        player_id,
                        reason=body.reason,
                        end_date=body.end_date,
                        wage_split_pct=body.wage_split_pct,
                    )
                )
        except (ValueError, LookupError) as exc:
            skipped.append({"player_id": str(player_id), "reason": str(exc)})
    await db.commit()
    return {"recorded": recorded, "skipped": skipped}


@router.post("/real-world-moves/{player_id}/record-loan")
async def record_real_world_loan(
    player_id: uuid.UUID,
    body: RealWorldRecordLoanRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Record a real-world loan on player_loans without transferring ownership."""
    from app.players import real_world

    try:
        result = await real_world.record_loan(
            db,
            current_user,
            player_id,
            reason=body.reason,
            end_date=body.end_date,
            wage_split_pct=body.wage_split_pct,
            loanee_wage_weekly=body.loanee_wage_weekly,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await db.commit()
    return result


@router.post("/real-world-moves/{player_id}/dismiss")
async def dismiss_real_world_move(
    player_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Leave his registration as it is and stop reporting this move."""
    from app.players import real_world

    try:
        result = await real_world.dismiss_move(db, current_user, player_id, reason=body.reason)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await db.commit()
    return result


# ── Users ─────────────────────────────────────────────────────────────────────


@router.get("/users", response_model=PaginatedUsers)
async def list_users(
    search: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> PaginatedUsers:
    users, total = await admin_service.list_users(
        db, search=search, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    described = await admin_service.describe_users(db, users)

    def _row(u):
        r = AdminUserResponse.model_validate(u)
        r.user_type = getattr(u.user_type, "value", u.user_type)
        for k, v in described.get(u.id, {}).items():
            setattr(r, k, v)
        return r

    return PaginatedUsers(
        items=[_row(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/users/{user_id}", response_model=AdminUserResponse)
async def get_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminUserResponse:
    user = await admin_service.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return AdminUserResponse.model_validate(user)


@router.post("/users/{user_id}/reset-link", response_model=AdminResetLinkResponse)
async def create_reset_link(
    user_id: uuid.UUID,
    body: AdminResetLinkRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminResetLinkResponse:
    """A one-time link (24 hours) for the person to choose a new password.
    Staff never set or see the password. Emailed when email is set up, and
    returned so it can be shared by hand where it isn't."""
    from app.auth import service as auth_service
    from app.config import settings
    from app.notifications.email import send_password_reset_email

    user = await admin_service.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    raw, expires_at = await auth_service.create_password_reset(db, user, created_by_user_id=current_user.id)
    await admin_audit.record(
        db, current_user, "user.reset_link_created", entity_type="user", entity_id=user.id,
        description=f"Password reset link created for {user.email}", reason=body.reason,
    )
    await db.commit()
    url = f"{settings.frontend_base_url}/reset-password?token={raw}"
    emailed = bool(settings.smtp_host)
    if emailed:
        asyncio.create_task(send_password_reset_email(user.email, url))
    return AdminResetLinkResponse(url=url, expires_at=expires_at, emailed=emailed)


@router.post("/users/{user_id}/two-factor/reset", response_model=AdminUserResponse)
async def reset_two_factor(
    user_id: uuid.UUID,
    body: AdminTwoFactorResetRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminUserResponse:
    """For someone who lost their phone and their recovery codes: turn their
    two-factor off and sign them out everywhere, so they sign in with their
    password and set it up again. Needs a reason (audited), is emailed to
    them, and can't be done to yourself: another member of staff does it."""
    from sqlalchemy import delete

    from app.auth import two_factor
    from app.auth.models import RefreshToken
    from app.config import settings
    from app.notifications.email import send_two_factor_reset_email

    if user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Ask another member of TransferEx staff to reset your two-factor")
    user = await admin_service.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not two_factor.is_enabled(user):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Two-factor isn't on for this account")
    two_factor.reset(user)
    await db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    await admin_audit.record(
        db, current_user, "user.two_factor_reset", entity_type="user", entity_id=user.id,
        description=f"Two-factor reset for {user.email}; signed out everywhere", reason=body.reason,
    )
    await db.commit()
    await db.refresh(user)
    if settings.smtp_host:
        asyncio.create_task(send_two_factor_reset_email(user.email))
    return AdminUserResponse.model_validate(user)


async def _other_active_superusers(db: AsyncSession, user_id: uuid.UUID) -> int:
    from sqlalchemy import func

    return (await db.execute(select(func.count()).select_from(User).where(
        User.is_superuser.is_(True), User.is_active.is_(True), User.id != user_id,
    ))).scalar_one()


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> None:
    from sqlalchemy.exc import IntegrityError

    if user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete your own account")
    user = await admin_service.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.is_superuser and user.is_active and await _other_active_superusers(db, user.id) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete the last active TransferEx staff account")
    try:
        # Written first, in the same transaction: the event outlives the user.
        await admin_audit.record(
            db, current_user, "user.deleted", entity_type="user", entity_id=user.id,
            description=f"Deleted user {user.email}", reason=body.reason,
            details={"email": user.email, "user_type": user.user_type, "was_superuser": user.is_superuser},
        )
        await admin_service.delete_user(db, user)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete: user has associated data (deals, sales, etc.). Deactivate them instead.",
        )


@router.patch("/users/{user_id}", response_model=AdminUserResponse)
async def update_user(
    user_id: uuid.UUID,
    body: AdminUserUpdateRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminUserResponse:
    user = await admin_service.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    rights_change = body.is_superuser is not None and body.is_superuser != user.is_superuser
    deactivating = body.is_active is False and user.is_active
    if user.id == current_user.id and (deactivating or body.is_superuser is False):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="You can't deactivate yourself or remove your own staff rights")
    if user.is_superuser and user.is_active and (deactivating or body.is_superuser is False) \
            and await _other_active_superusers(db, user.id) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="TransferEx needs at least one active staff account")
    reason = " ".join((body.reason or "").split())
    if (rights_change or deactivating) and len(reason) < 5:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Give a reason of at least 5 characters")
    before = {"is_active": user.is_active, "is_superuser": user.is_superuser}
    await admin_service.update_user(
        db, user, is_active=body.is_active, is_superuser=body.is_superuser
    )
    changed = admin_audit.changes(before, {"is_active": user.is_active, "is_superuser": user.is_superuser})
    if changed:
        what = []
        if "is_superuser" in changed:
            what.append("granted TransferEx staff rights" if user.is_superuser else "removed TransferEx staff rights")
        if "is_active" in changed:
            what.append("reactivated" if user.is_active else "deactivated")
        await admin_audit.record(
            db, current_user, "user.updated", entity_type="user", entity_id=user.id,
            description=f"{user.email}: {', '.join(what)}", reason=reason or None, details={"changes": changed},
        )
    await db.commit()
    if deactivating:
        from app.ws.manager import manager
        await manager.close_user_sessions(user.id)
    await db.refresh(user)
    return AdminUserResponse.model_validate(user)


# ── Clubs ─────────────────────────────────────────────────────────────────────


@router.post("/clubs", response_model=AdminClubDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_club(
    body: AdminCreateClubRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminClubDetailResponse:
    try:
        club = await admin_service.create_club(
            db,
            user_id=body.user_id,
            name=body.name,
            role=body.role,
            country=body.country,
            league_name=body.league_name,
            transfer_budget=body.transfer_budget,
            wage_budget=body.wage_budget,
        )
        await admin_audit.record(
            db, current_user, "club.created", entity_type="club", entity_id=club.id,
            description=f"Created club {body.name}",
            details={"transfer_budget": body.transfer_budget, "wage_budget": body.wage_budget},
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    club = await admin_service.get_club_by_id(db, club.id)
    return AdminClubDetailResponse.model_validate(club)


# ── Club invitations — how a club joins TransferEx ────────────────────────────


@router.post("/club-invitations", response_model=ClubInvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_club(
    body: ClubInvitationCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superuser),
):
    """Invite a club's owner. The accept link is emailed, and returned once
    here so it can be shared by hand where email is not configured."""
    from app.config import settings
    from app.notifications.email import send_club_invitation_email

    try:
        inv, raw_token = await clubs_service.create_club_invitation(
            db, email=body.email, club_name=body.club_name, invited_by_user_id=current_user.id
        )
        await admin_audit.record(
            db, current_user, "club_invitation.created", entity_type="club_invitation", entity_id=inv.id,
            description=f"Invited {inv.email} to bring {inv.club_name} onto TransferEx",
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    accept_url = f"{settings.frontend_base_url}/join?token={raw_token}"
    asyncio.create_task(send_club_invitation_email(inv.email, inv.club_name, accept_url))
    resp = ClubInvitationResponse.model_validate(inv)
    resp.accept_url = accept_url
    return resp


@router.get("/club-invitations", response_model=list[ClubInvitationResponse])
async def list_club_invitations(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    return [ClubInvitationResponse.model_validate(i) for i in await clubs_service.list_club_invitations(db)]


@router.post("/club-invitations/{invitation_id}/revoke", response_model=ClubInvitationResponse)
async def revoke_club_invitation(
    invitation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superuser),
):
    try:
        inv = await clubs_service.revoke_club_invitation(db, invitation_id)
        await admin_audit.record(
            db, current_user, "club_invitation.revoked", entity_type="club_invitation", entity_id=inv.id,
            description=f"Revoked the invitation for {inv.email} ({inv.club_name})",
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return ClubInvitationResponse.model_validate(inv)


@router.get("/clubs", response_model=PaginatedClubs)
async def list_clubs(
    search: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> PaginatedClubs:
    clubs, total = await admin_service.list_clubs(
        db, search=search, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    return PaginatedClubs(
        items=[AdminClubResponse.model_validate(c) for c in clubs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/clubs/{club_id}", response_model=AdminClubDetailResponse)
async def get_club(
    club_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminClubDetailResponse:
    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    return AdminClubDetailResponse.model_validate(club)


@router.delete("/clubs/{club_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_club(
    club_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> None:
    from sqlalchemy.exc import IntegrityError

    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    try:
        await admin_audit.record(
            db, current_user, "club.deleted", entity_type="club", entity_id=club.id,
            description=f"Deleted club {club.name}", reason=body.reason, details={"name": club.name},
        )
        await admin_service.delete_club(db, club)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete: club has active sales, deals, or contracted players. Remove those first.",
        )


@router.post("/clubs/{club_id}/transfer-owner", response_model=AdminClubResponse)
async def transfer_club_owner(
    club_id: uuid.UUID,
    body: AdminTransferClubOwnerRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminClubResponse:
    """P2.2: audited ownership handover to a new primary club user."""
    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    try:
        old_owner_id, new_owner_id = await admin_service.transfer_club_owner(
            db,
            club,
            new_owner_user_id=body.new_owner_user_id,
            demote_previous_role=body.demote_previous_role,
            actor_user_id=current_user.id,
        )
        await admin_audit.record(
            db,
            current_user,
            "club.owner_transferred",
            entity_type="club",
            entity_id=club.id,
            description=f"Transferred ownership of {club.name}",
            reason=body.reason,
            details={
                "old_owner_user_id": str(old_owner_id),
                "new_owner_user_id": str(new_owner_id),
                "demote_previous_role": body.demote_previous_role,
            },
        )
        await db.commit()
        await db.refresh(club)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return AdminClubResponse.model_validate(club)


@router.patch("/clubs/{club_id}", response_model=AdminClubResponse)
async def update_club(
    club_id: uuid.UUID,
    body: AdminClubUpdateRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminClubResponse:
    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    before = {"name": club.name, "role": club.role, "country": club.country}
    await admin_service.update_club(db, club, name=body.name, role=body.role, country=body.country)
    changed = admin_audit.changes(before, {"name": club.name, "role": club.role, "country": club.country})
    if changed:
        await admin_audit.record(
            db, current_user, "club.updated", entity_type="club", entity_id=club.id,
            description=f"Edited club {club.name}", details={"changes": changed},
        )
    await db.commit()
    await db.refresh(club)
    return AdminClubResponse.model_validate(club)


@router.put("/clubs/{club_id}/finances", response_model=AdminClubFinanceResponse)
async def update_club_finances(
    club_id: uuid.UUID,
    body: AdminFinancesUpdateRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminClubFinanceResponse:
    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    try:
        finance, changed = await admin_service.update_club_finances(
            db,
            club,
            transfer_budget_total=body.transfer_budget_total,
            wage_budget_total_weekly=body.wage_budget_total_weekly,
        )
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if changed:
        await admin_audit.record(
            db, current_user, "club.finances_updated", entity_type="club", entity_id=club.id,
            description=f"Changed {club.name}'s budgets", reason=body.reason, details={"changes": changed},
        )
    await db.commit()
    await db.refresh(finance)
    return AdminClubFinanceResponse.model_validate(finance)


# ── Players (all, no visibility filter) ───────────────────────────────────────


@router.get("/players")
async def list_all_players(
    search: str | None = Query(None),
    position: str | None = Query(None),
    status: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    players, total = await admin_service.admin_list_players(
        db, search=search, position=position, status=status,
        date_from=date_from, date_to=date_to, page=page, page_size=page_size,
    )
    return {
        "items": [PlayerResponse.model_validate(p) for p in players],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


class AdminPlayerResponse(PlayerResponse):
    # Every contract, past and present: the admin page's Contracts card.
    contracts: list[ContractResponse] = []


@router.get("/players/{player_id}", response_model=AdminPlayerResponse)
async def get_player(
    player_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminPlayerResponse:
    player = await admin_service.admin_get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    return AdminPlayerResponse.model_validate(player)


@router.patch("/players/{player_id}", response_model=PlayerResponse)
async def update_player(
    player_id: uuid.UUID,
    body: AdminPlayerUpdateRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> PlayerResponse:
    player = await admin_service.admin_get_player(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    fields = body.model_dump(exclude_unset=True)
    before = {k: getattr(player, k, None) for k in fields if hasattr(player, k)}
    try:
        await admin_service.admin_update_player(
            db, player,
            name=body.name,
            age=body.age,
            nationality=body.nationality,
            position=body.position,
            visibility=body.visibility,
            status=body.status,
            open_to_offers=body.open_to_offers,
            photo_url=body.photo_url,
            current_club_id=body.current_club_id,
            clear_club=body.clear_club,
        )
        changed = admin_audit.changes(before, {k: getattr(player, k, None) for k in before})
        if changed or body.clear_club:
            await admin_audit.record(
                db, current_user, "player.updated", entity_type="player", entity_id=player.id,
                description=f"Edited player {player.name}",
                details={"changes": changed, **({"cleared_club": True} if body.clear_club else {})},
            )
        await db.commit()
    except (ValueError, Exception) as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    player = await admin_service.admin_get_player(db, player_id)
    return PlayerResponse.model_validate(player)


# ── Transfer fees (staff-entered last fees, market-v3) ───────────────────────


def _transfer_fee_response(t) -> AdminTransferFeeResponse:
    from app.players.last_fee import fee_gbp

    return AdminTransferFeeResponse(
        id=t.id,
        transfer_date=t.transfer_date,
        transfer_type=t.transfer_type,
        from_club=t.team_out_name,
        to_club=t.team_in_name,
        fee_display=t.fee_display,
        fee_gbp=fee_gbp(t.fee_display),
        vendor=t.vendor,
        fee_basis=t.fee_basis,
        source_note=t.source_note,
        source_url=t.source_url,
        entered_by_user_id=t.entered_by_user_id,
    )


@router.get("/players/{player_id}/transfer-fees", response_model=list[AdminTransferFeeResponse])
async def list_transfer_fees(
    player_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> list[AdminTransferFeeResponse]:
    """Every fee on record for a player, staff-entered and vendor rows alike,
    newest first — the figure the market-v3 anchor reads."""
    from app.players.models import Player, PlayerTransfer

    if await db.get(Player, player_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    rows = (await db.execute(
        select(PlayerTransfer)
        .where(PlayerTransfer.player_id == player_id)
        .order_by(PlayerTransfer.transfer_date.desc().nulls_last(),
                  PlayerTransfer.fetched_at.desc())
    )).scalars().all()
    return [_transfer_fee_response(t) for t in rows]


@router.post("/players/{player_id}/transfer-fees", response_model=AdminTransferFeeResponse,
             status_code=status.HTTP_201_CREATED)
async def add_transfer_fee(
    player_id: uuid.UUID,
    body: AdminTransferFeeCreateRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminTransferFeeResponse:
    """Record a fee the vendor missed or got wrong. Staff rows win over vendor
    rows for the same move, and the player is revalued at once."""
    from app.players.last_fee import format_fee_display
    from app.players.models import Player, PlayerTransfer
    from app.valuation import service as valuation_service

    player = await db.get(Player, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    transfer = PlayerTransfer(
        player_id=player.id,
        vendor="manual",
        transfer_date=body.transfer_date,
        transfer_type="Transfer",
        team_out_name=body.from_club,
        team_in_name=body.to_club,
        # The vendor's shape, so both fee parsers read it back unchanged.
        fee_display=format_fee_display(body.amount, body.currency),
        fee_basis=body.basis,
        source_note=body.source_note,
        source_url=body.source_url,
        entered_by_user_id=current_user.id,
    )
    try:
        db.add(transfer)
        await db.flush()
        await admin_audit.record(
            db, current_user, "player.transfer_fee_added", entity_type="player", entity_id=player.id,
            description=f"Recorded a transfer fee for {player.name}",
            details={"amount": body.amount, "currency": body.currency,
                     "transfer_date": body.transfer_date, "from": body.from_club,
                     "to": body.to_club, "basis": body.basis,
                     "source_note": body.source_note, "source_url": body.source_url},
        )
        await valuation_service.compute_and_store_valuation(db, player)
        await db.commit()
    except ValueError as exc:
        # The request is validated above; a ValueError is the valuation's own
        # refusal. Anything else is a fault, a 500, not the user's mistake.
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _transfer_fee_response(transfer)


@router.delete("/players/{player_id}/transfer-fees/{transfer_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_transfer_fee(
    player_id: uuid.UUID,
    transfer_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove a staff-entered fee (a mistake, or a better figure replaces it).
    Vendor rows are not ours to delete. Why is recorded, as for other staff
    corrections."""
    from app.players.last_fee import fee_gbp
    from app.players.models import Player, PlayerTransfer
    from app.valuation import service as valuation_service

    player = await db.get(Player, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    transfer = await db.get(PlayerTransfer, transfer_id)
    if transfer is None or transfer.player_id != player_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer not found")
    if transfer.vendor != "manual":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Only staff-entered fees can be removed")
    try:
        await admin_audit.record(
            db, current_user, "player.transfer_fee_removed", entity_type="player", entity_id=player.id,
            description=f"Removed a transfer fee for {player.name}",
            details={"transfer_date": transfer.transfer_date,
                     "from": transfer.team_out_name, "to": transfer.team_in_name,
                     "fee_display": transfer.fee_display, "fee_gbp": fee_gbp(transfer.fee_display),
                     "fee_basis": transfer.fee_basis, "source_note": transfer.source_note},
            reason=body.reason,
        )
        await db.delete(transfer)
        await db.flush()
        await valuation_service.compute_and_store_valuation(db, player)
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ── Sales (all statuses) ──────────────────────────────────────────────────────


@router.get("/sales")
async def list_all_sales(
    status: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    sales, total = await admin_service.admin_list_sales(
        db, status=status, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    return {
        "items": [SaleResponse.model_validate(s) for s in sales],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/sales/{sale_id}/cancel", response_model=SaleResponse)
async def cancel_sale(
    sale_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> SaleResponse:
    """Cancel an open sale as TransferEx staff. Same effect as the seller
    withdrawing it: every bidder's reservation and every linked offer's
    held budget is released, and the seller and buyers are told why."""
    from app.sales.service import get_sale_by_id
    from app.sales.router import _enrich_sale_response

    sale = await get_sale_by_id(db, sale_id)
    if sale is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found")
    try:
        await admin_service.admin_cancel_sale(db, sale, reason=body.reason)
        player = sale.player.name if sale.player else None
        await admin_audit.record(
            db, current_user, "sale.cancelled", entity_type="sale", entity_id=sale.id,
            description=f"Cancelled the sale of {player}" if player else "Cancelled a sale", reason=body.reason,
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    sale = await get_sale_by_id(db, sale_id)
    return _enrich_sale_response(sale)


# ── Deals (all) ───────────────────────────────────────────────────────────────


@router.get("/deals")
async def list_all_deals(
    status: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    deals, total = await admin_service.admin_list_deals(
        db, status=status, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    return {
        "items": [AdminDealResponse.model_validate(d) for d in deals],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ── World import ──────────────────────────────────────────────────────────────


@router.post(
    "/world/teams/{team_id}/import-club",
    response_model=AdminClubDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def import_world_team_as_club(
    team_id: uuid.UUID,
    body: ImportWorldTeamRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminClubDetailResponse:
    try:
        club = await admin_service.import_world_team_as_club(
            db,
            world_team_id=team_id,
            user_id=body.user_id,
            role=body.role,
            transfer_budget=body.transfer_budget,
            wage_budget=body.wage_budget,
        )
        await admin_audit.record(
            db, current_user, "club.imported", entity_type="club", entity_id=club.id,
            description=f"Imported {club.name} from API-Football", details={"world_team_id": team_id},
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    club = await admin_service.get_club_by_id(db, club.id)
    return AdminClubDetailResponse.model_validate(club)


@router.post("/world/teams/{team_id}/import-squad", response_model=ImportSquadResult)
async def import_world_team_squad(
    team_id: uuid.UUID,
    body: ImportSquadRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> ImportSquadResult:
    try:
        result = await admin_service.import_world_team_squad(
            db, world_team_id=team_id, club_id=body.club_id
        )
        await admin_audit.record(
            db, current_user, "club.squad_imported", entity_type="club", entity_id=body.club_id,
            description="Imported a squad from API-Football", details={"world_team_id": team_id, "result": result},
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return ImportSquadResult(**result)


# ── Offers (all) ──────────────────────────────────────────────────────────────


@router.get("/offers")
async def list_all_offers(
    status: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    offers, total = await admin_service.admin_list_offers(
        db, status=status, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )
    return {
        "items": [OfferResponse.model_validate(o) for o in offers],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/offers/{offer_id}/force-withdraw", response_model=OfferResponse)
async def force_withdraw_offer(
    offer_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> OfferResponse:
    """Withdraw an open offer as TransferEx staff. Same effect as the buyer
    withdrawing it (the reserved fee and wage are released); both clubs are
    told why."""
    from app.offers.service import get_offer_by_id

    offer = await get_offer_by_id(db, offer_id)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
    try:
        await admin_service.admin_force_withdraw_offer(db, offer, reason=body.reason)
        await admin_audit.record(
            db, current_user, "offer.withdrawn", entity_type="offer", entity_id=offer.id,
            description="Withdrew an offer", reason=body.reason,
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    offer = await get_offer_by_id(db, offer_id)
    return OfferResponse.model_validate(offer)


# ── Club staff ────────────────────────────────────────────────────────────────


@router.get("/clubs/{club_id}/staff", response_model=list[ClubStaffResponse])
async def list_club_staff(
    club_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> list[ClubStaffResponse]:
    staff = await admin_service.list_club_staff_with_users(db, club_id)
    return [ClubStaffResponse.model_validate(s) for s in staff]


@router.post(
    "/clubs/{club_id}/staff",
    response_model=StaffInvitationResult,
    status_code=status.HTTP_201_CREATED,
)
async def invite_club_staff(
    club_id: uuid.UUID,
    body: CreateStaffRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> StaffInvitationResult:
    """Invite someone to a club's staff, the same invitation the club's own
    Team page sends. They choose their password from the link; staff never
    set one. Emailed when email is set up, and returned to share by hand."""
    from app.clubs.models import StaffRole
    from app.config import settings
    from app.notifications.email import send_staff_invitation_email

    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    try:
        role = StaffRole(body.role)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown role: {body.role}")
    try:
        inv, raw = await clubs_service.create_staff_invitation(
            db, club_id=club.id, email=body.email, role=role, invited_by_user_id=current_user.id,
        )
        await admin_audit.record(
            db, current_user, "staff.invited", entity_type="club", entity_id=club.id,
            description=f"Invited {inv.email} to {club.name}'s staff as {role.value.replace('_', ' ').title()}",
        )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    accept_url = f"{settings.frontend_base_url}/accept-invite?token={raw}"
    emailed = bool(settings.smtp_host)
    if emailed:
        asyncio.create_task(send_staff_invitation_email(inv.email, club.name, role.value, accept_url))
    return StaffInvitationResult(email=inv.email, role=role.value, accept_url=accept_url,
                                 expires_at=inv.expires_at, emailed=emailed)


@router.post("/clubs/{club_id}/view-as", response_model=ViewAsResponse)
async def view_as_club(
    club_id: uuid.UUID,
    body: AdminReasonRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> ViewAsResponse:
    """See the app exactly as the club's owner does, for 30 minutes, without
    being able to change anything. For support ("why can't I…"). Needs a
    reason, and is audited: looking at a club's private data is itself an
    action worth a record."""
    from app.auth import service as auth_service

    club = await admin_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    owner = await db.get(User, club.user_id)
    if owner is None or not owner.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This club's owner account is not active")
    token, expires_at = auth_service.create_view_as_token(owner.id, owner.email, staff_user_id=current_user.id)
    await admin_audit.record(
        db, current_user, "club.viewed_as", entity_type="club", entity_id=club.id,
        description=f"Viewed TransferEx as {club.name} (read-only)", reason=body.reason,
        details={"expires_at": expires_at},
    )
    await db.commit()
    return ViewAsResponse(access_token=token, expires_at=expires_at, club_name=club.name)


@router.patch("/clubs/{club_id}/staff/{staff_id}", response_model=ClubStaffResponse)
async def update_club_staff(
    club_id: uuid.UUID,
    staff_id: uuid.UUID,
    body: UpdateStaffRoleRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> ClubStaffResponse:
    staff = await admin_service.get_staff_by_id(db, staff_id)
    if staff is None or staff.club_id != uuid.UUID(str(club_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff not found")

    try:
        old_role = staff.role
        staff = await admin_service.update_staff_role(db, staff, body.role)
        await admin_audit.record(
            db, current_user, "staff.role_changed", entity_type="club", entity_id=club_id,
            description=f"Changed a staff member's role to {body.role}",
            details={"staff_id": staff.id, "user_id": staff.user_id, "changes": {"role": [old_role, staff.role]}},
        )
        await db.commit()
        await db.refresh(staff)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    staff = await admin_service.get_staff_by_id(db, staff.id)
    return ClubStaffResponse.model_validate(staff)


@router.delete("/clubs/{club_id}/staff/{staff_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_club_staff(
    club_id: uuid.UUID,
    staff_id: uuid.UUID,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> None:
    staff = await admin_service.get_staff_by_id(db, staff_id)
    if staff is None or staff.club_id != uuid.UUID(str(club_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff not found")

    await admin_audit.record(
        db, current_user, "staff.removed", entity_type="club", entity_id=club_id,
        description="Removed a staff member", details={"staff_id": staff.id, "user_id": staff.user_id, "role": staff.role},
    )
    await admin_service.delete_staff(db, staff)
    await db.commit()


# ── System stats ──────────────────────────────────────────────────────────────


@router.get("/stats", response_model=AdminStatsResponse)
async def system_stats(
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> AdminStatsResponse:
    stats = await admin_service.get_system_stats(db)
    return AdminStatsResponse(**stats)


# ── Activity feed ──────────────────────────────────────────────────────────────


@router.get("/activity", response_model=list[ActivityItem])
async def activity_feed(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> list[ActivityItem]:
    items = await admin_service.get_activity_feed(db, limit=limit)
    return [ActivityItem(**item) for item in items]


# ── Broadcast notification ─────────────────────────────────────────────────────


@router.post("/notifications/broadcast", response_model=BroadcastResponse)
async def broadcast_notification(
    body: BroadcastRequest,
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> BroadcastResponse:
    count = await admin_service.broadcast_notification(db, message=body.message, link=body.link)
    await admin_audit.record(
        db, current_user, "broadcast.sent", entity_type="user", entity_id=current_user.id,
        description=f"Sent a broadcast to {count} users", details={"message": body.message, "link": body.link, "recipients": count},
    )
    await db.commit()
    return BroadcastResponse(recipients=count)


# ── Health check ───────────────────────────────────────────────────────────────


@router.get("/health", response_model=HealthReport)
async def health_check(
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> HealthReport:
    report = await admin_service.get_health_report(db)
    services, jobs = await admin_service.get_services_and_jobs(db)
    return HealthReport(**report, services=services, jobs=jobs)


# ── Player invitations for free agents (migration 0083) ──────────────────────
# A free agent has no club to invite him, so TransferEx staff can (as can his
# agent, from the agent side).


@router.post("/player-invitations", response_model=PlayerInvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_free_agent(
    body: PlayerInvitationCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superuser),
):
    from app.audit import service as audit_service

    try:
        inv, raw_token = await clubs_service.create_player_invitation(
            db, player_id=body.player_id, email=body.email, invited_by_user_id=current_user.id, by_staff=True,
        )
        await audit_service.emit(
            db, entity_type="PLAYER", entity_id=inv.player_id, action="PLAYER_INVITED",
            actor_user_id=current_user.id, payload={"email": inv.email, "by": "STAFF"},
            description="TransferEx invited the free agent to TransferEx",
        )
        await db.commit()
    except LookupError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    resp = PlayerInvitationResponse.model_validate(inv)
    resp.accept_url = await clubs_service.send_player_invitation(db, inv, raw_token)
    return resp


@router.get("/players/{player_id}/account", response_model=PlayerAccountStatusResponse)
async def player_account_status(
    player_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    """Any player's account status and latest invitation, whoever sent it."""
    from app.players import service as players_service

    invitations = await clubs_service.list_player_invitations(db, staff=True, player_id=player_id)
    return PlayerAccountStatusResponse(
        has_account=await players_service.player_has_account(db, player_id),
        invitation=PlayerInvitationResponse.model_validate(invitations[0]) if invitations else None,
    )


@router.get("/player-invitations", response_model=list[PlayerInvitationResponse])
async def list_free_agent_invitations(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    """Staff-sent invitations (clubs' and agents' are theirs to manage)."""
    from app.clubs.models import PlayerInvitation
    from app.players.models import Player

    rows = (await db.execute(
        select(PlayerInvitation, Player.name).join(Player, Player.id == PlayerInvitation.player_id)
        .where(PlayerInvitation.club_id.is_(None), PlayerInvitation.agent_id.is_(None))
        .order_by(PlayerInvitation.created_at.desc()).limit(200)
    )).all()
    out = []
    for inv, name in rows:
        r = PlayerInvitationResponse.model_validate(inv)
        r.player_name = name
        out.append(r)
    return out


@router.post("/player-invitations/{invitation_id}/revoke", response_model=PlayerInvitationResponse)
async def revoke_free_agent_invitation(
    invitation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    try:
        inv = await clubs_service.revoke_player_invitation(db, invitation_id=invitation_id, staff=True)
        await db.commit()
    except LookupError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return PlayerInvitationResponse.model_validate(inv)


# ── Audit log (admin panel page and Excel export) ────────────────────────────


def _audit_filters(
    q: str | None = Query(None, max_length=200),
    action: str | None = Query(None, max_length=100),
    entity_type: str | None = Query(None, max_length=50),
    actor_id: uuid.UUID | None = Query(None),
    entity_id: uuid.UUID | None = Query(None),
    admin_only: bool = Query(False),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
):
    from app.admin.audit_log import AuditFilters

    return AuditFilters(q=q, action=action, entity_type=entity_type, actor_id=actor_id, entity_id=entity_id,
                        admin_only=admin_only, date_from=date_from, date_to=date_to)


@router.get("/audit-log")
async def audit_log(
    filters=Depends(_audit_filters),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Every audit event, newest first, with who did it and why."""
    from app.admin.audit_log import list_events

    items, total = await list_events(db, filters, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/audit-log/facets")
async def audit_log_facets(
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The actions and entity types present, for the page's filters."""
    from app.admin.audit_log import facets

    return await facets(db)


@router.get("/audit-log/export.xlsx")
async def audit_log_export(
    filters=Depends(_audit_filters),
    current_user: User = Depends(get_current_superuser),
    db: AsyncSession = Depends(get_db),
):
    """The filtered log as an Excel workbook (up to 50,000 rows). The export
    is itself recorded: who took a copy of the log, and of what."""
    from datetime import datetime, timezone

    from fastapi.responses import Response

    from app.admin.audit_log import export_xlsx

    data, rows, truncated = await export_xlsx(db, filters, exported_by=current_user.email)
    await admin_audit.record(
        db, current_user, "audit_log.exported", entity_type="user", entity_id=current_user.id,
        description=f"Exported {rows:,} audit log {'row' if rows == 1 else 'rows'} to Excel",
        details={"filters": dict(filters.describe()), "rows": rows, "truncated": truncated},
    )
    await db.commit()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="transferex-audit-log-{stamp}.xlsx"'},
    )
