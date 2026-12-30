import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, case, exists, func, nullslast, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.common.dates import add_months
from app.common.folding import fold, folded
from app.players.models import (
    Contract,
    Player,
    PlayerStatus,
    PlayerVisibility,
)
from app.sales.models import ListingAvailability


# ── Status normalization ──────────────────────────────────────────────────────


def has_external_club(player: Player) -> bool:
    """True when a player is attached to a real-world club that isn't on
    TransferEx. `team_name` and `world_team_id` are both vendor-sourced; either
    one is proof the player is somebody's, so absence of a TransferEx contract
    must not be read as "available"."""
    return bool(player.team_name or player.world_team_id)


async def normalize_player_status(db: AsyncSession, player: Player) -> None:
    """
    Derive player.status and player.current_club_id from active contracts.
    Must be called explicitly after any contract change — no signals.

    ADR 0003: no active TransferEx contract does NOT imply free agency. A
    vendor-imported player with a real-world club is EXTERNAL — visible and
    scoutable, but not signable. Only a player with no club anywhere is a true
    FREE_AGENT.
    """
    # Coerce player.id to uuid.UUID — SQLite/aiosqlite may return strings or other types
    player_id = uuid.UUID(str(player.id))

    result = await db.execute(
        select(Contract).where(
            Contract.player_id == player_id,
            Contract.is_active == True,  # noqa: E712
        )
    )
    active = result.scalar_one_or_none()

    was_available = player.status == PlayerStatus.FREE_AGENT or player.open_to_offers

    if active:
        player.status = PlayerStatus.CONTRACTED
        player.current_club_id = active.club_id
    else:
        player.status = (
            PlayerStatus.EXTERNAL if has_external_club(player) else PlayerStatus.FREE_AGENT
        )
        player.current_club_id = None
        player.open_to_offers = False  # flag only meaningful for contracted players

    await db.flush()

    # Fan out PLAYER_AVAILABLE notifications when a player becomes a free agent
    now_available = player.status == PlayerStatus.FREE_AGENT
    if now_available and not was_available:
        try:
            from app.notifications.service import notify_player_available
            await notify_player_available(db, player.id)
        except Exception:
            pass  # Notifications are non-critical; never let them break a transfer


# ── Player CRUD ───────────────────────────────────────────────────────────────


async def create_player(
    db: AsyncSession,
    created_by_user_id: uuid.UUID,
    name: str,
    **kwargs,
) -> Player:
    player = Player(created_by_user_id=created_by_user_id, name=name, **kwargs)
    db.add(player)
    await db.flush()
    return player


async def get_player_by_id(db: AsyncSession, player_id: uuid.UUID) -> Player | None:
    result = await db.execute(
        select(Player)
        .where(Player.id == player_id)
        .options(
            selectinload(Player.current_club),
            selectinload(Player.contracts),
            selectinload(Player.world_team),
        )
    )
    return result.scalar_one_or_none()


async def get_owning_club_id(db: AsyncSession, player: Player) -> uuid.UUID | None:
    """TRA-138: resolve which club may list/accept a transfer for this player.

    `current_club_id` (derived from an active contract) is authoritative when
    set. Otherwise fall back to whichever club created the player record — the
    same fallback `update_my_club_player` already uses for a player with no
    contract row yet.

    An active loan overrides both. During a loan the *loanee* holds the single
    active contract, so `current_club_id` is theirs — but they do not own the
    player and must not be able to list, sell, or accept an offer for him.
    Without this check the club he is on loan at could sell him out from under
    the club that owns him.
    """
    from app.loans import service as loans_service

    loan = await loans_service.get_active_loan(db, player.id)
    if loan is not None:
        return loan.parent_club_id

    if player.current_club_id is not None:
        return player.current_club_id
    if player.created_by_user_id is None:
        return None
    # The fallback is for a player whose contract was never entered. One whose
    # contracts have all ended has left, whoever added him (review B-01).
    contracts = (await db.execute(
        select(Contract.is_active).where(Contract.player_id == player.id)
    )).scalars().all()
    if contracts and not any(contracts):
        return None
    from app.clubs import service as clubs_service
    club = await clubs_service.get_club_by_user_id(db, player.created_by_user_id)
    return club.id if club else None


async def get_active_release_clause(db: AsyncSession, player_id: uuid.UUID) -> Decimal | None:
    """The buyout figure on the player's current contract, if any (item 14)."""
    result = await db.execute(
        select(Contract.release_clause).where(
            Contract.player_id == player_id, Contract.is_active == True,  # noqa: E712
        )
    )
    return result.scalar_one_or_none()


