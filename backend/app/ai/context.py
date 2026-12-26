"""What the model is told about one player (squad fit)."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def latest_season(db: AsyncSession, player) -> dict:
    """The latest season, every club competition added up, as the player's page shows it."""
    from app.players.ledger import aggregate, build_ledger

    seasons = (await build_ledger(db, player, include_injuries=False))["seasons"]
    latest = [x for x in seasons if x["season"] == seasons[0]["season"]]
    if not latest:
        return {}
    totals = aggregate([x["totals"] for x in latest])
    stats = {"season": latest[0]["label"], "appearances": totals["apps"], "goals": totals["goals"],
             "assists": totals["assists"], "minutes": totals["minutes"] or None}
    return {k: v for k, v in stats.items() if v is not None}


async def build_player_context(db: AsyncSession, player_id: uuid.UUID, viewer_club_id: uuid.UUID | None = None) -> dict:
    """Assemble player stats/profile for LLM context. The contract wage and
    the holding club's valuation are included only when `viewer_club_id`
    holds the contract; another club gets the public wage estimate."""
    from app.clubs.models import Club
    from app.players.models import Contract, Player, PlayerVisibility
    from app.stats.models import PlayerForm

    player = await db.get(Player, player_id)
    if not player:
        return {}
    if player.visibility == PlayerVisibility.PRIVATE and (
        viewer_club_id is None or player.current_club_id != viewer_club_id
    ):
        return {}

    current_club: Club | None = None
    if player.current_club_id:
        current_club = await db.get(Club, player.current_club_id)

    contract_result = await db.execute(
        select(Contract)
        .where(Contract.player_id == player_id, Contract.is_active == True)  # noqa: E712
        .limit(1)
    )
    contract = contract_result.scalar_one_or_none()

    form_result = await db.execute(
        select(PlayerForm).where(PlayerForm.player_id == player_id)
    )
    form = form_result.scalar_one_or_none()

    return {
        "name": player.name,
        "age": player.age,
        "position": player.position.value if player.position else None,
        "nationality": player.nationality,
        "current_club": current_club.name if current_club else None,
        "current_club_league": current_club.league_name if current_club else None,
        "status": player.status.value if player.status else None,
        "height": player.height,
        "weight": player.weight,
        "contract_end": contract.end_date.isoformat() if contract and contract.end_date else None,
        **({
            "wage_weekly": float(contract.wage_weekly) if contract.wage_weekly else None,
            "club_valuation": float(contract.club_valuation) if contract.club_valuation else None,
        } if contract is not None and contract.club_id == viewer_club_id else {
            "wage_weekly_estimate": float(player.wage_weekly) if player.wage_weekly else None,
        }),
        "release_clause": float(contract.release_clause) if contract and contract.release_clause else None,
        "form_score": float(form.form_score) if form else None,
        "form_trend": float(form.trend) if form and form.trend else None,
        "stats": await latest_season(db, player),
    }
