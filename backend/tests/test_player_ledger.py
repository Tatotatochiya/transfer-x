"""The player profile's season ledger (docs/feature_spec/player-profile-ledger, P2).

Seeded with stored API-Football history; checks the handoff's aggregation
rules, internationals kept apart from club seasons, loans, games missed per
injury, availability and the last five games.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.players.ledger import aggregate, season_label, season_of
from tests.conftest import _auth_headers, _register

VENDOR = "api_sports_v3"


def test_aggregation_weights_pass_accuracy_by_minutes_and_rating_by_apps():
    league = {"apps": 20, "starts": 18, "minutes": 1800, "goals": 4, "assists": 2, "shots": 30, "key_passes": 20,
              "passes": 900, "tackles": 30, "interceptions": 10, "duels_won": 100, "duels_total": 180,
              "yellow_cards": 3, "red_cards": 0, "pass_accuracy": 80, "rating": 7.0}
    cup = {**{k: 0 for k in league}, "apps": 2, "minutes": 180, "goals": 1, "pass_accuracy": 90, "rating": 8.0}
    total = aggregate([league, cup])
    assert (total["apps"], total["minutes"], total["goals"]) == (22, 1980, 5)
    assert total["pass_accuracy"] == round((80 * 1800 + 90 * 180) / 1980, 1)
    assert total["rating"] == round((7.0 * 20 + 8.0 * 2) / 22, 2)
    assert season_label("2024") == "2024/25" and season_of(date(2025, 1, 15)) == "2024" and season_of(date(2025, 8, 1)) == "2025"


async def _seed(db) -> uuid.UUID:
    from app.players.models import Player, PlayerInjury, PlayerTransfer
    from app.stats.models import PlayerFixtureRating, PlayerInjuryFixture, PlayerStats, TeamSeasonFixtures

    player = Player(name="Ledger Lad", position="MID", nationality="France", vendor_id="999001")
    db.add(player)
    await db.flush()
    pid = player.id

    def stats(season, team, team_id, league, league_id, apps, minutes, rating, pa, goals=0, loan=False):
        return PlayerStats(player_id=pid, vendor=VENDOR, season=season, team_name=team, team_vendor_id=team_id,
                           league_name=league, league_id=league_id, appearances=apps, lineups=apps, minutes=minutes,
                           goals=goals, assists=0, avg_rating=Decimal(str(rating)), pass_accuracy=pa, is_loan=loan)

    db.add_all([
        stats("2024", "Real Betis", "543", "La Liga", "140", 20, 1800, 7.0, 80, goals=4),
        stats("2024", "Real Betis", "543", "Copa del Rey", "143", 2, 180, 8.0, 90, goals=1),
        stats("2024", "France", "2", "UEFA Nations League", "5", 3, 200, 7.1, 85),
        stats("2023", "Girona", "547", "La Liga", "140", 10, 800, 6.8, 78, loan=True),
        PlayerTransfer(player_id=pid, vendor=VENDOR, transfer_date=date(2023, 8, 1), transfer_type="Loan",
                       team_in_name="Girona", team_out_name="Real Betis"),
        PlayerTransfer(player_id=pid, vendor=VENDOR, transfer_date=date(2024, 7, 1), transfer_type="Transfer",
                       team_in_name="Real Betis", team_out_name="Girona", fee_display="€ 8M"),
        PlayerInjury(player_id=pid, vendor=VENDOR, fixture_date=date(2025, 1, 10), end_date=date(2025, 1, 30),
                     injury_type="Knee Injury"),
        TeamSeasonFixtures(team_vendor_id="543", league_id="140", season="2024", played=38),
        TeamSeasonFixtures(team_vendor_id="543", league_id="143", season="2024", played=4),
    ])
    for i, day in enumerate([date(2025, 1, 12), date(2025, 1, 19), date(2025, 1, 26), date(2025, 3, 1)]):
        db.add(PlayerInjuryFixture(player_id=pid, fixture_vendor_id=f"f{i}", fixture_date=day, league_id="140",
                                   season="2024", team_vendor_id="543", injury_type="Missing Fixture"))
    for i in range(6):
        db.add(PlayerFixtureRating(player_id=pid, fixture_vendor_id=f"r{i}", fixture_date=date(2025, 5, 1 + i),
                                   opponent_name=f"Opponent {i}", rating=Decimal("7.0") + i))
    await db.commit()
    return pid


@pytest.mark.asyncio
async def test_ledger_builds_seasons_injuries_and_recent_games(client: AsyncClient, db):
    pid = await _seed(db)
    viewer = await _register(client, "ledger_viewer@clubs-example.com", club_name="Viewers FC")
    resp = await client.get(f"/players/market/{pid}/ledger", headers=_auth_headers(viewer))
    assert resp.status_code == 200, resp.text
    ledger = resp.json()

    # Club seasons newest first; the national team is kept apart.
    assert [(s["label"], s["club"], s["is_loan"]) for s in ledger["seasons"]] == [
        ("2024/25", "Real Betis", False), ("2023/24", "Girona", True)]
    betis = ledger["seasons"][0]
    assert [c["name"] for c in betis["competitions"]] == ["La Liga", "Copa del Rey"]
    assert (betis["totals"]["apps"], betis["totals"]["goals"], betis["totals"]["rating"]) == (22, 5, round((140 + 16) / 22, 2))
    assert [i["club"] for i in ledger["internationals"]] == ["France"]
    assert ledger["career"]["apps"] == 32  # club football only

    assert [(t["season"], t["type"], t["fee"]) for t in ledger["transfers"]] == [
        ("2024", "Transfer", "€ 8M"), ("2023", "Loan", None)]

    # Three matches fall inside the injury; the fourth (March) doesn't.
    [injury] = ledger["injuries"]["periods"]
    assert (injury["games_missed"], injury["severe"], injury["season"]) == (3, True, "2024")
    season = ledger["injuries"]["by_season"]["2024"]
    assert season["availability"] == round(100 * (1 - 4 / 42))
    assert ledger["injuries"]["by_season"]["2023"]["availability"] is None  # Girona's fixture count unknown

    recent = ledger["form"]["recent"]
    assert len(recent) == 5 and recent[0]["opponent"] == "Opponent 5"


@pytest.mark.asyncio
async def test_games_spent_on_the_bench_dont_take_a_place_in_the_last_five(client: AsyncClient, db):
    """API-Football lists the whole squad, so a match he watched has a row."""
    from app.players.models import Player
    from app.stats.models import PlayerFixtureRating

    player = Player(name="Bench Lad", position="FWD", nationality="England", vendor_id="999003")
    db.add(player)
    await db.flush()
    games = [  # oldest first: opponent, minutes, rating
        ("Six ago", 90, "6.5"), ("Started", 90, "6.7"), ("Unrated cameo", 4, None), ("No minutes sent", None, "7.1"),
        ("Bench", 0, None), ("Old zero", 0, "0"), ("Nothing sent", None, None), ("Late on", 12, "6.4"), ("Latest", 90, "7.0"),
    ]
    for i, (opponent, minutes, rating) in enumerate(games):
        db.add(PlayerFixtureRating(player_id=player.id, fixture_vendor_id=f"b{i}", fixture_date=date(2026, 12, 1 + i),
                                   opponent_name=opponent, minutes=minutes, rating=Decimal(rating) if rating else None))
    await db.commit()
    viewer = await _register(client, "bench_viewer@clubs-example.com", club_name="Viewers FC")
    ledger = (await client.get(f"/players/market/{player.id}/ledger", headers=_auth_headers(viewer))).json()
    assert [g["opponent"] for g in ledger["form"]["recent"]] == [
        "Latest", "Late on", "No minutes sent", "Unrated cameo", "Started"]


@pytest.mark.asyncio
async def test_a_league_one_season_shows_injuries_but_no_games_missed_or_availability(client: AsyncClient, db):
    """API-Football records no matches missed in League One or League Two:
    zero there means not recorded, so it mustn't read as 100% available."""
    from app.players.models import Player, PlayerInjury
    from app.stats.models import PlayerStats, TeamSeasonFixtures

    player = Player(name="Third Tier", position="DEF", nationality="England", vendor_id="999002")
    db.add(player)
    await db.flush()
    db.add_all([
        PlayerStats(player_id=player.id, vendor=VENDOR, season="2024", team_name="Wigan", team_vendor_id="61",
                    league_name="League One", league_id="41", appearances=30, minutes=2700),
        PlayerStats(player_id=player.id, vendor=VENDOR, season="2024", team_name="Wigan", team_vendor_id="61",
                    league_name="FA Cup", league_id="45", appearances=3, minutes=270),
        TeamSeasonFixtures(team_vendor_id="61", league_id="45", season="2024", played=3),
        PlayerStats(player_id=player.id, vendor=VENDOR, season="2023", team_name="Hull City", team_vendor_id="64",
                    league_name="Championship", league_id="40", appearances=10, minutes=900),
        TeamSeasonFixtures(team_vendor_id="61", league_id="41", season="2024", played=46),
        TeamSeasonFixtures(team_vendor_id="64", league_id="40", season="2023", played=46),
        PlayerInjury(player_id=player.id, vendor=VENDOR, fixture_date=date(2024, 10, 1), end_date=date(2024, 11, 1),
                     injury_type="Hamstring Injury"),
    ])
    await db.commit()
    viewer = await _register(client, "ledger_l1@clubs-example.com", club_name="Viewers FC")
    ledger = (await client.get(f"/players/market/{player.id}/ledger", headers=_auth_headers(viewer))).json()

    [injury] = ledger["injuries"]["periods"]
    assert injury["type"] == "Hamstring Injury" and injury["games_missed"] is None
    league_one = ledger["injuries"]["by_season"]["2024"]
    assert league_one == {"injuries": 1, "games_missed": None, "longest": None, "availability": None, "recorded": False}
    championship = ledger["injuries"]["by_season"]["2023"]
    assert championship["recorded"] is True and championship["availability"] == 100


