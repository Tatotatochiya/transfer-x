import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.common.schemas import Paginated
from app.database import get_db
from app.deps import get_buyer_user, get_current_user, get_current_player_profile, get_optional_user, get_seller_user
from app.clubs.capabilities import Capability, require_club_capability
from app.players import service as players_service
from app.players.models import PlayerPosition, PlayerStatus, PlayerVisibility
from app.players.schemas import (
    ActiveDealStub,
    ActiveLoanStub,
    ContractCreateRequest,
    ContractResponse,
    MarketPlayerResponse,
    PlayerCreateRequest,
    PlayerDetailResponse,
    PlayerResponse,
    PlayerTransferResponse,
    PlayerInjuryResponse,
    PlayerUpdateRequest,
)
from app.sales.schemas import DealStubResponse
from app.world.schemas import BringInStatus

router = APIRouter(tags=["players"])

# TRA-151: squad management (create/edit players, contracts) is a market action.
_market_write = require_club_capability(Capability.MARKET_WRITE)


async def _viewer_wage_remaining(db: AsyncSession, current_user: User | None) -> Decimal | None:
    """B4: the viewing club's remaining weekly wage room, or None if the
    viewer isn't an authenticated club account (agent/player/anonymous)."""
    if current_user is None:
        return None
    from app.clubs import service as clubs_service

    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None or club.finance is None:
        return None
    return club.finance.wage_remaining_weekly


# ── Player market (public / optional auth) ────────────────────────────────────


