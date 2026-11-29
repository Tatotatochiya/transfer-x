#!/usr/bin/env python
"""
Promotion and relegation: keep TransferX's playable clubs to the Premier
League clubs of the current season (docs/feature_spec/leagues-and-club-teams
§5.1).

First it brings world teams up to the season, from the refresh's player stats:
each team's league becomes the domestic league it plays in this season (a
missing team is created, its crest fetched), and each player not under
contract at a TransferX club is linked to the team he plays for now. A
contract at a TransferX club is never changed.

Then it reads the season's Premier League from API-Football (/teams, one
call), and:

- a TransferX club in the Premier League last season but not this one is
  relegated: its league becomes the one its world team plays in now (the
  Championship, usually), and it is no longer playable (Club.playable). It
  keeps its account, squad, history and finances; it can't trade, and no one
  can make it an offer or enquiry;
- a Premier League club with no TransferX club is promoted: it is onboarded
  as the other clubs were (onboard_premier_league_clubs.onboard_club): owner
  account <name>@transferx.com, finance, and a contract for its squad;
- a club that isn't playable and is back in the Premier League is playable
  again.

Each change is an audit event on the club. Idempotent; one transaction;
--dry-run rolls it back. Run it after the refresh has synced the new season
(the EFL leagues too, so a relegated club's new league is known).

Usage (inside Docker):
    docker compose exec api python scripts/apply_season_change.py --dry-run
    docker compose exec api python scripts/apply_season_change.py --budget 60
"""

import argparse
import asyncio
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from onboard_premier_league_clubs import PREMIER_LEAGUE, SEED, onboard_club  # noqa: E402

from app.audit import service as audit_service  # noqa: E402
from app.players.models import Player  # noqa: E402
from app.stats.models import PlayerStats  # noqa: E402
from app.vendor.client import VENDOR  # noqa: E402
from app.clubs.models import Club  # noqa: E402
from app.config import settings  # noqa: E402
from app.world.models import WorldLeague, WorldTeam  # noqa: E402

PREMIER_LEAGUE_ID = "39"


def premier_league_teams(season: int) -> set[str]:
    with httpx.Client(base_url=settings.api_football_base_url,
                      headers={"x-apisports-key": settings.apisports_key}, timeout=30) as c:
        body = c.get("/teams", params={"league": PREMIER_LEAGUE_ID, "season": season}).json()
    if body.get("errors"):
        sys.exit(f"API-Football: {body['errors']}")
    names = {t["team"]["name"] for t in body["response"]}
    if len(names) != 20:
        sys.exit(f"Expected 20 Premier League teams for {season}, got {len(names)}: stopping")
    return names


async def team_crest(vendor_id: str) -> tuple[str | None, str | None]:
    async with httpx.AsyncClient(base_url=settings.api_football_base_url,
                                 headers={"x-apisports-key": settings.apisports_key}, timeout=30) as c:
        rows = (await c.get("/teams", params={"id": vendor_id})).json().get("response") or []
    team = rows[0]["team"] if rows else {}
    return team.get("logo"), team.get("country")