@pytest.mark.asyncio
async def test_signed_out_visitors_get_no_injuries(client: AsyncClient, db):
    pid = await _seed(db)
    resp = await client.get(f"/players/market/{pid}/ledger")
    assert resp.status_code == 200, resp.text
    assert resp.json()["injuries"] is None and resp.json()["seasons"]
    assert (await client.get(f"/players/market/{uuid.uuid4()}/ledger")).status_code == 404


@pytest.mark.asyncio
async def test_rows_stored_without_logos_or_competition_names_get_them(client: AsyncClient, db):
    """The league sync didn't keep logos or competition names before
    2026-10-12: the ledger fills them from stored teams and competitions,
    else API-Football's image address."""
    from app.players.models import Player
    from app.stats.models import PlayerStats
    from app.world.models import WorldLeague, WorldTeam

    player = Player(name="Bare Row", position="DEF")
    db.add(player)
    await db.flush()
    pid = player.id
    db.add_all([
        WorldTeam(vendor="api-football", vendor_id="47", name="Tottenham", crest_url="https://crest/47.png"),
        WorldLeague(vendor="api-football", league_id="39", name="Premier League"),
        PlayerStats(player_id=pid, vendor=VENDOR, season="2026", team_name="Tottenham", team_vendor_id="47",
                    league_id="39", appearances=4, minutes=360),
        PlayerStats(player_id=pid, vendor=VENDOR, season="2026", team_name="Tottenham", team_vendor_id="47",
                    league_id="667", appearances=2, minutes=120),  # Friendlies Clubs: no stored name
        PlayerStats(player_id=pid, vendor=VENDOR, season="2025", team_name="Unstored FC", team_vendor_id="9999",
                    league_id="40", appearances=10, minutes=900),
    ])
    await db.commit()

    viewer = await _register(client, "bare_row@clubs-example.com", club_name="Bare FC")
    ledger = (await client.get(f"/players/market/{pid}/ledger", headers=_auth_headers(viewer))).json()
    spurs, unstored = ledger["seasons"]
    assert spurs["club_logo"] == "https://crest/47.png"
    assert [(c["name"], c["logo"]) for c in spurs["competitions"]] == [
        ("Premier League", "https://media.api-sports.io/football/leagues/39.png"),
        ("Other", "https://media.api-sports.io/football/leagues/667.png")]
    assert unstored["club_logo"] == "https://media.api-sports.io/football/teams/9999.png"