@router.get("/market", response_model=Paginated[MarketPlayerResponse])
async def player_market(
    position: PlayerPosition | None = Query(None),
    status: PlayerStatus | None = Query(None),
    open_to_offers: bool | None = Query(None),
    buyable: bool | None = Query(None),
    divisions: str | None = Query(None, description="Comma-separated: premier_league, championship, league_one, league_two, other"),
    search: str | None = Query(None),
    min_age: int | None = Query(None, ge=14, le=50),
    max_age: int | None = Query(None, ge=14, le=50),
    nationality: str | None = Query(None),
    club_search: str | None = Query(None),
    min_goals: int | None = Query(None, ge=0),
    min_assists: int | None = Query(None, ge=0),
    min_appearances: int | None = Query(None, ge=0),
    min_avg_rating: float | None = Query(None, ge=0, le=10),
    min_form_score: float | None = Query(None, ge=0, le=100),
    min_market_value: Decimal | None = Query(None, ge=0),
    max_market_value: Decimal | None = Query(None, ge=0),
    contract_expiry_within_months: int | None = Query(None, ge=1, le=36),
    min_price: Decimal | None = Query(None, ge=0, description="What he would cost here, in £: asking price, else the fee model; a free agent is 0"),
    max_price: Decimal | None = Query(None, ge=0),
    sort_by: str = Query("name", pattern="^(name|age|goals|assists|appearances|avg_rating|form_score|value|price)$"),
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> Paginated[MarketPlayerResponse]:
    from app.world import divisions as division_keys

    try:
        division_list = division_keys.parse(divisions)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))  # `status` here is the query parameter
    players, total = await players_service.list_market_players(
        db,
        is_authenticated=current_user is not None,
        position=position.value if position else None,
        status=status.value if status else None,
        open_to_offers=open_to_offers,
        buyable=buyable,
        divisions=division_list,
        search=search,
        min_age=min_age,
        max_age=max_age,
        nationality=nationality,
        club_search=club_search,
        min_goals=min_goals,
        min_assists=min_assists,
        min_appearances=min_appearances,
        min_avg_rating=min_avg_rating,
        min_form_score=min_form_score,
        min_market_value=min_market_value,
        max_market_value=max_market_value,
        contract_expiry_within_months=contract_expiry_within_months,
        min_price=min_price,
        max_price=max_price,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
    # B4: one club lookup for the whole page, not per row (TRA-92's own batch
    # discipline) — wage_fit stays null for non-club viewers or players with
    # no prospective wage figure to compare.
    wage_remaining = await _viewer_wage_remaining(db, current_user)
    # One listing lookup for the page too, for signed-in viewers (as /sales).
    listings = await players_service.open_listing_terms(
        db, players, viewer_club_id=await players_service.viewer_club_id_for(db, current_user),
    ) if current_user is not None else {}
    items = [MarketPlayerResponse.model_validate(p) for p in players]
    for item, p in zip(items, players):
        item.wage_fit = players_service.compute_wage_fit(p.wage_weekly, wage_remaining)
        if (terms := listings.get(item.id)) is not None:
            item.asking_price, item.listed_for = terms
    return Paginated(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


async def _require_player_visible(db: AsyncSession, player, current_user: User | None) -> None:
    """Enforce Player.visibility across player detail, transfer history,
    injuries, and ledger endpoints."""
    from sqlalchemy import select
    from app.auth.models import PlayerProfile
    from app.clubs import service as clubs_service
    from app.players.models import PlayerVisibility

    if player.visibility == PlayerVisibility.PRIVATE:
        if current_user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
        if current_user.is_superuser or player.created_by_user_id == current_user.id:
            return
        club = await clubs_service.get_club_for_user(db, current_user.id)
        if club is not None and club.id == player.current_club_id:
            return
        pp = (await db.execute(
            select(PlayerProfile.id).where(
                PlayerProfile.user_id == current_user.id,
                PlayerProfile.player_id == player.id,
            )
        )).first()
        if pp is not None:
            return
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    elif player.visibility == PlayerVisibility.CLUBS_ONLY and current_user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")


@router.get("/market/{player_id}", response_model=PlayerDetailResponse)
async def player_market_detail(
    player_id: uuid.UUID,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> PlayerDetailResponse:
    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")

    await _require_player_visible(db, player, current_user)

    from app.deals import service as deals_service

    active_contract = next((c for c in player.contracts if c.is_active), None)
    data = PlayerDetailResponse.model_validate(player)
    # Rival clubs see the release clause and end date, never his wage or the
    # holding club's own valuation (players.service.contract_for_viewer).
    data.active_contract = await players_service.contract_for_viewer(db, current_user, active_contract)

    viewer_club_id = await players_service.viewer_club_id_for(db, current_user) if current_user is not None else None
    deal = await deals_service.get_active_deal_for_player(db, player_id, viewer_club_id=viewer_club_id)
    if deal:
        data.active_deal = await deals_service.active_deal_stub_for_viewer(
            db, deal, current_user, viewer_club_id=viewer_club_id, viewer_club_known=True)

    if current_user is not None:
        terms = await players_service.open_listing_terms(db, [player], viewer_club_id=viewer_club_id)
        if player.id in terms:
            data.asking_price, data.listed_for = terms[player.id]

    # A loan is public knowledge, and practically necessary here: during one
    # `current_club` is the loanee, so a club that addressed an approach there
    # would have it rejected at acceptance for naming a club that does not own
    # the player. `parent_club` is who to approach.
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from app.loans.models import LoanStatus, PlayerLoan

    loan = (
        await db.execute(
            select(PlayerLoan)
            .where(
                PlayerLoan.player_id == player_id,
                PlayerLoan.status == LoanStatus.ACTIVE,
            )
            .options(
                selectinload(PlayerLoan.parent_club),
                selectinload(PlayerLoan.loanee_club),
                selectinload(PlayerLoan.parent_world_team),
                selectinload(PlayerLoan.loanee_world_team),
            )
        )
    ).scalars().first()
    if loan:
        data.active_loan = ActiveLoanStub.model_validate(loan)

    # A club looking at someone else's player: counted for that player's club.
    if current_user is not None and not current_user.is_superuser:
        from app.clubs import service as clubs_service

        viewer_club, _ = await clubs_service.get_club_and_role_for_user(db, current_user.id)
        if viewer_club is not None:
            await players_service.record_view(db, viewer_club.id, player)

    data.is_verified_player = await players_service.is_player_verified(db, player_id)

    if player.status == PlayerStatus.EXTERNAL:
        from app.world import service as world_service

        data.on_platform_club_id = await world_service.resolve_playable_club_for_player(db, player)

    wage_remaining = await _viewer_wage_remaining(db, current_user)
    data.wage_fit = players_service.compute_wage_fit(player.wage_weekly, wage_remaining)

    return data


# ── Direct-signing pathways (items 13 & 14) ───────────────────────────────────


async def _resolve_direct_signing_context(
    db: AsyncSession,
    player_id: uuid.UUID,
    current_user: User,
    *,
    allow_parallel_approaches: bool = False,
):
    """Shared preamble for direct-signing endpoints that bypass the normal
    offer/bid pipeline: resolve the buyer's club, fetch the player, and block
    if a conflicting deal is already in progress.

    For free agents and pre-contracts (`allow_parallel_approaches=True`),
    multiple clubs may open talks concurrently until the player actually
    consents to personal terms with one club (advancing to PAPERWORK/CONFIRMED).
    """
    from sqlalchemy import select as sa_select
    from app.clubs import service as clubs_service
    from app.deals import service as deals_service
    from app.deals.models import Deal, DealStatus

    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile")

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")

    if allow_parallel_approaches:
        open_deals = list((await db.execute(
            sa_select(Deal).where(
                Deal.player_id == player_id,
                Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION]),
            )
        )).scalars())
        for d in open_deals:
            if d.buyer_club_id == club.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Your club already has a signing in progress for this player.",
                )
            # Another club's permanent/loan transfer or a signed free-agent/pre-contract
            # (already past personal terms) blocks new approaches.
            if d.blocks_offers:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This player already has a transfer deal in progress.",
                )
    else:
        if await deals_service.blocking_deal_for_player(db, player_id) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This player already has a transfer deal in progress.",
            )

    return club, player