async def trigger_release_clause(db: AsyncSession, player: Player, *, buyer_club_id: uuid.UUID):
    """Item 14 / P1.2: a buyer meeting the release clause bypasses seller consent
    entirely — that's the clause's whole point, per real FIFA release-clause
    rules. Reserves+commits the buyer's budget for the exact clause amount,
    closes any open listing, invites the player's mandated agent if any, and
    creates the Deal with `is_release_clause=True` so the seller cannot veto
    or unilaterally collapse it."""
    from app.deals.models import Deal, DealStage, DealStatus
    from app.offers.service import maybe_invite_agent_for_deal, reject_offers_for_player
    from app.sales import service as sales_service
    from app.sales.models import SaleStatus

    release_clause = await get_active_release_clause(db, player.id)
    if release_clause is None or release_clause <= 0:
        raise ValueError("This player has no active release clause")

    owning_club_id = await get_owning_club_id(db, player)
    if owning_club_id is None:
        raise ValueError("This player has no owning club to buy from")
    from app.clubs.service import check_playable

    await check_playable(db, owning_club_id, theirs=True)
    await check_playable(db, buyer_club_id)
    if owning_club_id == buyer_club_id:
        raise ValueError("Cannot trigger a release clause against your own player")

    from app import clubs as clubs_module
    from app.deals.service import require_no_committed_deal

    await require_no_committed_deal(db, player.id)  # TX-13
    await clubs_module.service.reserve_budget(db, club_id=buyer_club_id, transfer_amount=release_clause)
    await clubs_module.service.commit_budget(db, club_id=buyer_club_id, transfer_amount=release_clause)

    open_sale = await sales_service.get_open_sale_for_player(db, player.id)
    if open_sale is not None:
        open_sale.status = SaleStatus.CLOSED
        await db.flush()
        await sales_service.sync_listed_flag(db, player.id)

    deal = Deal(
        sale_id=open_sale.id if open_sale is not None else None,
        buyer_club_id=buyer_club_id,
        seller_club_id=owning_club_id,
        player_id=player.id,
        agreed_fee=release_clause,
        is_release_clause=True,
        status=DealStatus.IN_PROGRESS,
        stage=DealStage.PERSONAL_TERMS,
    )
    db.add(deal)
    from app.deals.service import set_window_expiry
    await set_window_expiry(db, deal)  # collapses at the window's close (ADR 0014)
    await db.flush()

    await reject_offers_for_player(db, player.id)
    await maybe_invite_agent_for_deal(db, deal)

    from app.audit import service as audit_service
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="RELEASE_CLAUSE_TRIGGERED",
        description=f"Release clause of {release_clause:,.0f} triggered — deal {deal.id} created",
    )

    from app.clubs import service as clubs_service
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    buyer_club = await clubs_service.get_club_by_id(db, buyer_club_id)
    buyer_name = buyer_club.name if buyer_club else "A club"
    await notif_service.notify_club(
        db,
        owning_club_id,
        type=NotificationType.RELEASE_CLAUSE_TRIGGERED,
        message=f"{buyer_name} has met {player.name}'s release clause — the transfer proceeds without your consent",
        link=f"/deals/{deal.id}",
        related_player_id=player.id,
    )

    return deal


# Item 13 / P1.2: FIFA/Bosman — cross-border pre-contracts are legal in the
# final 6 months (180 days); domestic English clubs are restricted to the final
# month (30 days) under FA rules.
_PRE_CONTRACT_WINDOW_DAYS = 180
_DOMESTIC_ENGLAND_PRE_CONTRACT_DAYS = 30


async def create_free_agent_deal(db: AsyncSession, player: Player, *, buyer_club_id: uuid.UUID):
    """Item 13 / P1.2: approach a free agent directly — no seller, no fee.
    Multiple clubs may approach a free agent concurrently; rival approaches and
    offers are only closed once the player actually consents to personal terms."""
    from app.clubs.service import check_playable
    from app.deals.models import Deal, DealStage, DealStatus, DealType
    from app.offers.service import maybe_invite_agent_for_deal

    await check_playable(db, buyer_club_id)

    # Defence in depth (ADR 0003): the status check alone is what let ~7.8k
    # vendor-imported professionals be signed for nothing, because they were
    # all stored as FREE_AGENT. Re-derive from the club signals too, so a stale
    # or hand-edited status row can't reopen that hole.
    if player.status == PlayerStatus.EXTERNAL or has_external_club(player):
        raise ValueError(
            "This player is under contract to a club outside TransferEx and cannot "
            "be signed as a free agent"
        )
    if player.status != PlayerStatus.FREE_AGENT:
        raise ValueError("This player is not a free agent")
    from app.deals.service import require_no_committed_deal

    await require_no_committed_deal(db, player.id)  # TX-13

    deal = Deal(
        buyer_club_id=buyer_club_id,
        seller_club_id=None,
        player_id=player.id,
        agreed_fee=Decimal("0"),
        deal_type=DealType.FREE_TRANSFER,
        status=DealStatus.IN_PROGRESS,
        stage=DealStage.PERSONAL_TERMS,
    )
    db.add(deal)
    await db.flush()

    await maybe_invite_agent_for_deal(db, deal)

    from app.audit import service as audit_service
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="FREE_AGENT_SIGNING_STARTED",
        description=f"Free-agent signing started for {player.name} — deal {deal.id} created",
    )
    return deal