async def update_world_teams(db, season: int) -> None:
    """Each team's league this season, and each uncontracted player's team now."""
    leagues = {
        wl.league_id: wl.name for wl in (await db.execute(select(WorldLeague))).scalars()
        if Club(league_name=wl.name).masking_league  # domestic leagues only, not cups or Europe
    }
    rows = (await db.execute(
        select(PlayerStats.player_id, PlayerStats.team_vendor_id, PlayerStats.team_name,
               PlayerStats.league_id, PlayerStats.minutes)
        .where(PlayerStats.season == str(season), PlayerStats.league_id.in_(list(leagues)),
               PlayerStats.team_vendor_id.isnot(None))
    )).all()

    # A team's league: the one most of its players' rows are in.
    team_league: dict[str, dict[str, int]] = {}
    names: dict[str, str] = {}
    for _, team, name, league, _ in rows:
        team_league.setdefault(str(team), {}).setdefault(league, 0)
        team_league[str(team)][league] += 1
        names[str(team)] = name
    by_vendor = {t.vendor_id: t for t in (await db.execute(select(WorldTeam).where(WorldTeam.vendor == VENDOR))).scalars()}
    moved = created = 0
    for vid, counts in team_league.items():
        league = leagues[max(counts, key=counts.get)]
        team = by_vendor.get(vid)
        if team is None:
            crest, country = await team_crest(vid)
            team = WorldTeam(vendor=VENDOR, vendor_id=vid, name=names[vid], crest_url=crest, country=country)
            db.add(team)
            by_vendor[vid] = team
            created += 1
        if team.league_name != league:
            moved += 1
        team.league_name, team.season = league, str(season)
    await db.flush()

    # A player's team now: the one he has most minutes for this season.
    best: dict = {}
    for player_id, team, _, _, minutes in rows:
        if player_id not in best or (minutes or 0) > best[player_id][1]:
            best[player_id] = (str(team), minutes or 0)
    uncontracted = {p.id: p for p in (await db.execute(
        select(Player).where(Player.id.in_(list(best)), Player.current_club_id.is_(None))
    )).scalars()}
    relinked = 0
    for player_id, (vid, _) in best.items():
        player = uncontracted.get(player_id)
        if player is not None and player.world_team_id != by_vendor[vid].id:
            player.world_team_id = by_vendor[vid].id
            relinked += 1
    await db.flush()
    print(f"World teams: {created} created, {moved} changed league; {relinked} players relinked to their team now")


async def main(args) -> None:
    random.seed(SEED)
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_factory() as db:
        season = args.season or int((await db.execute(
            select(WorldLeague.season).where(WorldLeague.league_id == PREMIER_LEAGUE_ID)
        )).scalar_one())
        await update_world_teams(db, season)
        league = premier_league_teams(season)
        print(f"Premier League {season}/{(season + 1) % 100:02d}: {len(league)} teams")

        async def world_team(name: str) -> WorldTeam | None:
            return (await db.execute(
                select(WorldTeam).where(func.lower(WorldTeam.name) == name.lower())
                .order_by(WorldTeam.season.desc())
            )).scalars().first()

        async def record(club: Club, what: str, payload: dict) -> None:
            await audit_service.emit(db, entity_type="CLUB", entity_id=club.id, action="CLUB_SEASON_CHANGE",
                                     payload={"season": season, **payload}, description=what)

        clubs = (await db.execute(select(Club))).scalars().all()
        by_name = {c.name.lower(): c for c in clubs}
        changes = 0

        for club in clubs:
            in_league = club.name in league
            if club.league_name == PREMIER_LEAGUE and club.playable and not in_league:
                team = await world_team(club.name)
                now_in = team.league_name if team and team.league_name != PREMIER_LEAGUE else None
                club.league_name = now_in
                club.playable = False
                await record(club, f"Relegated: now {now_in or 'outside the leagues synced'}, not playable",
                             {"league": now_in, "playable": False})
                print(f"  relegated  {club.name} → {now_in or '?'} (not playable)")
                changes += 1
            elif in_league and not club.playable:
                club.league_name = PREMIER_LEAGUE
                club.playable = True
                await record(club, "Promoted: back in the Premier League, playable", {"league": PREMIER_LEAGUE, "playable": True})
                print(f"  promoted   {club.name} (playable again)")
                changes += 1

        today = date.today()
        for name in sorted(league):
            if name.lower() in by_name:
                continue
            team = await world_team(name)
            if team is None:
                print(f"  promoted   {name}: no world team found — sync the season first; skipped")
                continue
            club = await onboard_club(db, name, args.budget, team, args.password, today)
            await db.flush()
            await record(club, "Promoted: onboarded as a Premier League club", {"league": PREMIER_LEAGUE, "playable": True})
            print(f"  promoted   {name} (onboarded)")
            changes += 1

        print(f"Changes: {changes}")
        if args.dry_run:
            await db.rollback()
            print("Dry run — nothing written.")
        else:
            await db.commit()
            print("Written.")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--season", type=int, help="API-Football's starting year (default: the Premier League's in world_leagues)")
    parser.add_argument("--budget", type=int, default=60, help="£m transfer budget for each promoted club")
    parser.add_argument("--password", default="password123")
    asyncio.run(main(parser.parse_args()))