@router.post("/{player_id}/trigger-release-clause", response_model=DealStubResponse)
async def trigger_release_clause(
    player_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_buyer_user),
    _write: User = Depends(_market_write),
):
    """Item 14: a buyer meeting the release clause bypasses the seller's
    consent — that's the clause's whole point. No fee is taken from the
    request body; the amount is always the contract's own release_clause
    figure."""
    from fastapi.responses import JSONResponse
    from app.approvals import service as approvals_service
    from app.approvals.models import ApprovalActionType

    club, player = await _resolve_direct_signing_context(db, player_id, current_user)

    active_contract = next((c for c in (player.contracts or []) if c.is_active), None)
    clause_amount = active_contract.release_clause if active_contract else None
    if clause_amount is not None and clause_amount > 0:
        approval = await approvals_service.maybe_capture(
            db,
            current_user=current_user,
            club=club,
            action_type=ApprovalActionType.TRIGGER_RELEASE_CLAUSE,
            amount=clause_amount,
            payload={"player_id": str(player.id)},
            summary=f"Trigger £{clause_amount:,.0f} release clause for {player.name}",
        )
        if approval is not None:
            await db.commit()
            return JSONResponse(
                status_code=status.HTTP_202_ACCEPTED,
                content={"status": "PENDING_APPROVAL", "approval_id": str(approval.id)},
            )

    try:
        deal = await players_service.trigger_release_clause(db, player, buyer_club_id=club.id)
        await db.commit()
        await db.refresh(deal)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealStubResponse.model_validate(deal)


@router.post("/{player_id}/sign-free-agent", response_model=DealStubResponse)
async def sign_free_agent(
    player_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_buyer_user),
    _write: User = Depends(_market_write),
):
    """Item 13: sign a FREE_AGENT player directly — no seller, no fee, no
    offer/bid negotiation pipeline."""
    club, player = await _resolve_direct_signing_context(
        db, player_id, current_user, allow_parallel_approaches=True
    )

    try:
        deal = await players_service.create_free_agent_deal(db, player, buyer_club_id=club.id)
        await db.commit()
        await db.refresh(deal)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealStubResponse.model_validate(deal)


@router.post("/{player_id}/pre-contract", response_model=DealStubResponse)
async def sign_pre_contract(
    player_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_buyer_user),
    _write: User = Depends(_market_write),
):
    """Item 13: a Bosman pre-contract agreement — sign now, join for free once
    the current contract expires. Only legal in the contract's final six months."""
    club, player = await _resolve_direct_signing_context(
        db, player_id, current_user, allow_parallel_approaches=True
    )

    try:
        deal = await players_service.create_pre_contract_deal(db, player, buyer_club_id=club.id)
        await db.commit()
        await db.refresh(deal)
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return DealStubResponse.model_validate(deal)


# ── Seller's own players ──────────────────────────────────────────────────────


@router.get("", response_model=Paginated[PlayerResponse])
async def list_my_players(
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    current_user: User = Depends(get_seller_user),
    db: AsyncSession = Depends(get_db),
) -> Paginated[PlayerResponse]:
    players, total = await players_service.list_own_players(
        db, created_by_user_id=current_user.id, page=page, page_size=page_size
    )
    return Paginated(
        items=[PlayerResponse.model_validate(p) for p in players],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=PlayerResponse, status_code=status.HTTP_201_CREATED)