async def create_pre_contract_deal(db: AsyncSession, player: Player, *, buyer_club_id: uuid.UUID):
    """Item 13 / P1.2: a pre-contract (Bosman) agreement — sign now, join for
    free once the current contract expires (`effective_date`).

    Enforces domestic English (30-day) vs. cross-border (180-day) windows,
    checks club playability and listing exclusions, emits FIFA Art. 18.3
    written notice to the current club without giving it a veto, leaves rival
    paid offers live until the player consents, and defers completion until
    `effective_date` without transfer-window expiry.
    """
    from app.clubs import service as clubs_service
    from app.deals.models import Deal, DealStage, DealStatus, DealType
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.offers.service import maybe_invite_agent_for_deal
    from app.sales import service as sales_service

    current_club_id = await get_owning_club_id(db, player)
    if current_club_id is None:
        raise ValueError("This player has no current club — use free-agent signing instead")
    if current_club_id == buyer_club_id:
        raise ValueError("Cannot pre-contract your own player")

    await clubs_service.check_playable(db, current_club_id, theirs=True)
    await clubs_service.check_playable(db, buyer_club_id)
    await sales_service.check_buyer_not_excluded(db, player.id, buyer_club_id)

    result = await db.execute(
        select(Contract.end_date).where(
            Contract.player_id == player.id, Contract.is_active == True,  # noqa: E712
        )
    )
    end_date = result.scalar_one_or_none()
    if end_date is None:
        raise ValueError("This player's contract has no end date on record")
    if end_date < date.today():
        raise ValueError("This player's contract has already expired — use free-agent signing instead")

    buyer_club = await clubs_service.get_club_by_id(db, buyer_club_id)
    current_club = await clubs_service.get_club_by_id(db, current_club_id)
    buyer_country = (buyer_club.country or "").strip().casefold() if buyer_club else ""
    current_country = (current_club.country or "").strip().casefold() if current_club else ""
    is_domestic_england = buyer_country == "england" and current_country == "england"
    max_days = _DOMESTIC_ENGLAND_PRE_CONTRACT_DAYS if is_domestic_england else _PRE_CONTRACT_WINDOW_DAYS

    if end_date - date.today() > timedelta(days=max_days):
        if is_domestic_england:
            raise ValueError(
                f"Domestic English pre-contract agreements are only permitted in the final "
                f"{_DOMESTIC_ENGLAND_PRE_CONTRACT_DAYS} days of a contract"
            )
        raise ValueError(
            f"Pre-contract agreements are only permitted in the final "
            f"{_PRE_CONTRACT_WINDOW_DAYS} days of a contract"
        )
    from app.deals.service import require_no_committed_deal

    await require_no_committed_deal(db, player.id)  # TX-13

    deal = Deal(
        buyer_club_id=buyer_club_id,
        seller_club_id=current_club_id,
        player_id=player.id,
        agreed_fee=Decimal("0"),
        deal_type=DealType.PRE_CONTRACT,
        effective_date=end_date,
        status=DealStatus.IN_PROGRESS,
        stage=DealStage.PERSONAL_TERMS,
    )
    db.add(deal)
    await db.flush()

    await maybe_invite_agent_for_deal(db, deal)

    # FIFA RSTP Art. 18.3: written notice to the player's current club before
    # negotiating a pre-contract; current club has no veto or signature step.
    buyer_name = buyer_club.name if buyer_club else "A club"
    await notif_service.notify_club(
        db,
        current_club_id,
        type=NotificationType.PRE_CONTRACT_NOTICE,
        message=(
            f"FIFA Art. 18.3 written notice: {buyer_name} has opened pre-contract talks "
            f"with {player.name} ahead of his contract expiry on {end_date.isoformat()}"
        ),
        link=f"/deals/{deal.id}",
        related_player_id=player.id,
        related_club_id=buyer_club_id,
    )

    from app.audit import service as audit_service
    await audit_service.emit(
        db,
        entity_type="DEAL", entity_id=deal.id,
        action="PRE_CONTRACT_STARTED",
        payload={"effective_date": end_date.isoformat(), "domestic_england": is_domestic_england},
        description=f"Pre-contract agreement started for {player.name} (effective {end_date.isoformat()}) — Art. 18.3 notice sent",
    )
    return deal


