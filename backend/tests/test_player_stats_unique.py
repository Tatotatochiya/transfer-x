"""One player_stats row per player, source, season, competition and club.

Overlapping imports used to be able to store the same row twice, which counted
a season's minutes twice in the fair-value model (migration 0139)."""

import importlib.util
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.players.models import Player
from app.stats.models import PlayerStats
from app.stats.service import insert_stats_row
from app.vendor.history import sync_player_season
from app.vendor.sync import VENDOR

CITY = {"league_id": "39", "team_vendor_id": "50", "team_name": "Manchester City"}


async def _player(db) -> Player:
    player = Player(name="Twice Stored", position="FWD", vendor_id="1100")
    db.add(player)
    await db.flush()
    return player


async def _rows(db, player_id) -> list[PlayerStats]:
    q = select(PlayerStats).where(PlayerStats.player_id == player_id).order_by(PlayerStats.minutes)
    return list((await db.execute(q)).scalars())


def _migration():
    path = Path(__file__).parents[1] / "migrations/versions/0139_unique_player_stats.py"
    spec = importlib.util.spec_from_file_location("m0139", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_the_migration_keeps_the_latest_row_of_each_pair(db):
    player_id = (await _player(db)).id
    await db.execute(sa.text("DROP INDEX uq_player_stats_row"))

    def row(minutes, day, **over):
        return PlayerStats(**{"player_id": player_id, "vendor": VENDOR, "season": "2024", "minutes": minutes,
                              "updated_at": datetime(2026, 10, day), **CITY, **over})

    db.add_all([
        row(100, 1), row(2741, 2),  # the same row twice: the later one stays
        row(300, 1, season="2023"), row(None, 1, season="2023"),  # same time: the one with minutes stays
        row(400, 1, team_vendor_id="60", team_name="West Brom"),  # another club, same league and season
        row(500, 1, league_id="2"), row(600, 1, vendor="other"),
        row(700, 1, league_id=None, team_vendor_id=None, team_name=None),
        row(700, 2, league_id=None, team_vendor_id=None, team_name=None),  # blanks count as equal
    ])
    await db.flush()

    def run(connection):
        with Operations.context(MigrationContext.configure(connection)):
            _migration().upgrade()

    await (await db.connection()).run_sync(run)
    db.expire_all()
    assert [r.minutes for r in await _rows(db, player_id)] == [300, 400, 500, 600, 700, 2741]

    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            db.add(row(1, 3))


async def test_an_overlapping_insert_updates_the_row_already_there(db):
    player = await _player(db)
    key = {"player_id": player.id, "vendor": VENDOR, "season": "2024", **CITY}
    first = await insert_stats_row(db, **key, minutes=2000, goals=15, saves=1)
    second = await insert_stats_row(db, **key, minutes=2741, goals=22, saves=None)
    assert second.id == first.id
    assert [(r.minutes, r.goals, r.saves) for r in await _rows(db, player.id)] == [(2741, 22, 1)]

    # The rest of the import carries on in the same transaction.
    await insert_stats_row(db, **{**key, "season": "2025"}, minutes=2958)
    await db.commit()
    assert len(await _rows(db, player.id)) == 2


async def test_a_different_broken_rule_is_still_an_error(db):
    player = await _player(db)
    with pytest.raises(IntegrityError):
        await insert_stats_row(db, player_id=player.id, vendor=None, season="2024", **CITY)


async def test_the_history_import_updates_the_clubs_own_row_not_one_with_no_club(db):
    """Some old rows have no club. Giving one of them the club, when the club
    already has its row, would clash."""
    player = await _player(db)
    db.add(PlayerStats(player_id=player.id, vendor=VENDOR, season="2024", league_id="39", minutes=1))
    await db.flush()
    db.add(PlayerStats(player_id=player.id, vendor=VENDOR, season="2024", minutes=2000, **CITY))
    await db.flush()
    api = AsyncMock()
    api._get.return_value = {"response": [{"statistics": [{
        "team": {"id": 50, "name": "Manchester City"},
        "league": {"id": 39, "name": "Premier League", "season": 2024}, "games": {"minutes": 2741},
    }]}]}
    assert await sync_player_season(db, player, 2024, api) == 1
    assert [(r.team_vendor_id, r.minutes) for r in await _rows(db, player.id)] == [(None, 1), ("50", 2741)]