async def create_player(
    body: PlayerCreateRequest,
    current_user: User = Depends(get_seller_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_market_write),
) -> PlayerResponse:
    player = await players_service.create_player(
        db, created_by_user_id=current_user.id, **body.model_dump()
    )
    await db.commit()
    await db.refresh(player)
    return PlayerResponse.model_validate(player)


# ── Player self-service (PLAYER user type) ───────────────────────────────────


class _PlayerSelfUpdateBody(BaseModel):
    visibility: PlayerVisibility | None = None
    open_to_offers: bool | None = None


async def _build_my_player_response(
    db: AsyncSession,
    player,
    player_profile,
    current_user: User,
) -> PlayerDetailResponse:
    """Populate the player's own profile response with active_contract, active_loan, and active_deal."""
    from app.deals import service as deals_service
    from app.loans import service as loans_service
    from app.players.schemas import ActiveLoanStub, ContractResponse

    data = PlayerDetailResponse.model_validate(player)
    data.is_verified_player = player_profile.verified
    active_contract = next((c for c in (player.contracts or []) if c.is_active), None)
    if active_contract is not None:
        data.active_contract = ContractResponse.model_validate(active_contract)
    loan = await loans_service.get_active_loan(db, player.id)
    if loan is not None:
        data.active_loan = ActiveLoanStub.model_validate(loan)
    deal = await deals_service.get_active_deal_for_player(db, player.id)
    if deal is not None:
        data.active_deal = await deals_service.active_deal_stub_for_viewer(db, deal, current_user)
    return data


@router.get("/me", response_model=PlayerDetailResponse)
async def get_my_player_profile(
    player_profile=Depends(get_current_player_profile),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlayerDetailResponse:
    player = await players_service.get_player_by_id(db, player_profile.player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    return await _build_my_player_response(db, player, player_profile, current_user)


@router.get("/me/deals", response_model=list[ActiveDealStub])
async def get_my_player_deals(
    player_profile=Depends(get_current_player_profile),
    db: AsyncSession = Depends(get_db),
) -> list[ActiveDealStub]:
    """All open and completed deals involving the authenticated player."""
    from sqlalchemy import select as sa_select
    from sqlalchemy.orm import selectinload
    from app.deals.models import Deal, DealStatus

    rows = (await db.execute(
        sa_select(Deal)
        .options(selectinload(Deal.buyer_club), selectinload(Deal.seller_club))
        .where(
            Deal.player_id == player_profile.player_id,
            Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION, DealStatus.COMPLETED]),
        )
        .order_by(Deal.updated_at.desc())
    )).scalars().all()
    return [ActiveDealStub.model_validate(d) for d in rows]


@router.patch("/me", response_model=PlayerDetailResponse)
async def update_my_player_profile(
    body: _PlayerSelfUpdateBody,
    player_profile=Depends(get_current_player_profile),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlayerDetailResponse:
    player = await players_service.get_player_by_id(db, player_profile.player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    updates = body.model_dump(exclude_none=True)
    # A player at a club is made available by his club listing him
    # (sales/service.sync_listed_flag); his own switch would contradict it. A
    # free agent has no club to list him, so his own stays his to set.
    if "open_to_offers" in updates and player.current_club_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your club makes you available by listing you.",
        )
    # P2.1: contracted players cannot hide themselves from clubs via PRIVATE visibility.
    if updates.get("visibility") == PlayerVisibility.PRIVATE and player.current_club_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Contracted players cannot set their profile to private.",
        )
    if updates:
        await players_service.update_player(db, player, **updates)
        await db.commit()
        player = await players_service.get_player_by_id(db, player_profile.player_id)
    return await _build_my_player_response(db, player, player_profile, current_user)


async def _require_club_owns_player(db: AsyncSession, player, current_user: User):
    """Verify current_user's club owns `player` (or created an unattached player).
    Returns the acting club (None for superusers without a club)."""
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    if current_user.is_superuser:
        return None
    from app.clubs import service as clubs_service

    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    owning_club_id = await players_service.get_owning_club_id(db, player)
    if owning_club_id is not None:
        if owning_club_id != club.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    elif player.created_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    return club