async def is_player_verified(db: AsyncSession, player_id: uuid.UUID) -> bool:
    """TRA-89 — True if this player has a claimed, verified PlayerProfile."""
    from app.auth.models import PlayerProfile
    result = await db.execute(
        select(PlayerProfile.verified).where(PlayerProfile.player_id == player_id)
    )
    return bool(result.scalar_one_or_none())


async def player_has_account(db: AsyncSession, player_id: uuid.UUID) -> bool:
    """True if any PlayerProfile (claimed or not) exists for this player."""
    from app.auth.models import PlayerProfile
    result = await db.execute(
        select(PlayerProfile.id).where(PlayerProfile.player_id == player_id)
    )
    return result.scalar_one_or_none() is not None


async def update_player(db: AsyncSession, player: Player, **fields) -> Player:
    for key, value in fields.items():
        if value is not None:
            setattr(player, key, value)
    await db.flush()
    return player


async def list_own_players(
    db: AsyncSession,
    created_by_user_id: uuid.UUID,
    page: int,
    page_size: int,
) -> tuple[list[Player], int]:
    q = (
        select(Player)
        .where(Player.created_by_user_id == created_by_user_id)
        .options(selectinload(Player.current_club))
    )
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = await db.execute(q.order_by(Player.name, Player.id).offset((page - 1) * page_size).limit(page_size))
    return list(rows.scalars()), total


def player_name_search_clause(search: str):
    """Match a player by display name, first name, or last name.

    Multi-word queries (e.g. "anthony gordon") require every word to match at
    least one of (name, firstname, lastname), so abbreviated display names like
    "A. Gordon" with middle names like "Anthony Michael" still match. Accents
    are ignored: "konate" finds Konaté.
    """
    tokens = [t for t in search.strip().split() if t]
    if not tokens:
        escaped = fold(search).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return folded(Player.name).like(f"%{escaped}%", escape="\\")
    clauses = []
    for token in tokens:
        escaped = fold(token).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pat = f"%{escaped}%"
        clauses.append(
            or_(
                folded(Player.name).like(pat, escape="\\"),
                folded(Player.firstname).like(pat, escape="\\"),
                folded(Player.lastname).like(pat, escape="\\"),
            )
        )
    return and_(*clauses)


def _latest_valuation_expr():
    """Scalar subquery returning a player's most recent fair value.

    Uses the (player_id, computed_at) index instead of partitioning the entire
    player_valuations history with ROW_NUMBER(), and works identically on
    PostgreSQL and SQLite.
    """
    from app.valuation.models import PlayerValuation

    return (
        select(PlayerValuation.fair_value)
        .where(PlayerValuation.player_id == Player.id)
        .order_by(PlayerValuation.computed_at.desc())
        .limit(1)
        .scalar_subquery()
    )


def _with_price(q):
    """Join what a player would cost here onto `q`; returns (q, price column).

    A free agent costs nothing; else an open fixed-price or open-to-offers
    listing's asking price (the latest, if there are several); else the fee
    model's latest value; else NULL. This is lite/service._prices without its
    30% contract-ending discount, which needs a per-player contract lookup
    SQL can't sort or filter on cheaply.
    """
    from app.sales.models import Sale, SaleStatus, SaleType

    sale_rn = (
        select(
            Sale.player_id.label("pid"),
            Sale.asking_price.label("s_asking"),
            func.row_number()
            .over(partition_by=Sale.player_id, order_by=Sale.created_at.desc())
            .label("rn"),
        )
        .where(Sale.status == SaleStatus.OPEN, Sale.sale_type != SaleType.AUCTION)
        .subquery("sale_rn")
    )
    open_sale = (
        select(sale_rn.c.pid, sale_rn.c.s_asking)
        .where(sale_rn.c.rn == 1)
        .subquery("open_sale")
    )
    q = q.outerjoin(open_sale, Player.id == open_sale.c.pid)
    price = case(
        (Player.status == PlayerStatus.FREE_AGENT, 0),
        else_=func.coalesce(open_sale.c.s_asking, _latest_valuation_expr()),
    )
    return q, price


