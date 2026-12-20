"""Asking TransferEx to bring an outside club in (leagues-and-club-teams spec
§5.3; product review 2026-11-15 §5.1, option 1).

A player at a club that isn't on TransferEx can't be bought: an offer could
never be answered. His page lets a buying club say it wants that club here.
Staff see the demand for each outside club and invite the ones clubs want.

Confidential: a request is seen by the club that made it and by TransferEx
staff. Never by the outside club, and never by another club.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import service as audit_service
from app.clubs.models import Club
from app.players.models import Player, PlayerStatus
from app.world.models import BringInRequest, WorldTeam

NOT_OUTSIDE = "His club is on TransferEx already: make an offer or ask his club."
NO_TEAM = "We don't know which club he plays for, so we can't ask them."


async def outside_team(db: AsyncSession, player: Player) -> WorldTeam:
    """The outside club he plays for. Raises ValueError when he isn't at one."""
    if player.status != PlayerStatus.EXTERNAL:
        raise ValueError(NOT_OUTSIDE)
    team = await db.get(WorldTeam, player.world_team_id) if player.world_team_id else None
    if team is None:
        raise ValueError(NO_TEAM)
    from app.world import service as world_service

    if team.id in await world_service.resolve_playable_club_ids(db, [team]):
        raise ValueError("His club is on TransferEx already; TransferEx staff still need to confirm his squad registration.")
    return team


async def latest_for_club(db: AsyncSession, club_id: uuid.UUID, team_id: uuid.UUID) -> BringInRequest | None:
    """The club's latest request for this outside club, from any player's page."""
    return (await db.execute(
        select(BringInRequest)
        .where(BringInRequest.club_id == club_id, BringInRequest.world_team_id == team_id)
        .order_by(BringInRequest.created_at.desc())
    )).scalars().first()


async def request(
    db: AsyncSession, *, player: Player, club: Club, user_id: uuid.UUID | None
) -> tuple[BringInRequest, bool]:
    """Record the club's interest; (the request, whether it's new). Asking
    again about the same player changes nothing."""
    team = await outside_team(db, player)
    existing = (await db.execute(select(BringInRequest).where(
        BringInRequest.club_id == club.id, BringInRequest.world_team_id == team.id,
        BringInRequest.player_id == player.id,
    ))).scalar_one_or_none()
    if existing is not None:
        return existing, False
    row = BringInRequest(club_id=club.id, world_team_id=team.id, player_id=player.id, requested_by_user_id=user_id)
    db.add(row)
    await db.flush()
    await audit_service.emit(
        db, entity_type="CLUB", entity_id=club.id, action="BRING_IN_REQUESTED", actor_user_id=user_id,
        payload={"world_team_id": str(team.id), "world_team": team.name, "player_id": str(player.id)},
        description=f"Asked TransferEx to bring in {team.name}, for {player.name}",
    )
    await db.refresh(row)
    return row, True


async def demand(db: AsyncSession) -> list[dict]:
    """Every outside club asked for, most-wanted first: how many clubs asked,
    which, and about which players. Staff only."""
    rows = (await db.execute(
        select(BringInRequest, Club.name, Player.name)
        .join(Club, Club.id == BringInRequest.club_id)
        .outerjoin(Player, Player.id == BringInRequest.player_id)
    )).all()
    if not rows:
        return []
    team_ids = {r.world_team_id for r, _, _ in rows}
    teams = {t.id: t for t in (await db.execute(select(WorldTeam).where(WorldTeam.id.in_(team_ids)))).scalars()}
    # A team already on TransferEx by name: staff may have brought it in since.
    names = {t.name.lower() for t in teams.values()}
    on_platform = set((await db.execute(
        select(func.lower(Club.name)).where(func.lower(Club.name).in_(names))
    )).scalars())

    out: dict[uuid.UUID, dict] = {}
    for req, club_name, player_name in rows:
        team = teams.get(req.world_team_id)
        if team is None:
            continue
        entry = out.setdefault(team.id, {
            "world_team_id": team.id, "name": team.name, "crest_url": team.crest_url,
            "league": team.league_name, "country": team.country,
            "on_transferx": team.name.lower() in on_platform,
            "clubs": set(), "players": set(), "requests": 0,
            "first_requested_at": req.created_at, "last_requested_at": req.created_at,
        })
        entry["clubs"].add(club_name)
        if player_name:
            entry["players"].add(player_name)
        entry["requests"] += 1
        entry["first_requested_at"] = min(entry["first_requested_at"], req.created_at)
        entry["last_requested_at"] = max(entry["last_requested_at"], req.created_at)
    result = [{**e, "clubs": sorted(e["clubs"]), "players": sorted(e["players"])} for e in out.values()]
    return sorted(result, key=lambda e: (-len(e["clubs"]), -e["requests"], e["name"]))
