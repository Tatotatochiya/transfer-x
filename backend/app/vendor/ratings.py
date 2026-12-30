"""API-Football's ratings, with the ones that aren't ratings taken out.

From September 2026 it sends a match rating of 0 for a player who didn't get
on, and its own season averages have been too low for many players: 4.94 for a
defender whose rated matches average 6.91. So a 0 is never stored, and this
season's averages come from the matches we hold where they cover enough of his
minutes.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.vendor.client import VENDOR

# The first season whose averages need checking; earlier ones are sound.
FIRST_SEASON = 2026
# Share of his minutes the rated matches must cover to replace the average.
MIN_COVER = 0.6
# Under this a season average isn't believable: 8 of 11,783 from three or more
# games in 2024 and 2025 were, against 481 of 5,882 in 2026.
LOWEST_BELIEVABLE = 5.5
# Rated matches needed to replace an average that isn't believable.
MIN_MATCHES = 3


def parse_rating(raw) -> Decimal | None:
    """A rating as sent ("7.5"), or None for a missing one or a 0."""
    try:
        value = round(float(raw), 2)
    except (TypeError, ValueError):
        return None
    return Decimal(str(value)) if value > 0 else None


def season_average(average: float | None, minutes: int, matches: list[tuple[int, float]]) -> float | None:
    """His season average, given the provider's and his (minutes, rating) in
    the matches we hold. A plain mean, as the provider's is."""
    ours = sum(r for _, r in matches) / len(matches) if matches else None
    if ours is not None and minutes and sum(m for m, _ in matches) >= MIN_COVER * minutes:
        return ours
    if average is None or average >= LOWEST_BELIEVABLE:
        return average
    return ours if len(matches) >= MIN_MATCHES else None


async def correct_season_averages(db: AsyncSession, season: int, *, league_id: int | str | None = None,
                                  team_vendor_id: int | str | None = None,
                                  player_id: uuid.UUID | None = None) -> int:
    """Correct the stored averages for one season. Every sync that writes
    them calls this before it commits, so the provider's are never shown.
    Returns the rows changed."""
    from app.stats.models import PlayerFixtureRating, PlayerStats

    if season < FIRST_SEASON:
        return 0
    rows = select(PlayerStats).where(PlayerStats.vendor == VENDOR, PlayerStats.season == str(season),
                                     PlayerStats.minutes > 0)
    match = PlayerFixtureRating
    rated = select(match.player_id, match.team_vendor_id, match.league_name, match.minutes, match.rating).where(
        match.fixture_date >= date(season, 7, 1), match.fixture_date < date(season + 1, 7, 1), match.rating > 0)
    if league_id is not None:
        rows = rows.where(PlayerStats.league_id == str(league_id))
    if team_vendor_id is not None:
        rows = rows.where(PlayerStats.team_vendor_id == str(team_vendor_id))
        rated = rated.where(match.team_vendor_id == str(team_vendor_id))
    if player_id is not None:
        rows = rows.where(PlayerStats.player_id == player_id)
        rated = rated.where(match.player_id == player_id)

    await db.flush()
    matches: dict[tuple, list[tuple[int, float]]] = defaultdict(list)
    for pid, team, league, minutes, rating in (await db.execute(rated)).all():
        matches[pid, team, league].append((minutes or 0, float(rating)))
    changed = 0
    for row in (await db.execute(rows)).scalars():
        average = season_average(float(row.avg_rating) if row.avg_rating is not None else None, row.minutes,
                                 matches.get((row.player_id, row.team_vendor_id, row.league_name), []))
        new = Decimal(str(round(average, 2))) if average is not None else None
        if new != row.avg_rating:
            row.avg_rating = new
            changed += 1
    await db.flush()
    return changed


async def season_averages(db: AsyncSession) -> dict[tuple, float]:
    """The corrected averages, by (player, season, competition, club)."""
    from app.stats.models import PlayerStats

    return {(r.player_id, r.season, r.league_id, r.team_vendor_id): float(r.avg_rating) for r in (await db.execute(
        select(PlayerStats.player_id, PlayerStats.season, PlayerStats.league_id, PlayerStats.team_vendor_id,
               PlayerStats.avg_rating)
        .where(PlayerStats.vendor == VENDOR, PlayerStats.avg_rating.is_not(None),
               PlayerStats.season >= str(FIRST_SEASON))
    )).all()}


def with_average(player_id: uuid.UUID, payload: dict, averages: dict[tuple, float]) -> dict:
    """A stored snapshot for the form score. One whose average isn't
    believable gets the corrected one, when there is one."""
    games, league, team = (payload.get(k) or {} for k in ("games", "league", "team"))
    sent = parse_rating(games.get("rating"))
    if sent is not None and sent >= LOWEST_BELIEVABLE:
        return payload
    ours = averages.get((player_id, str(league.get("season")), str(league.get("id")), str(team.get("id"))))
    return {**payload, "games": {**games, "rating": ours}} if ours is not None else payload