async def open_listing_terms(
    db: AsyncSession, players: list[Player], *, viewer_club_id: uuid.UUID | None = None,
) -> dict[uuid.UUID, tuple[float | None, ListingAvailability]]:
    """(asking price or None, sale/loan/either) for each player with an open
    listing, in one query. Old auctions are left out, as in `_with_price`, and
    so is a listing that shuts the viewer's club out, as in `GET /sales`."""
    from app.clubs.models import Club
    from app.sales.models import Sale, SaleStatus, SaleType
    from app.sales.service import excludes

    ids = [uuid.UUID(str(p.id)) for p in players if p.open_to_offers]
    if not ids:
        return {}
    rows = await db.execute(
        select(Sale.player_id, Sale.asking_price, Sale.availability, Sale.seller_club_id,
               Sale.excluded_club_ids, Sale.excluded_leagues)
        .where(Sale.player_id.in_(ids), Sale.status == SaleStatus.OPEN, Sale.sale_type != SaleType.AUCTION)
        .order_by(Sale.created_at)
    )
    listings = rows.all()
    viewer = None
    if viewer_club_id is not None and any(r.excluded_club_ids or r.excluded_leagues for r in listings):
        viewer = await db.get(Club, viewer_club_id)
    return {
        r.player_id: (float(r.asking_price) if r.asking_price is not None else None, r.availability)
        for r in listings
        if viewer is None or str(r.seller_club_id) == str(viewer.id) or not excludes(r, viewer)
    }


def imported_contract_end(player: Player, today: date) -> date | None:
    """The end date that came with his imported record, for when his TransferEx
    contract has none (ADR 0001: a contract here always comes first). One
    that has passed says nothing: he may have signed a new deal since."""
    end = player.contract_expiry
    return end if end is not None and end >= today else None


def _contract_end():
    """When his contract on TransferEx ends, as SQL. On loan, the active
    contract is the loan's, so its end isn't his."""
    from app.loans.models import LoanStatus, PlayerLoan

    return (
        select(func.max(Contract.end_date))
        .where(Contract.player_id == Player.id, Contract.is_active.is_(True),
               ~exists().where(PlayerLoan.player_id == Player.id, PlayerLoan.status == LoanStatus.ACTIVE))
        .correlate(Player)
        .scalar_subquery()
    )


