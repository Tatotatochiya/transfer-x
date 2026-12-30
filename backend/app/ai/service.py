"""AI player search: the model turns a description into filters, and the
database does the search."""
from __future__ import annotations

import uuid

from sqlalchemy import nullslast, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import chat, parse_object
from app.ai.prompts import get_prompt
from app.ai.schemas import NLPlayerSearchResult, NLSearchResponse, ParsedFilters
from app.ai.text import clean


def _number(v) -> float | None:
    """A model-supplied number, or None if it isn't one (or is negative)."""
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def _int(v) -> int | None:
    n = _number(v)
    return int(n) if n is not None and 0 < n <= 120 else None


async def nl_player_search(
    db: AsyncSession,
    query: str,
    user_id: uuid.UUID | None = None,
    buyable: bool = True,
    viewer_club_id: uuid.UUID | None = None,
) -> NLSearchResponse:
    """Parse a natural language query into filters, then execute a DB search."""
    from app.clubs.models import Club
    from app.players.models import Player, PlayerPosition, PlayerVisibility
    from app.stats.models import PlayerForm

    # Step 1: LLM parses the query into structured filters
    messages = [
        {"role": "system", "content": get_prompt("SYSTEM_SEARCH")},
        {"role": "user", "content": get_prompt("NL_SEARCH_PARSE").format(query=query)},
    ]
    raw = await chat(messages, user_id=user_id, endpoint="player-search", max_tokens=500)
    data = parse_object(raw)
    given = data.get("positions") or data.get("position") or []
    positions = [p for p in ([given] if isinstance(given, str) else given) if p in {x.value for x in PlayerPosition}]

    parsed = ParsedFilters(
        position=positions[0] if len(positions) == 1 else None,
        positions=positions,
        min_age=data.get("min_age"),
        max_age=data.get("max_age"),
        min_form_score=data.get("min_form_score"),
        nationalities=data.get("nationalities") or None,
        min_height_cm=data.get("min_height_cm"),
        open_to_offers=data.get("open_to_offers"),
        buyable=buyable,
        min_value=_number(data.get("min_value")),
        max_value=_number(data.get("max_value")),
        contract_ends_within_months=_int(data.get("contract_ends_within_months")),
        max_wage_weekly=_number(data.get("max_wage_weekly")),
        league=(str(data["league"]).strip() or None) if data.get("league") else None,
        interpreted_as=clean(data.get("interpreted_as"), words=20) or query,
        not_searched=[clean(x, words=5) for x in data.get("not_searched") or [] if isinstance(x, str)][:4],
    )

    # Step 2: Build DB query from parsed filters
    from app.world.models import WorldTeam

    stmt = (
        select(Player, PlayerForm, Club, WorldTeam)
        .outerjoin(PlayerForm, PlayerForm.player_id == Player.id)
        .outerjoin(Club, Club.id == Player.current_club_id)
        .outerjoin(WorldTeam, WorldTeam.id == Player.world_team_id)
    )
    if viewer_club_id is not None:
        from sqlalchemy import or_ as _or
        stmt = stmt.where(_or(Player.visibility != PlayerVisibility.PRIVATE, Player.current_club_id == viewer_club_id))
    else:
        stmt = stmt.where(Player.visibility != PlayerVisibility.PRIVATE)

    if positions:
        stmt = stmt.where(Player.position.in_([PlayerPosition(p) for p in positions]))
    if parsed.min_age is not None:
        stmt = stmt.where(Player.age >= parsed.min_age)
    if parsed.max_age is not None:
        stmt = stmt.where(Player.age <= parsed.max_age)
    if parsed.nationalities:
        from sqlalchemy import or_
        nat_filters = [Player.nationality.ilike(f"%{n}%") for n in parsed.nationalities]
        stmt = stmt.where(or_(*nat_filters))
    if parsed.min_height_cm is not None:
        from sqlalchemy import Integer, cast, func
        numeric_height = cast(func.regexp_replace(Player.height, r"[^0-9]", "", "g"), Integer)
        stmt = stmt.where(
            Player.height.isnot(None),
            Player.height != "",
            numeric_height >= parsed.min_height_cm,
        )
    if parsed.open_to_offers:
        stmt = stmt.where(Player.open_to_offers == True)  # noqa: E712
    if parsed.min_form_score is not None:
        stmt = stmt.where(PlayerForm.form_score >= parsed.min_form_score)
    if buyable:
        # The same rule as the market's buyable filter (players.service).
        from app.players.models import PlayerStatus
        stmt = stmt.where(Player.status.in_([PlayerStatus.CONTRACTED, PlayerStatus.FREE_AGENT]))
    if parsed.league:
        from sqlalchemy import or_
        # A TransferEx club's league, else the vendor team's competition.
        stmt = stmt.where(or_(Club.league_name.ilike(f"%{parsed.league}%"),
                              WorldTeam.league_name.ilike(f"%{parsed.league}%")))

    # Price, contract and wage are worked out per player below, so take a
    # wider pool when one of them filters.
    later = any(v is not None for v in (parsed.min_value, parsed.max_value,
                                        parsed.contract_ends_within_months, parsed.max_wage_weekly))
    stmt = stmt.order_by(nullslast(PlayerForm.form_score.desc()), Player.name).limit(2000 if later else 20)
    rows = (await db.execute(stmt)).all()

    # Step 3: price, contract end and wage for each, the filters that need
    # them, and why each player matched.
    from datetime import date

    from app.ai.assist import _contract_ends
    from app.common.dates import add_months
    from app.lite.service import player_prices
    from app.players.models import Contract

    pool = [p for p, *_ in rows]
    prices = await player_prices(db, pool)
    ends = await _contract_ends(db, pool)
    # Confidential Contract.wage_weekly is readable only for the caller's own
    # club; rival clubs' players use only the public estimate on Player.wage_weekly.
    own_wages = dict((await db.execute(
        select(Contract.player_id, Contract.wage_weekly).where(
            Contract.player_id.in_([p.id for p in pool]),
            Contract.is_active.is_(True),
            Contract.club_id == viewer_club_id,
        )
    )).all()) if pool and viewer_club_id is not None else {}
    today = date.today()
    horizon = (add_months(today, parsed.contract_ends_within_months)
               if parsed.contract_ends_within_months is not None else None)

    def money(v: float) -> str:
        return f"£{v / 1e6:.1f}m".replace(".0m", "m") if v >= 1e6 else f"£{v / 1e3:.0f}k"

    players = []
    for p, form, club, team in rows:
        price, basis, _ = prices.get(p.id, (None, None, None))
        end = ends.get(p.id) or p.contract_expiry
        raw_wage = own_wages.get(p.id) if p.id in own_wages else p.wage_weekly
        wage = float(raw_wage) if raw_wage is not None else None
        if parsed.min_value is not None and (price is None or price < parsed.min_value):
            continue
        if parsed.max_value is not None and (price is None or price > parsed.max_value):
            continue
        if horizon is not None and (end is None or not today <= end <= horizon):
            continue
        if parsed.max_wage_weekly is not None and (wage is None or wage > parsed.max_wage_weekly):
            continue
        why = []
        if positions and p.position:
            why.append(p.position.value)
        if (parsed.min_age is not None or parsed.max_age is not None) and p.age:
            why.append(f"aged {p.age}")
        if parsed.nationalities and p.nationality:
            why.append(p.nationality)
        if parsed.min_form_score is not None and form:
            why.append(f"form {float(form.form_score):.0f}")
        if (parsed.min_value is not None or parsed.max_value is not None) and price is not None:
            why.append("free agent" if basis == "free agent" else f"{money(price)}{'' if basis == 'listed' else ' (estimate)'}")
        if horizon is not None and end:
            why.append(f"contract ends {end.strftime('%b %Y')}")
        if parsed.max_wage_weekly is not None and wage is not None:
            why.append(f"{money(wage)} a week")
        if parsed.league:
            why.append((club.league_name if club and club.league_name else team.league_name if team else None) or parsed.league)
        players.append(NLPlayerSearchResult(
            player_id=str(p.id),
            name=p.name,
            age=p.age,
            position=p.position.value if p.position else None,
            nationality=p.nationality,
            current_club=club.name if club else (team.name if team else None),
            form_score=float(form.form_score) if form else None,
            open_to_offers=p.open_to_offers,
            price=round(price) if price is not None else None,
            price_basis=basis,
            contract_ends=end.isoformat() if end else None,
            wage_weekly=wage,
            why=why,
        ))
        if len(players) == 20:
            break

    return NLSearchResponse(players=players, filters=parsed, total=len(players))
