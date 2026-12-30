import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.clubs import facts as club_facts, service as clubs_service
from app.clubs.capabilities import (
    Capability,
    capabilities_for_role,
    ensure_club_capability,
    require_club_capability,
)
from app.clubs.facts import ClubFacts
from app.clubs.schemas import (
    ClubMembershipResponse,
    ClubPublicResponse,
    ClubResponse,
    ClubStaffInvitationResponse,
    ClubStaffMemberResponse,
    ClubUpdateRequest,
    CommitmentsResponse,
    PlayerAccountStatusResponse,
    PlayerInvitationCreateRequest,
    PlayerInvitationResponse,
    PlayerSearchViewCreateRequest,
    PlayerSearchViewResponse,
    PlayerSearchViewUpdateRequest,
    StaffInviteRequest,
    StaffInviteResponse,
    StaffRoleUpdateRequest,
    TeamResponse,
)
from app.common.schemas import Paginated
from app.database import get_db
from app.deps import get_optional_user
from app.players import service as players_service
from app.players.schemas import ActiveDealStub, ContractResponse, PlayerDetailResponse

router = APIRouter(tags=["clubs"])


@router.get("/me", response_model=ClubResponse)
async def get_my_club(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClubResponse:
    club, my_role = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    return ClubResponse.model_validate(club).model_copy(update={"my_role": my_role})


@router.get("/me/membership", response_model=ClubMembershipResponse)
async def get_my_membership(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClubMembershipResponse:
    """TRA-151 (D3): role + capability list for the caller's club membership.
    The frontend gates every club action button on this — capability logic is
    never duplicated client-side."""
    club, role = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No club membership")
    return ClubMembershipResponse(
        club=ClubPublicResponse.model_validate(club),
        role=role,
        capabilities=[c.value for c in capabilities_for_role(role)],
    )


@router.patch("/me", response_model=ClubResponse)
async def update_my_club(
    body: ClubUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClubResponse:
    club, my_role = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    # TRA-151: CLUB_ADMIN — owner and sporting director may edit club details.
    await ensure_club_capability(db, current_user, Capability.CLUB_ADMIN)
    updates = body.model_dump(exclude_none=True)
    # The colours can be removed: "" clears one (update_club skips None, so
    # it's set here). Every other field keeps ignoring None and "".
    for field in ("brand_primary", "brand_secondary"):
        if updates.get(field) == "":
            del updates[field]
            setattr(club, field, None)
    await clubs_service.update_club(db, club, **updates)
    await db.commit()
    await db.refresh(club)
    return ClubResponse.model_validate(club).model_copy(update={"my_role": my_role})


@router.get("", response_model=Paginated[ClubPublicResponse])
async def list_clubs(
    search: str | None = Query(None),
    country: str | None = Query(None),
    league_name: str | None = Query(None),
    sort_by: str = Query("name"),
    sort_dir: str = Query("asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> Paginated[ClubPublicResponse]:
    clubs, total = await clubs_service.list_clubs(
        db,
        search=search,
        page=page,
        page_size=page_size,
        country=country,
        league_name=league_name,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return Paginated(
        items=[ClubPublicResponse.model_validate(c) for c in clubs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/leagues", response_model=list[str])
async def list_club_leagues(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[str]:
    """The domestic leagues clubs on TransferEx play in, A–Z — for a listing's
    "exclude leagues" picker. Cups and European competitions are left out."""
    return await clubs_service.list_domestic_leagues(db)


@router.get("/{club_id}", response_model=ClubPublicResponse)
async def get_club(club_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> ClubPublicResponse:
    club = await clubs_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    return ClubPublicResponse.model_validate(club)


@router.get("/{club_id}/facts", response_model=ClubFacts)
async def get_club_facts(
    club_id: uuid.UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> ClubFacts:
    """Contracts ending, regulars, and who has come and gone. For clubs' own
    staff: visitors, agents and players don't see contract dates."""
    viewer = await clubs_service.get_club_for_user(db, current_user.id)
    if viewer is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a club's own staff can see this.")
    club = await clubs_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")
    return ClubFacts(facts=await club_facts.for_club(db, club, own=viewer.id == club.id))


class _PlayerFlagsBody(BaseModel):
    open_to_offers: bool | None = None
    club_valuation: Decimal | None = None  # club's internal valuation; None clears it


@router.patch("/me/players/{player_id}", response_model=PlayerDetailResponse)
async def update_my_club_player(
    player_id: uuid.UUID,
    body: _PlayerFlagsBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    # TRA-151: squad-posture edits (open_to_offers, valuation) are market actions.
    _write: User = Depends(require_club_capability(Capability.MARKET_WRITE)),
) -> PlayerDetailResponse:
    """Update player flags or internal valuation for a player in the current user's club."""
    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")

    # Allow if player was created by this user, has an active contract with this club,
    # or is currently assigned to this club (e.g. admin-imported without a contract row)
    active_contract = next(
        (c for c in player.contracts if c.is_active and str(c.club_id) == str(club.id)),
        None,
    )
    in_squad = player.current_club_id is not None and str(player.current_club_id) == str(club.id)
    if player.created_by_user_id != current_user.id and active_contract is None and not in_squad:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Player not in your squad")

    # "Open to offers" is no longer a switch of its own: a player is available
    # when he is listed (sales/service.sync_listed_flag). The field is still
    # accepted so an old client gets a reason rather than a silent no-op.
    if body.open_to_offers is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Players are made available by listing them — list him, or withdraw his listing.",
        )

    # Player-level flags
    player_updates = body.model_dump(exclude_none=True, exclude={"club_valuation"})
    if player_updates:
        await players_service.update_player(db, player, **player_updates)

    # Contract-level valuation (use exclude_unset so explicit null clears the field)
    if "club_valuation" in body.model_fields_set:
        if active_contract is not None:
            active_contract.club_valuation = body.club_valuation
        elif in_squad:
            # Player in squad with no formal contract row — cannot store valuation
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Player has no active contract row; valuation cannot be stored",
            )

    await db.commit()
    await db.refresh(player)

    data = PlayerDetailResponse.model_validate(player)
    if active_contract:
        await db.refresh(active_contract)
        data.active_contract = ContractResponse.model_validate(active_contract)
    return data


# ── Team management (TRA-86, all TEAM_MANAGE) ────────────────────────────────

_team_manage = require_club_capability(Capability.TEAM_MANAGE)


async def _get_my_club_or_403(db: AsyncSession, user: User):
    club = await clubs_service.get_club_for_user(db, user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    return club


def _staff_member_response(staff) -> ClubStaffMemberResponse:
    return ClubStaffMemberResponse(
        id=staff.id,
        user_id=staff.user_id,
        email=staff.user.email if staff.user else "",
        name=staff.user.full_name if staff.user else None,
        is_lite_contact=staff.is_lite_contact,
        role=staff.role,
        created_at=staff.created_at,
    )


@router.get("/me/staff", response_model=TeamResponse)
async def get_my_team(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _manage: User = Depends(_team_manage),
) -> TeamResponse:
    """Active staff + live pending invitations, in one payload."""
    club = await _get_my_club_or_403(db, current_user)
    staff = await clubs_service.list_club_staff(db, club.id)
    invitations = await clubs_service.list_pending_invitations(db, club.id)
    return TeamResponse(
        staff=[_staff_member_response(s) for s in staff],
        invitations=[ClubStaffInvitationResponse.model_validate(i) for i in invitations],
    )


@router.post("/me/staff/invitations", response_model=StaffInviteResponse, status_code=status.HTTP_201_CREATED)
async def invite_staff(
    body: StaffInviteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _manage: User = Depends(_team_manage),
) -> StaffInviteResponse:
    """Invite a staff member by email + role. The accept URL is returned exactly
    once here (and emailed, when SMTP is configured) — the token is never stored."""
    import asyncio

    from app.audit import service as audit_service
    from app.config import settings
    from app.notifications.email import send_staff_invitation_email

    club = await _get_my_club_or_403(db, current_user)
    try:
        invitation, raw_token = await clubs_service.create_staff_invitation(
            db,
            club_id=club.id,
            email=body.email,
            role=body.role,
            invited_by_user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    accept_url = f"{settings.frontend_base_url}/accept-invite?token={raw_token}"
    await audit_service.emit(
        db,
        entity_type="CLUB",
        entity_id=club.id,
        action="STAFF_INVITED",
        actor_user_id=current_user.id,
        payload={"email": invitation.email, "role": invitation.role.value},
        description=f"Invited {invitation.email} as {invitation.role.value}",
    )
    await db.commit()
    await db.refresh(invitation)

    asyncio.create_task(
        send_staff_invitation_email(invitation.email, club.name, invitation.role.value, accept_url)
    )
    return StaffInviteResponse(
        invitation=ClubStaffInvitationResponse.model_validate(invitation),
        accept_url=accept_url,
    )


@router.delete("/me/staff/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_staff_invitation(
    invitation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _manage: User = Depends(_team_manage),
) -> None:
    from app.audit import service as audit_service

    club = await _get_my_club_or_403(db, current_user)
    invitation = await clubs_service.get_invitation_by_id(db, invitation_id, club.id)
    if invitation is None or invitation.accepted_at is not None or invitation.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    await clubs_service.revoke_invitation(db, invitation)
    await audit_service.emit(
        db,
        entity_type="CLUB",
        entity_id=club.id,
        action="STAFF_INVITATION_REVOKED",
        actor_user_id=current_user.id,
        payload={"email": invitation.email},
        description=f"Revoked invitation for {invitation.email}",
    )
    await db.commit()


@router.patch("/me/staff/{staff_id}", response_model=ClubStaffMemberResponse)
async def change_staff_role(
    staff_id: uuid.UUID,
    body: StaffRoleUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _manage: User = Depends(_team_manage),
) -> ClubStaffMemberResponse:
    from app.audit import service as audit_service

    club = await _get_my_club_or_403(db, current_user)
    staff = await clubs_service.get_staff_with_user(db, staff_id, club.id)
    if staff is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff member not found")
    old_role = staff.role.value
    await clubs_service.update_club_staff_role(db, staff, body.role)
    await audit_service.emit(
        db,
        entity_type="CLUB",
        entity_id=club.id,
        action="STAFF_ROLE_CHANGED",
        actor_user_id=current_user.id,
        payload={"staff_user_id": str(staff.user_id), "from": old_role, "to": body.role.value},
        description=f"Changed {staff.user.display_label if staff.user else staff.user_id} from {old_role} to {body.role.value}",
    )
    await db.commit()
    await db.refresh(staff)
    return _staff_member_response(staff)


class _LiteContactBody(BaseModel):
    on: bool


@router.put("/me/staff/{staff_id}/lite-contact", response_model=ClubStaffMemberResponse)
async def set_lite_contact(
    staff_id: uuid.UUID,
    body: _LiteContactBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _manage: User = Depends(_team_manage),
) -> ClubStaffMemberResponse:
    """Lite's "Ask {name}" goes to this person (one per club). Turning it on
    for one member turns it off for the others."""
    from sqlalchemy import update

    from app.audit import service as audit_service
    from app.clubs.models import ClubStaff

    club = await _get_my_club_or_403(db, current_user)
    staff = await clubs_service.get_staff_with_user(db, staff_id, club.id)
    if staff is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff member not found")
    if body.on:
        await db.execute(update(ClubStaff).where(ClubStaff.club_id == club.id).values(is_lite_contact=False))
    staff.is_lite_contact = body.on
    await audit_service.emit(
        db, entity_type="CLUB", entity_id=club.id, action="LITE_CONTACT_SET", actor_user_id=current_user.id,
        payload={"staff_user_id": str(staff.user_id), "on": body.on},
        description=(f"Made {staff.user.display_label} the team contact" if body.on
                     else f"{staff.user.display_label} is no longer the team contact") if staff.user else "Changed the team contact",
    )
    await db.commit()
    await db.refresh(staff)
    return _staff_member_response(staff)


@router.delete("/me/staff/{staff_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_staff_member(
    staff_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _manage: User = Depends(_team_manage),
) -> None:
    """D10: removal deletes the membership row and deactivates the user account —
    their very next request 401s, live token or not."""
    from app.audit import service as audit_service

    club = await _get_my_club_or_403(db, current_user)
    staff = await clubs_service.get_staff_with_user(db, staff_id, club.id)
    if staff is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff member not found")
    staff_email = staff.user.email if staff.user else str(staff.user_id)
    staff_label = staff.user.display_label if staff.user else staff_email
    staff_user_id = staff.user_id
    await clubs_service.remove_club_staff(db, staff)
    await audit_service.emit(
        db,
        entity_type="CLUB",
        entity_id=club.id,
        action="STAFF_REMOVED",
        actor_user_id=current_user.id,
        payload={"staff_user_id": str(staff_user_id), "email": staff_email},
        description=f"Removed {staff_label} from the team",
    )
    await db.commit()


# ── Player search views ───────────────────────────────────────────────────────

@router.get("/me/search-views", response_model=list[PlayerSearchViewResponse])
async def list_search_views(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PlayerSearchViewResponse]:
    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        return []
    views = await clubs_service.list_search_views(db, club.id)
    return [PlayerSearchViewResponse.model_validate(v) for v in views]


_scouting_write = require_club_capability(Capability.SCOUTING_WRITE)


@router.post("/me/search-views", response_model=PlayerSearchViewResponse, status_code=status.HTTP_201_CREATED)
async def create_search_view(
    body: PlayerSearchViewCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_scouting_write),
) -> PlayerSearchViewResponse:
    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    view = await clubs_service.create_search_view(
        db, club_id=club.id, name=body.name, filters=body.filters, is_default=body.is_default
    )
    await db.commit()
    await db.refresh(view)
    return PlayerSearchViewResponse.model_validate(view)


@router.patch("/me/search-views/{view_id}", response_model=PlayerSearchViewResponse)
async def update_search_view(
    view_id: uuid.UUID,
    body: PlayerSearchViewUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_scouting_write),
) -> PlayerSearchViewResponse:
    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    view = await clubs_service.get_search_view(db, view_id, club.id)
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="View not found")
    view = await clubs_service.update_search_view(
        db, view, name=body.name, filters=body.filters, is_default=body.is_default
    )
    await db.commit()
    await db.refresh(view)
    return PlayerSearchViewResponse.model_validate(view)


@router.delete("/me/search-views/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_search_view(
    view_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_scouting_write),
) -> None:
    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    view = await clubs_service.get_search_view(db, view_id, club.id)
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="View not found")
    await clubs_service.delete_search_view(db, view)
    await db.commit()


@router.get("/{club_id}/players", response_model=Paginated[PlayerDetailResponse])
async def get_club_squad(
    club_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> Paginated[PlayerDetailResponse]:
    club = await clubs_service.get_club_by_id(db, club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Club not found")

    from app.deals import service as deals_service

    viewer_club_id: uuid.UUID | None = None
    is_staff = bool(current_user and current_user.is_superuser)
    if current_user is not None and not is_staff:
        viewer_club = await clubs_service.get_club_for_user(db, current_user.id)
        if viewer_club is not None:
            viewer_club_id = viewer_club.id

    players, total = await players_service.list_club_squad(
        db,
        club_id=club_id,
        is_authenticated=current_user is not None,
        page=page,
        page_size=page_size,
        viewer_club_id=viewer_club_id,
        is_staff=is_staff,
    )

    player_ids = [p.id for p in players]
    deal_map = await deals_service.get_active_deals_for_players(db, player_ids)

    from app.loans.models import LoanStatus, PlayerLoan
    from app.players.schemas import ActiveLoanStub
    from sqlalchemy.orm import selectinload

    loan_map = {}
    if player_ids:
        loan_rows = (
            await db.execute(
                select(PlayerLoan)
                .where(PlayerLoan.player_id.in_(player_ids), PlayerLoan.status == LoanStatus.ACTIVE)
                .options(
                    selectinload(PlayerLoan.parent_club),
                    selectinload(PlayerLoan.loanee_club),
                    selectinload(PlayerLoan.parent_world_team),
                    selectinload(PlayerLoan.loanee_world_team),
                )
            )
        ).scalars().all()
        loan_map = {ln.player_id: ln for ln in loan_rows}

    items = []
    for player in players:
        data = PlayerDetailResponse.model_validate(player)
        active = next((c for c in player.contracts if c.is_active), None)
        # TX-20: the viewer's club was looked up once above; don't repeat it per player.
        data.active_contract = await players_service.contract_for_viewer(
            db, current_user, active, viewer_club_id=viewer_club_id)
        deal = deal_map.get(uuid.UUID(str(player.id)))
        if deal:
            data.active_deal = await deals_service.active_deal_stub_for_viewer(
                db, deal, current_user, viewer_club_id=viewer_club_id, viewer_club_known=True)
        loan = loan_map.get(uuid.UUID(str(player.id)))
        if loan:
            data.active_loan = ActiveLoanStub.model_validate(loan)
        items.append(data)

    return Paginated(items=items, total=total, page=page, page_size=page_size)


# ── Expiring contracts ────────────────────────────────────────────────────────

class ExpiringContractItem(BaseModel):
    player_id: str
    player_name: str
    position: str | None
    end_date: date
    days_remaining: int


# B6: matches SquadRail.tsx's existing window boundaries so a later frontend
# migration onto this endpoint is a like-for-like swap.
_CONTRACT_CLIFF_WINDOWS = [
    ("Under 6 months", 0, 183),
    ("6–12 months", 183, 365),
    ("12–24 months", 365, 730),
]


class ContractCliffWindow(BaseModel):
    label: str
    count: int
    value_at_risk: Decimal


class ContractCliffResponse(BaseModel):
    windows: list[ContractCliffWindow]


@router.get("/me/expiring-contracts", response_model=list[ExpiringContractItem])
async def get_expiring_contracts(
    within_days: int = Query(default=180, ge=30, le=365),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Squad players whose active contracts expire within `within_days` days."""
    from app.players.models import Contract, Player

    # Owner-or-staff: club data reads come with membership (TRA-151).
    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")

    cutoff = date.today() + timedelta(days=within_days)

    result = await db.execute(
        select(Player, Contract)
        .join(Contract, Contract.player_id == Player.id)
        .where(
            Player.current_club_id == club.id,
            Contract.is_active == True,  # noqa: E712
            Contract.end_date.is_not(None),
            Contract.end_date <= cutoff,
        )
        .order_by(Contract.end_date.asc())
    )
    rows = result.all()
    today = date.today()
    return [
        ExpiringContractItem(
            player_id=str(player.id),
            player_name=player.name,
            position=player.position,
            end_date=contract.end_date,
            days_remaining=(contract.end_date - today).days,
        )
        for player, contract in rows
    ]


# ── Commitment breakdown ──────────────────────────────────────────────────────


@router.get("/me/commitments", response_model=CommitmentsResponse)
async def get_commitments(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """B5: row-level attribution of this club's committed/reserved budget."""
    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")

    items = await clubs_service.get_commitments(db, club.id)
    finance = club.finance
    return CommitmentsResponse(
        items=items,
        total_transfer_reserved=finance.transfer_reserved,
        total_wage_reserved_weekly=finance.wage_reserved_weekly,
        total_transfer_committed=finance.transfer_committed,
        total_wage_committed_weekly=finance.wage_committed_weekly,
    )


# ── Contract cliff (windowed) ─────────────────────────────────────────────────


@router.get("/me/contract-cliff", response_model=ContractCliffResponse)
async def get_contract_cliff(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """B6: windowed expiry aggregation with value-at-risk per window — a
    separate endpoint alongside (not replacing) /me/expiring-contracts, whose
    bare-array response shape is already consumed by DashboardPage.tsx and
    must not change. value_at_risk uses each player's latest fair-value model
    valuation where one exists, falling back to the legacy Player.market_value
    field only for players not yet covered by the model.
    """
    from app.players.models import Contract, Player
    from app.valuation import service as valuation_service

    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")

    today = date.today()
    cutoff = today + timedelta(days=_CONTRACT_CLIFF_WINDOWS[-1][2])

    result = await db.execute(
        select(Player, Contract)
        .join(Contract, Contract.player_id == Player.id)
        .where(
            Player.current_club_id == club.id,
            Contract.is_active == True,  # noqa: E712
            Contract.end_date.is_not(None),
            Contract.end_date <= cutoff,
        )
    )
    rows = result.all()
    valuations = await valuation_service.get_latest_valuations(db, [player.id for player, _ in rows])

    windows = []
    for label, start_days, end_days in _CONTRACT_CLIFF_WINDOWS:
        window_rows = [
            (player, contract)
            for player, contract in rows
            if start_days <= (contract.end_date - today).days < end_days
        ]
        value_at_risk = Decimal("0")
        for player, _contract in window_rows:
            valuation = valuations.get(player.id)
            if valuation is not None:
                value_at_risk += valuation.fair_value
            elif player.market_value is not None:
                value_at_risk += player.market_value
        windows.append(
            ContractCliffWindow(label=label, count=len(window_rows), value_at_risk=value_at_risk)
        )

    return ContractCliffResponse(windows=windows)


# ── Player invitations (migration 0082) ──────────────────────────────────────
# Players join by invitation from the club that owns them; TEAM_MANAGE, as for
# inviting staff, because it brings a person onto the platform for the club.


@router.get("/me/players/{player_id}/account", response_model=PlayerAccountStatusResponse)
async def get_player_account_status(
    player_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Whether one of our players has an account, and his latest invitation."""
    from app.players.models import Player

    club = await _get_my_club_or_403(db, current_user)
    player = (await db.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if player is None or await players_service.get_owning_club_id(db, player) != club.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    invitations = await clubs_service.list_player_invitations(db, club_id=club.id, player_id=player_id)
    return PlayerAccountStatusResponse(
        has_account=await players_service.player_has_account(db, player_id),
        invitation=PlayerInvitationResponse.model_validate(invitations[0]) if invitations else None,
    )


@router.post("/me/player-invitations", response_model=PlayerInvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_player(
    body: PlayerInvitationCreateRequest,
    current_user: User = Depends(get_current_user),
    _manage: User = Depends(_team_manage),
    db: AsyncSession = Depends(get_db),
):
    """Invite one of our players to create his account. The accept link is
    emailed, and returned once here so it can be passed on by hand."""
    from app.audit import service as audit_service

    club = await _get_my_club_or_403(db, current_user)
    try:
        inv, raw_token = await clubs_service.create_player_invitation(
            db, club_id=club.id, player_id=body.player_id, email=body.email, invited_by_user_id=current_user.id,
        )
        await audit_service.emit(
            db, entity_type="PLAYER", entity_id=inv.player_id, action="PLAYER_INVITED",
            actor_user_id=current_user.id, payload={"email": inv.email},
            description=f"{club.name} invited the player to TransferEx",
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


@router.post("/me/player-invitations/{invitation_id}/revoke", response_model=PlayerInvitationResponse)
async def revoke_player_invitation(
    invitation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    _manage: User = Depends(_team_manage),
    db: AsyncSession = Depends(get_db),
):
    club = await _get_my_club_or_403(db, current_user)
    try:
        inv = await clubs_service.revoke_player_invitation(db, club_id=club.id, invitation_id=invitation_id)
        await db.commit()
    except LookupError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return PlayerInvitationResponse.model_validate(inv)


# ── Check your squad (Phase 1) ────────────────────────────────────────────────


class _SquadConfirmBody(BaseModel):
    start_date: date | None = None
    end_date: date
    wage_weekly: Decimal = Field(gt=0)
    club_valuation: Decimal | None = Field(default=None, ge=0)


@router.get("/me/squad-check")
async def get_squad_check(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Each squad player's contract, wage and valuation, and what's missing.
    Wages are the club's own figures, so this is for the club's people only."""
    from app.clubs import squad_check

    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    return await squad_check.check(db, club.id)


@router.post("/me/squad-check/{player_id}/confirm")
async def confirm_squad_player(
    player_id: uuid.UUID,
    body: _SquadConfirmBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    # Contract dates and wages are the club's books: owner and sporting director.
    _admin: User = Depends(require_club_capability(Capability.CLUB_ADMIN)),
) -> dict:
    """Confirm (or correct) a player's contract, wage and valuation. Creates the
    contract when he's in the squad without one."""
    from app.audit import service as audit_service
    from app.clubs import squad_check

    club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")
    try:
        contract, changes = await squad_check.confirm(
            db, club.id, player_id, current_user.id, start_date=body.start_date, end_date=body.end_date,
            wage_weekly=body.wage_weekly, club_valuation=body.club_valuation,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    player = await players_service.get_player_by_id(db, player_id)
    await audit_service.emit(
        db, entity_type="PLAYER", entity_id=player_id, action="SQUAD_CONTRACT_CONFIRMED",
        actor_user_id=current_user.id, payload={"club_id": str(club.id), "changes": changes},
        description=f"{current_user.display_label} confirmed {player.name if player else 'a player'}'s contract"
        + (" (created it)" if changes.get("contract") == "created" else ""),
    )
    await db.commit()
    result = await squad_check.check(db, club.id)
    return next(p for p in result["players"] if str(p["player_id"]) == str(player_id))