async def list_market_players(
    db: AsyncSession,
    *,
    is_authenticated: bool,
    position: str | None,
    status: str | None,
    open_to_offers: bool | None,
    buyable: bool | None = None,
    search: str | None,
    min_age: int | None,
    max_age: int | None,
    nationality: str | None,
    club_search: str | None,
    # app/world/divisions.py keys; empty for every division.
    divisions: list[str] | None = None,
    # Stats-based filters
    min_goals: int | None = None,
    min_assists: int | None = None,
    min_appearances: int | None = None,
    min_avg_rating: float | None = None,
    min_form_score: float | None = None,
    # Enrichment-based filters
    min_market_value: Decimal | None = None,
    max_market_value: Decimal | None = None,
    contract_expiry_within_months: int | None = None,
    # What he would cost here, in pounds (_with_price); unpriced players drop out.
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort_by: str = "name",
    sort_dir: str = "asc",
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Player], int]:
    from app.clubs.models import Club

    visible = [PlayerVisibility.PUBLIC]
    if is_authenticated:
        visible.append(PlayerVisibility.CLUBS_ONLY)

    q = (
        select(Player)
        .where(Player.visibility.in_(visible))
        .options(selectinload(Player.current_club), selectinload(Player.world_team))
    )
    if position:
        q = q.where(Player.position == position)
    if status:
        q = q.where(Player.status == status)
    if open_to_offers is not None:
        q = q.where(Player.open_to_offers == open_to_offers)
    # "Could I actually sign him here?" — under contract to a club on
    # TransferEx (which can answer an offer), or a free agent (signable
    # directly). Everyone else is contracted to a club outside the platform:
    # worth scouting, but an offer to them could never be answered. Nor can
    # one to a club not taking part this season (Club.playable).
    if buyable:
        playable = select(Club.id).where(Club.playable.is_(True))
        q = q.where(or_(
            Player.status == PlayerStatus.FREE_AGENT,
            and_(Player.status == PlayerStatus.CONTRACTED, Player.current_club_id.in_(playable)),
        ))
    if divisions:
        from sqlalchemy.orm import aliased
        from app.world import divisions as division_keys
        from app.world.models import WorldTeam

        # Aliased: the club search below joins the same tables.
        div_club, div_team = aliased(Club), aliased(WorldTeam)
        q = (
            q
            .outerjoin(div_club, Player.current_club_id == div_club.id)
            .outerjoin(div_team, Player.world_team_id == div_team.id)
            .where(division_keys.clause(
                divisions,
                func.coalesce(div_club.league_name, div_team.league_name),
                func.coalesce(div_club.country, div_team.country),
            ))
        )
    if search:
        q = q.where(player_name_search_clause(search))
    if min_age is not None:
        q = q.where(Player.age >= min_age)
    if max_age is not None:
        q = q.where(Player.age <= max_age)
    if nationality:
        q = q.where(Player.nationality.ilike(f"%{nationality}%"))
    if club_search:
        from app.world.models import WorldTeam
        q = (
            q
            .outerjoin(Club, Player.current_club_id == Club.id)
            .outerjoin(WorldTeam, Player.world_team_id == WorldTeam.id)
            .where(
                or_(
                    Club.name.ilike(f"%{club_search}%"),
                    WorldTeam.name.ilike(f"%{club_search}%"),
                    Player.team_name.ilike(f"%{club_search}%"),
                )
            )
        )

    # Stats-based filters: subquery against player_stats
    from app.stats.models import PlayerForm, PlayerStats
    from decimal import Decimal as D

    if any(v is not None for v in [min_goals, min_assists, min_appearances, min_avg_rating]):
        having_clauses = []
        if min_goals is not None:
            having_clauses.append(func.max(PlayerStats.goals) >= min_goals)
        if min_assists is not None:
            having_clauses.append(func.max(PlayerStats.assists) >= min_assists)
        if min_appearances is not None:
            having_clauses.append(func.max(PlayerStats.appearances) >= min_appearances)
        if min_avg_rating is not None:
            having_clauses.append(func.max(PlayerStats.avg_rating) >= D(str(min_avg_rating)))
        stats_sq = (
            select(PlayerStats.player_id)
            .group_by(PlayerStats.player_id)
            .having(and_(*having_clauses))
        )
        q = q.where(Player.id.in_(stats_sq))

    if min_form_score is not None:
        form_sq = select(PlayerForm.player_id).where(
            PlayerForm.form_score >= D(str(min_form_score))
        )
        q = q.where(Player.id.in_(form_sq))

    # Enrichment-based filters
    if min_market_value is not None:
        q = q.where(Player.market_value >= min_market_value)
    if max_market_value is not None:
        q = q.where(Player.market_value <= max_market_value)
    if contract_expiry_within_months is not None:
        # As the player page shows it: his contract on TransferEx, else the
        # imported date. A visitor sees only the imported one.
        end = func.coalesce(_contract_end(), Player.contract_expiry) if is_authenticated else Player.contract_expiry
        today = date.today()
        q = q.where(end.between(today, add_months(today, contract_expiry_within_months)))

    price_col = None
    if min_price is not None or max_price is not None:
        q, price_col = _with_price(q)
        if min_price is not None:
            q = q.where(price_col >= min_price)
        if max_price is not None:
            q = q.where(price_col <= max_price)

    # Count before adding sort-only outer joins (stats, form, valuation, open
    # sale), which never affect the matching row count. When min_price or
    # max_price is set, _with_price was already applied as a filter above.
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()

    # Sorting — stats columns require a left-join to aggregated stats
    stats_sort_cols = ("goals", "assists", "appearances", "avg_rating")
    if sort_by in stats_sort_cols:
        stats_agg = (
            select(
                PlayerStats.player_id.label("pid"),
                func.max(PlayerStats.goals).label("s_goals"),
                func.max(PlayerStats.assists).label("s_assists"),
                func.max(PlayerStats.appearances).label("s_appearances"),
                func.max(PlayerStats.avg_rating).label("s_avg_rating"),
            )
            .group_by(PlayerStats.player_id)
            .subquery("stats_agg")
        )
        q = q.outerjoin(stats_agg, Player.id == stats_agg.c.pid)
        order_col = {
            "goals": stats_agg.c.s_goals,
            "assists": stats_agg.c.s_assists,
            "appearances": stats_agg.c.s_appearances,
            "avg_rating": stats_agg.c.s_avg_rating,
        }[sort_by]
    elif sort_by == "form_score":
        form_sub = (
            select(
                PlayerForm.player_id.label("pid"),
                PlayerForm.form_score.label("s_form"),
            )
            .subquery("form_sub")
        )
        q = q.outerjoin(form_sub, Player.id == form_sub.c.pid)
        order_col = form_sub.c.s_form
    elif sort_by == "age":
        order_col = Player.age
    elif sort_by == "value":
        # B3: server-side "best value first". Ranks by fair-value model score
        # minus nominal market_value (desc = most undervalued first); nullslast
        # below handles players with no valuation row or no market_value the
        # same way every other sort here already handles missing data.
        order_col = _latest_valuation_expr() - Player.market_value
    elif sort_by == "price":
        # "Cheapest": what he would cost here (see _with_price).
        if price_col is None:
            q, price_col = _with_price(q)
        order_col = price_col
    else:
        order_col = Player.name

    order_expr = nullslast(order_col.desc()) if sort_dir == "desc" else nullslast(order_col.asc())

    # TX-21: ties (free agents at £0, players with no valuation) came back in
    # any order, so page 2 could repeat or skip page 1's players. The id
    # makes the order total.
    rows = await db.execute(q.order_by(order_expr, Player.id).offset((page - 1) * page_size).limit(page_size))
    return list(rows.scalars()), total