@router.patch("/{player_id}", response_model=PlayerResponse)
async def update_player(
    player_id: uuid.UUID,
    body: PlayerUpdateRequest,
    current_user: User = Depends(get_seller_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_market_write),
) -> PlayerResponse:
    player = await players_service.get_player_by_id(db, player_id)
    await _require_club_owns_player(db, player, current_user)

    await players_service.update_player(db, player, **body.model_dump(exclude_none=True))
    await db.commit()
    await db.refresh(player)
    return PlayerResponse.model_validate(player)


# ── Contracts ─────────────────────────────────────────────────────────────────


@router.post("/{player_id}/contracts", response_model=ContractResponse, status_code=status.HTTP_201_CREATED)
async def add_contract(
    player_id: uuid.UUID,
    body: ContractCreateRequest,
    current_user: User = Depends(get_seller_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_market_write),
) -> ContractResponse:
    player = await players_service.get_player_by_id(db, player_id)
    club = await _require_club_owns_player(db, player, current_user)
    if club is not None and body.club_id != club.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only add contracts for your own club",
        )

    contract = await players_service.create_contract(
        db,
        player=player,
        club_id=body.club_id,
        start_date=body.start_date,
        end_date=body.end_date,
        wage_weekly=body.wage_weekly,
        release_clause=body.release_clause,
        notes=body.notes,
    )
    await db.commit()
    return ContractResponse.model_validate(contract)


@router.delete("/{player_id}/contracts/{contract_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_contract(
    player_id: uuid.UUID,
    contract_id: uuid.UUID,
    current_user: User = Depends(get_seller_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_market_write),
) -> None:
    player = await players_service.get_player_by_id(db, player_id)
    await _require_club_owns_player(db, player, current_user)

    contract = next((c for c in player.contracts if c.id == contract_id), None)
    if contract is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contract not found")
    if not contract.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Contract already inactive")

    await players_service.deactivate_contract(db, contract, player)
    await db.commit()


# ── Asking TransferEx to bring his club in (world/bring_in.py) ────────────────


