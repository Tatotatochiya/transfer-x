"""API-Football's ratings: 0 isn't one, and this season's averages are checked
against his matches (app/vendor/ratings.py)."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.jobs.daily_refresh import step_form
from app.players.models import Player, PlayerPosition, PlayerStatus
from app.stats.models import PlayerFixtureRating, PlayerForm, PlayerStats, PlayerStatsSnapshot
from app.vendor.client import VENDOR
from app.vendor.form import compute_form_score
from app.vendor.history import store_fixture_ratings
from app.vendor.ratings import correct_season_averages, parse_rating, season_average
from app.vendor.sync import compute_all_form, sync_league


@pytest.mark.parametrize("raw,expected", [
    ("7.456", Decimal("7.46")), (6, Decimal("6.0")), ("0", None), ("0.0", None), (0, None), (None, None),
    ("", None), ("–", None),
])
def test_a_zero_isnt_a_rating(raw, expected):
    assert parse_rating(raw) == expected


@pytest.mark.parametrize("average,minutes,matches,expected", [
    (4.94, 180, [(90, 7.0), (90, 6.8)], 6.9),              # we hold them all
    (6.40, 180, [(90, 7.0), (90, 6.8)], 6.9),              # believable, but ours covers him
    (None, 180, [(90, 7.0), (90, 6.8)], 6.9),
    (6.40, 900, [(90, 7.0), (90, 6.8)], 6.4),              # too few of his minutes
    (4.94, 900, [(90, 7.0), (90, 6.8), (90, 6.6)], 6.8),   # not believable: three matches will do
    (4.94, 900, [(90, 7.0), (90, 6.8)], None),
    (4.94, 900, [], None),
    (None, 900, [], None),
    (5.5, 900, [], 5.5),
    (6.1, 90, [(90, 4.8)], 4.8),                           # a poor match is a real rating
])
def test_season_average(average, minutes, matches, expected):
    assert season_average(average, minutes, matches) == (pytest.approx(expected) if expected else None)


async def _player(db, vendor_id="900"):
    p = Player(name="Defender", position=PlayerPosition.DEF, status=PlayerStatus.FREE_AGENT,
               vendor_id=vendor_id)
    db.add(p)
    await db.flush()
    return p


def _stats(p, *, season="2026", avg=4.94, minutes=180, league="39", team="63"):
    return PlayerStats(player_id=p.id, vendor=VENDOR, season=season, league_id=league, league_name="Premier League",
                       team_vendor_id=team, team_name="Leeds", appearances=2, minutes=minutes, avg_rating=Decimal(str(avg)))


def _match(p, n, rating, *, minutes=90, team="63", league="Premier League", day=date(2026, 9, 1)):
    return PlayerFixtureRating(player_id=p.id, fixture_vendor_id=str(n), fixture_date=day, league_name=league,
                               team_vendor_id=team, minutes=minutes, rating=rating)


@pytest.mark.asyncio
async def test_only_this_seasons_matches_for_that_club_and_competition_count(db):
    p = await _player(db)
    now, before = _stats(p), _stats(p, season="2025")
    db.add_all([now, before, _match(p, 1, 7), _match(p, 2, Decimal("6.8")),
                _match(p, 3, 9, league="FA Cup"), _match(p, 4, 9, team="40"), _match(p, 5, 9, day=date(2026, 5, 1))])
    await db.commit()
    assert await correct_season_averages(db, 2026) == 1
    assert now.avg_rating == Decimal("6.9")
    assert await correct_season_averages(db, 2026) == 0
    assert await correct_season_averages(db, 2025) == 0
    assert before.avg_rating == Decimal("4.94")


class _Client:
    """One league page and one match, as API-Football sends them."""
    def __init__(self, rating="4.94", minutes=180):
        self.rating, self.minutes = rating, minutes

    async def get_league_players(self, league_id, season, page=1):
        return {"paging": {"total": 1}, "response": [{
            "player": {"id": 900, "name": "Defender"},
            "statistics": [{"team": {"id": 63, "name": "Leeds"},
                            "league": {"id": 39, "name": "Premier League", "season": 2026},
                            "games": {"appearences": 2, "minutes": self.minutes, "rating": self.rating,
                                      "position": "Defender"}, "goals": {"total": 0, "assists": 0}}]}]}

    async def _get(self, path, params=None):
        def entry(pid, minutes, rating):
            return {"player": {"id": pid}, "statistics": [{"games": {"minutes": minutes, "rating": rating}}]}
        return {"response": [{"team": {"id": 63}, "players": [entry(900, 90, "7.1"), entry(901, 0, "0")]}]}


@pytest.mark.asyncio
async def test_a_zero_from_a_match_is_stored_as_no_rating(db):
    on, bench = await _player(db), await _player(db, "901")
    f = {"fixture": {"id": 5, "date": "2026-12-20"}, "teams": {"home": {"id": 63}, "away": {"id": 40}},
         "league": {"name": "Premier League"}}
    await store_fixture_ratings(db, f, _Client(), {"900": on.id, "901": bench.id})
    got = {r.player_id: (r.minutes, r.rating) for r in (await db.execute(select(PlayerFixtureRating))).scalars()}
    assert got == {on.id: (90, Decimal("7.1")), bench.id: (0, None)}


@pytest.mark.asyncio
async def test_the_league_sync_keeps_the_corrected_average(db):
    p = await _player(db)
    db.add_all([_match(p, 1, 7), _match(p, 2, Decimal("6.8"))])
    await db.commit()

    async def sync(**kw):
        await sync_league(db, 39, 2026, _Client(**kw))
        await db.commit()
        row = (await db.execute(select(PlayerStats).where(PlayerStats.player_id == p.id))).scalar_one()
        await db.refresh(row)
        snapshots = (await db.execute(select(PlayerStatsSnapshot))).scalars().all()
        return row.avg_rating, len(snapshots)

    assert await sync() == (Decimal("6.9"), 1)
    # He hasn't played since: the average stays ours, and no new snapshot.
    assert await sync() == (Decimal("6.9"), 1)
    assert await sync(rating="0") == (Decimal("6.9"), 1)

    # The form score reads the snapshot, which has 4.94: 50 × 6.9 / 10.
    await compute_all_form(db)
    assert (await db.execute(select(PlayerForm.form_score))).scalar_one() == Decimal("34.5")


@pytest.mark.asyncio
async def test_the_refresh_corrects_averages_when_new_matches_arrive(db):
    p = await _player(db)
    row = _stats(p)
    db.add_all([row, _match(p, 1, Decimal("6.7"))])
    await db.commit()

    class Client(_Client):
        async def _get(self, path, params=None):
            if path == "/fixtures":
                return {"response": [{"fixture": {"id": 5, "date": "2026-12-20", "status": {"short": "FT"}},
                                      "teams": {"home": {"id": 63}, "away": {"id": 40}},
                                      "league": {"id": 39, "name": "Premier League"}}]}
            return await super()._get(path, params)

    summary, failures = {}, []
    await step_form(db, Client(), [("39", 2026, "Premier League")], summary, failures)
    await db.refresh(row)
    assert (row.avg_rating, summary["ratings_corrected"], failures) == (Decimal("6.9"), 1, [])


def test_form_ignores_an_average_that_isnt_believable():
    def snapshot(rating):
        return {"games": {"minutes": 90, "rating": rating}, "goals": {"total": 0, "assists": 0}}
    assert compute_form_score([snapshot("7.0"), snapshot("0"), snapshot("4.2")])["avg_rating"] == Decimal("7.0")