async def list_club_squad(
    db: AsyncSession,
    club_id: uuid.UUID,
    is_authenticated: bool,
    page: int,
    page_size: int,
    *,
    viewer_club_id: uuid.UUID | None = None,
    is_staff: bool = False,
) -> tuple[list[Player], int]:
    """Return players whose current_club_id matches, visibility-filtered, sorted by position.
    A club (and staff) always sees every player in its own squad, even if PRIVATE."""
    visible = [PlayerVisibility.PUBLIC]
    if is_authenticated:
        visible.append(PlayerVisibility.CLUBS_ONLY)
    if is_staff or (viewer_club_id is not None and viewer_club_id == club_id):
        visible.append(PlayerVisibility.PRIVATE)

    position_order = case(
        (Player.position == "GK", 0),
        (Player.position == "DEF", 1),
        (Player.position == "MID", 2),
        (Player.position == "FWD", 3),
        else_=4,
    )

    q = (
        select(Player)
        .where(Player.current_club_id == club_id)
        .where(Player.visibility.in_(visible))
        .options(
            selectinload(Player.current_club),
            selectinload(Player.contracts),
            selectinload(Player.world_team),
        )
    )
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = await db.execute(
        q.order_by(position_order, Player.name, Player.id).offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars()), total


async def list_world_team_squad(
    db: AsyncSession,
    team_id: uuid.UUID,
    page: int,
    page_size: int,
) -> tuple[list[Player], int]:
    """Return players linked to a world_team_id, sorted by position."""
    position_order = case(
        (Player.position == "GK", 0),
        (Player.position == "DEF", 1),
        (Player.position == "MID", 2),
        (Player.position == "FWD", 3),
        else_=4,
    )
    q = (
        select(Player)
        .where(Player.world_team_id == team_id)
        .where(Player.current_club_id.is_(None))
        .where(Player.visibility == PlayerVisibility.PUBLIC)
        .options(selectinload(Player.current_club), selectinload(Player.world_team))
    )
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = await db.execute(
        q.order_by(position_order, Player.name, Player.id).offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars()), total


# ── Contract management ───────────────────────────────────────────────────────


async def create_contract(
    db: AsyncSession,
    player: Player,
    club_id: uuid.UUID,
    start_date: date | None = None,
    end_date: date | None = None,
    wage_weekly: Decimal | None = None,
    release_clause: Decimal | None = None,
    notes: str | None = None,
) -> Contract:
    # Coerce player.id to uuid.UUID — SQLite/aiosqlite may return strings or other types
    player_id = uuid.UUID(str(player.id))
    # Deactivate any existing active contracts for this player
    await db.execute(
        update(Contract)
        .where(and_(Contract.player_id == player_id, Contract.is_active == True))  # noqa: E712
        .values(is_active=False)
    )
    contract = Contract(
        player_id=player_id,
        club_id=club_id,
        start_date=start_date,
        end_date=end_date,
        wage_weekly=wage_weekly,
        release_clause=release_clause,
        notes=notes,
        is_active=True,
    )
    db.add(contract)
    await db.flush()
    await normalize_player_status(db, player)
    return contract


async def deactivate_contract(db: AsyncSession, contract: Contract, player: Player) -> None:
    contract.is_active = False
    await db.flush()
    await normalize_player_status(db, player)


def compute_wage_fit(
    player_wage_weekly: Decimal | None, club_wage_remaining_weekly: Decimal | None
) -> "WageFit | None":
    """B4: null when there's nothing to compare — no prospective wage figure
    for the player, or the viewer isn't a club with wage room of its own."""
    from app.players.schemas import WageFit

    if player_wage_weekly is None or club_wage_remaining_weekly is None:
        return None
    room_after = club_wage_remaining_weekly - player_wage_weekly
    return WageFit(fits=room_after >= 0, wage_room_after=room_after)


# ── Contract confidentiality ────────────────────────────────────────────────