@router.get("/{player_id}/bring-in", response_model=BringInStatus | None)
async def get_bring_in(
    player_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BringInStatus | None:
    """Whether the viewer's club has asked for his outside club; null if not."""
    from app.clubs import service as clubs_service
    from app.world import bring_in

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        return None
    try:
        team = await bring_in.outside_team(db, player)
    except ValueError:
        return None
    row = await bring_in.latest_for_club(db, club.id, team.id)
    return BringInStatus(team_name=team.name, requested_at=row.created_at) if row else None


@router.post("/{player_id}/bring-in", response_model=BringInStatus)
async def request_bring_in(
    player_id: uuid.UUID,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _write: User = Depends(_market_write),
) -> BringInStatus:
    """Ask TransferEx to bring his outside club in. 201 when new, 200 when the
    club had already asked about him."""
    from app.clubs import service as clubs_service
    from app.world import bring_in

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    club = await clubs_service.get_club_for_user(db, current_user.id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No club profile found")
    try:
        row, created = await bring_in.request(db, player=player, club=club, user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    team_name = (await bring_in.outside_team(db, player)).name
    await db.commit()
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return BringInStatus(team_name=team_name, requested_at=row.created_at)


# ── Career history ────────────────────────────────────────────────────────────

CAREER_CACHE_HOURS = 24


@router.get("/market/{player_id}/transfers", response_model=list[PlayerTransferResponse])
async def get_player_transfers(
    player_id: uuid.UUID,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> list[PlayerTransferResponse]:
    """Return cached transfer history; auto-refreshes from API if >24h old."""
    from datetime import datetime, timezone, timedelta
    from sqlalchemy import select, func as safunc
    from app.players.models import Player, PlayerTransfer
    from app.config import settings
    from app.vendor.client import ApiFootballClient, VENDOR

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    await _require_player_visible(db, player, current_user)

    # Check cache freshness against the vendor's rows only: a just-added
    # staff-entered fee (vendor="manual") must not suppress the refresh.
    cutoff = datetime.now(timezone.utc) - timedelta(hours=CAREER_CACHE_HOURS)
    newest_q = await db.execute(
        select(safunc.max(PlayerTransfer.fetched_at)).where(
            PlayerTransfer.player_id == player_id, PlayerTransfer.vendor == VENDOR
        )
    )
    newest = newest_q.scalar()
    is_fresh = newest is not None and (
        newest.replace(tzinfo=timezone.utc) if newest.tzinfo is None else newest
    ) > cutoff

    if not is_fresh and player.vendor_id and settings.apisports_key:
        client = ApiFootballClient(settings.apisports_key, settings.api_football_base_url)
        try:
            from app.vendor.history import refresh_transfers
            await refresh_transfers(db, player, client)
            await db.commit()
        except Exception:
            await db.rollback()  # serve whatever is cached

    result = await db.execute(
        select(PlayerTransfer)
        .where(PlayerTransfer.player_id == player_id)
        .order_by(PlayerTransfer.transfer_date.desc().nulls_last())
    )
    return [PlayerTransferResponse.model_validate(r) for r in result.scalars()]


@router.get("/market/{player_id}/injuries", response_model=list[PlayerInjuryResponse])
async def get_player_injuries(
    player_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PlayerInjuryResponse]:
    """Return cached injury history; auto-refreshes from API if >24h old. Requires auth."""
    from datetime import datetime, timezone, timedelta
    from sqlalchemy import select, func as safunc
    from app.players.models import Player, PlayerInjury
    from app.config import settings
    from app.vendor.client import ApiFootballClient, VENDOR

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    await _require_player_visible(db, player, current_user)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=CAREER_CACHE_HOURS)
    newest_q = await db.execute(
        select(safunc.max(PlayerInjury.fetched_at)).where(PlayerInjury.player_id == player_id)
    )
    newest = newest_q.scalar()
    is_fresh = newest is not None and (
        newest.replace(tzinfo=timezone.utc) if newest.tzinfo is None else newest
    ) > cutoff

    if not is_fresh and player.vendor_id and settings.apisports_key:
        client = ApiFootballClient(settings.apisports_key, settings.api_football_base_url)
        try:
            from app.vendor.history import refresh_sidelined
            await refresh_sidelined(db, player, client)
            await db.commit()
        except Exception:
            await db.rollback()  # serve whatever is cached

    result = await db.execute(
        select(PlayerInjury)
        .where(PlayerInjury.player_id == player_id)
        .order_by(PlayerInjury.fixture_date.desc().nulls_last())
    )
    return [PlayerInjuryResponse.model_validate(r) for r in result.scalars()]


@router.get("/market/{player_id}/ledger")
async def get_player_ledger(
    player_id: uuid.UUID,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The profile's season ledger: club seasons with competition sub-rows, a
    career total, internationals, transfers by season, injury periods with
    games missed and availability (signed-in users only, as the injuries
    tab), and his last five games. Same visibility as the player page.
    `real_world` says when API-Football has him at a different club from
    the one TransferEx has him registered to (players/real_world.py)."""
    from app.players import real_world
    from app.players.ledger import build_ledger
    from app.players.models import PlayerVisibility

    player = await players_service.get_player_by_id(db, player_id)
    if player is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Player not found")
    # TX-30: the shared rule (owning club, the player, staff), not only the creator.
    await _require_player_visible(db, player, current_user)
    ledger = await build_ledger(db, player, include_injuries=current_user is not None)
    from app.players.last_fee import last_transfer_fees, latest_move

    # What a club last paid for him, shown beside the model's value.
    ledger["last_transfer"] = (await last_transfer_fees(db, [player.id])).get(player.id)
    # A newer TransferEx move whose fee isn't shown. Members only, as Recent Transfers is.
    ledger["last_move"] = await latest_move(db, player.id, ledger["last_transfer"]) if current_user else None
    # Staff see every case; others never the "behind TransferEx" one, nor his deals.
    ledger["real_world"] = real_world.for_viewer((await real_world.check(db, [player])).get(player.id),
                                                 staff=bool(current_user and current_user.is_superuser))
    return ledger


# ── Representation (mandates) ─────────────────────────────────────────────────


@router.get("/{player_id}/representation")
async def get_player_representation(
    player_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list:
    """His active mandates (plus pending ones visible to the player, holding
    club, proposing agent, or staff), each naming its agent and saying whether
    it is the caller's."""
    from sqlalchemy import select as sa_select
    from app.auth.models import AgentProfile, PlayerProfile
    from app.clubs import service as clubs_service
    from app.mandates.models import Mandate, MandateStatus
    from app.mandates.schemas import MandateResponse

    can_see_all_pending = bool(current_user.is_superuser)
    if not can_see_all_pending:
        pp = (await db.execute(
            sa_select(PlayerProfile.id).where(
                PlayerProfile.user_id == current_user.id,
                PlayerProfile.player_id == player_id,
            )
        )).first()
        if pp is not None:
            can_see_all_pending = True
    if not can_see_all_pending:
        player = await players_service.get_player_by_id(db, player_id)
        club = await clubs_service.get_club_for_user(db, current_user.id)
        if player is not None and club is not None:
            owner_id = await players_service.get_owning_club_id(db, player)
            if owner_id == club.id:
                can_see_all_pending = True

    rows = (await db.execute(
        sa_select(Mandate, AgentProfile).join(AgentProfile, AgentProfile.id == Mandate.agent_id).where(
            Mandate.player_id == player_id,
            Mandate.status.in_([MandateStatus.ACTIVE, MandateStatus.PENDING]),
        )
    )).all()
    out = []
    for m, a in rows:
        if m.status == MandateStatus.PENDING and not can_see_all_pending and a.user_id != current_user.id:
            continue
        out.append({
            **MandateResponse.model_validate(m).model_dump(mode="json"),
            "agent_name": a.display_name,
            "agency_name": a.agency_name,
            "is_mine": a.user_id == current_user.id,
        })
    return out


@router.post("/{player_id}/representation/{mandate_id}/confirm")
async def confirm_player_representation(
    player_id: uuid.UUID,
    mandate_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Confirm a PENDING representation mandate. Allowed for the player himself,
    the player's holding club (CLUB_ADMIN), or TransferEx staff."""
    from sqlalchemy import select as sa_select

    from app.auth.models import AgentProfile, PlayerProfile
    from app.clubs import service as clubs_service
    from app.clubs.capabilities import Capability, ensure_club_capability
    from app.mandates.schemas import MandateResponse
    from app.mandates.service import confirm_mandate
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    allowed = bool(current_user.is_superuser)
    if not allowed:
        pp = (await db.execute(
            sa_select(PlayerProfile.id).where(
                PlayerProfile.user_id == current_user.id,
                PlayerProfile.player_id == player_id,
            )
        )).first()
        if pp is not None:
            allowed = True
    if not allowed:
        player = await players_service.get_player_by_id(db, player_id)
        club = await clubs_service.get_club_for_user(db, current_user.id)
        if player is not None and club is not None:
            owner_id = await players_service.get_owning_club_id(db, player)
            if owner_id == club.id:
                await ensure_club_capability(db, current_user, Capability.CLUB_ADMIN)
                allowed = True

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the player, their club admin, or TransferEx staff can confirm a mandate",
        )
    try:
        mandate = await confirm_mandate(db, mandate_id=mandate_id, player_id=player_id)
        agent = (await db.execute(
            sa_select(AgentProfile).where(AgentProfile.id == mandate.agent_id)
        )).scalar_one_or_none()
        if agent is not None:
            await notif_service.create_notification(
                db,
                recipient_user_id=agent.user_id,
                type=NotificationType.REPRESENTATION_STARTED,
                message="Your representation mandate has been confirmed",
                link=f"/agent/clients/{mandate.id}",
                related_player_id=player_id,
            )
        await db.commit()
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return MandateResponse.model_validate(mandate)


@router.post("/{player_id}/representation/{mandate_id}/revoke")
async def player_revoke_representation(
    player_id: uuid.UUID,
    mandate_id: uuid.UUID,
    player_profile=Depends(get_current_player_profile),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select

    from app.auth.models import AgentProfile
    from app.mandates.schemas import MandateResponse
    from app.mandates.service import revoke_mandate_as_player
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    if player_profile.player_id != player_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your player record")
    try:
        mandate = await revoke_mandate_as_player(db, mandate_id=mandate_id, player_id=player_id)
        agent_result = await db.execute(select(AgentProfile).where(AgentProfile.id == mandate.agent_id))
        agent = agent_result.scalar_one_or_none()
        if agent is not None:
            await notif_service.create_notification(
                db,
                recipient_user_id=agent.user_id,
                type=NotificationType.REPRESENTATION_REVOKED,
                message="A player has ended your representation mandate",
                link=f"/agent/clients/{mandate.id}",
            )
    except ValueError as exc:
        detail = str(exc)
        if "not found" in detail.lower():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    await db.commit()
    return MandateResponse.model_validate(mandate)