# A contract's private terms split into two tiers:
# - Employment terms (`wage_weekly`, `start_date`): holding club, staff, the
#   player himself, and his mandated agent.
# - Club-internal terms (`club_valuation`, `notes`): holding club and staff
#   ONLY — never rival clubs, agents, or the player.
# Release clause and end date are not private: a buyer needs the clause to
# trigger it, and the end date drives the market.
CONTRACT_PRIVATE_FIELDS = ("wage_weekly", "start_date")
CLUB_INTERNAL_CONTRACT_FIELDS = ("club_valuation", "notes")
PRIVATE_CONTRACT_FIELDS = CONTRACT_PRIVATE_FIELDS + CLUB_INTERNAL_CONTRACT_FIELDS


# "Not worked out yet": a list endpoint passes the viewer's club id (or None
# for no club) so these checks don't look it up again for every row (TX-20).
UNRESOLVED = object()


async def viewer_club_id_for(db: AsyncSession, user, viewer_club_id=UNRESOLVED):
    if viewer_club_id is not UNRESOLVED:
        return viewer_club_id
    from app.clubs.service import get_club_for_user

    club = await get_club_for_user(db, user.id)
    return club.id if club is not None else None


async def can_see_club_internal_contract_terms(db: AsyncSession, user, contract,
                                               *, viewer_club_id=UNRESOLVED) -> bool:
    """Whether `user` may see the holding club's internal valuation and notes
    on a contract: the holding club (any member) or TransferEx staff only."""
    if user is None or contract is None:
        return False
    if user.is_superuser:
        return True
    club_id = await viewer_club_id_for(db, user, viewer_club_id)
    return club_id is not None and club_id == contract.club_id


async def can_see_contract_terms(db: AsyncSession, user, contract, *, viewer_club_id=UNRESOLVED) -> bool:
    """Whether `user` may see a contract's employment terms (wage, start date):
    the club that holds it (any of its members), TransferEx staff, the player
    himself, or his agent under an active mandate. Never a rival club."""
    if user is None or contract is None:
        return False
    if not user.is_superuser:
        viewer_club_id = await viewer_club_id_for(db, user, viewer_club_id)
    if await can_see_club_internal_contract_terms(db, user, contract, viewer_club_id=viewer_club_id):
        return True
    from app.auth.models import AgentProfile, PlayerProfile
    from app.mandates.models import Mandate, MandateStatus

    if viewer_club_id is not None:
        return False
    if (await db.execute(select(PlayerProfile.id).where(
            PlayerProfile.user_id == user.id, PlayerProfile.player_id == contract.player_id))).first():
        return True
    return (await db.execute(
        select(Mandate.id).join(AgentProfile, AgentProfile.id == Mandate.agent_id).where(
            AgentProfile.user_id == user.id, Mandate.player_id == contract.player_id,
            Mandate.status == MandateStatus.ACTIVE)
    )).first() is not None


async def contract_for_viewer(db: AsyncSession, user, contract, *, viewer_club_id=UNRESOLVED):
    """The contract as `user` may see it: club-internal fields blanked outside
    the holding club/staff; employment terms blanked unless `can_see_contract_terms`.
    None for a signed-out visitor."""
    from app.players.schemas import ContractResponse

    if contract is None or user is None:
        return None
    data = ContractResponse.model_validate(contract)
    if not user.is_superuser:
        viewer_club_id = await viewer_club_id_for(db, user, viewer_club_id)
    if not await can_see_club_internal_contract_terms(db, user, contract, viewer_club_id=viewer_club_id):
        for field in CLUB_INTERNAL_CONTRACT_FIELDS:
            setattr(data, field, None)
    if not await can_see_contract_terms(db, user, contract, viewer_club_id=viewer_club_id):
        for field in CONTRACT_PRIVATE_FIELDS:
            setattr(data, field, None)
    return data


async def record_view(db: AsyncSession, viewer_club_id: uuid.UUID, player) -> None:
    """Count a club opening a player it doesn't own (AI analyst spec,
    decision 2). Once per club, player and day, with a count; its own players
    are never counted. A failure never breaks the page."""
    from datetime import date as _date

    from sqlalchemy.exc import IntegrityError

    from app.players.models import PlayerView

    owner = await get_owning_club_id(db, player)
    if owner is not None and str(owner) == str(viewer_club_id):
        return
    today = _date.today()
    try:
        row = (await db.execute(select(PlayerView).where(
            PlayerView.club_id == viewer_club_id, PlayerView.player_id == player.id, PlayerView.day == today,
        ))).scalar_one_or_none()
        if row is None:
            db.add(PlayerView(club_id=viewer_club_id, player_id=player.id, day=today, count=1))
        else:
            row.count += 1
        await db.commit()
    except IntegrityError:
        await db.rollback()  # another request counted it first today

