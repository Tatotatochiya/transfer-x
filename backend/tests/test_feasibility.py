""" "Can we sign him?" (app/feasibility): the rules, and what they must never
give away. See docs/feature_spec/deal-feasibility.md."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.feasibility import constants as c
from app.feasibility.engine import Inputs, Level, assess, band_for, interpolate
from app.feasibility.rivals import RIVALS, are_rivals
from app.feasibility.schemas import Band
from app.players.ledger import season_of
from app.players.models import Contract, Player, PlayerPosition, PlayerStatus
from app.stats.models import PlayerFixtureRating, PlayerInjuryFixture, PlayerStats, TeamSeasonFixtures
from tests.conftest import _auth_headers, _register
from tests.test_isolation import _register_agent
from tests.test_stage5_performance_and_small_fixes import _QueryCounter

PL = Level("39", 1.0)
PL_EUROPE = Level("39", 1.2, "Champions League")


def _inputs(**over) -> Inputs:
    """A squad player two years from the end of his contract, at a club like ours."""
    return Inputs(**{"contract_years": 2.0, "contract_months": 24, "minutes_share": 0.5, "regular_teammates": 1, "position": "DEF",
                     "club_name": "Leeds", "our_level": PL, "their_level": PL, "fair_value": 20e6, "budget": 80e6,
                     "mid_season": False, **over})


def _part(result, key):
    return next(p for p in result.parts if p.key == key)


# ── The rules ─────────────────────────────────────────────────────────────────


def test_scores_run_in_straight_lines_between_the_points():
    assert interpolate(-1, c.CONTRACT_YEARS) == 1.0 and interpolate(9, c.CONTRACT_YEARS) == 0.1
    assert interpolate(1.5, c.CONTRACT_YEARS) == pytest.approx(0.55)
    assert interpolate(0.75, c.COST_TO_BUDGET) == pytest.approx(0.7)
    assert sum(c.WEIGHTS.values()) == 100


def test_the_bands_start_where_the_spec_says():
    assert [band_for(s) for s in (70, 69.9, 45, 44.9, 25, 24.9)] == [
        Band.FEASIBLE, Band.CHALLENGING, Band.CHALLENGING, Band.UNLIKELY, Band.UNLIKELY, Band.VERY_UNLIKELY]


def test_not_listed_with_a_year_or_more_left_is_challenging_at_best():
    easy = {"minutes_share": 0.1, "our_level": PL_EUROPE}
    assert assess(_inputs(**easy, contract_years=0.9)).band == Band.FEASIBLE
    r = assess(_inputs(**easy, contract_years=1.0))
    assert r.band == Band.CHALLENGING
    assert (r.parts[0].key, r.parts[0].limits, r.parts[0].helps) == ("availability", True, "against")
    assert assess(_inputs(**easy, contract_years=5.0, listed=True)).band == Band.FEASIBLE


def test_no_contract_date_is_treated_as_not_for_sale_and_says_so():
    r = assess(_inputs(minutes_share=0.1, our_level=PL_EUROPE, contract_years=None))
    assert r.band == Band.CHALLENGING
    assert r.parts[0].reason == "Not listed, and we don't know when his contract ends"
    assert r.parts[0].known is False


def test_a_regular_starter_who_isnt_listed_is_unlikely_at_best():
    r = assess(_inputs(minutes_share=0.70, contract_years=1.0, our_level=PL_EUROPE, fair_value=1e6))
    assert r.band == Band.UNLIKELY
    assert [p.key for p in r.parts[:2]] == ["availability", "importance"]
    assert assess(_inputs(minutes_share=0.69, contract_years=1.0, our_level=PL_EUROPE, fair_value=1e6)).band == Band.CHALLENGING


def test_a_rival_sells_only_a_player_it_has_listed():
    assert assess(_inputs(rivals=True, contract_years=0.4, minutes_share=0.1)).band == Band.UNLIKELY
    r = assess(_inputs(rivals=True, listed=True, minutes_share=0.1, our_level=PL_EUROPE))
    assert r.band in (Band.FEASIBLE, Band.CHALLENGING) and not _part(r, "rivalry").limits
    assert _part(r, "rivalry").reason == "Leeds are your rivals"


def test_a_player_we_cant_pay_for_is_unlikely_at_best():
    r = assess(_inputs(listed=True, asking_price=81e6, minutes_share=0.1, our_level=PL_EUROPE))
    assert r.band == Band.UNLIKELY
    assert r.parts[0].reason == "His £81m asking price is more than your remaining transfer budget"
    assert assess(_inputs(listed=True, asking_price=80e6, minutes_share=0.1, our_level=PL_EUROPE)).band == Band.FEASIBLE
    assert assess(_inputs(budget=0.0)).band in (Band.UNLIKELY, Band.VERY_UNLIKELY)


def test_two_serious_obstacles_make_it_very_unlikely():
    assert assess(_inputs(rivals=True, minutes_share=0.9)).band == Band.VERY_UNLIKELY
    assert assess(_inputs(fair_value=90e6, minutes_share=0.9)).band == Band.VERY_UNLIKELY


def test_a_release_clause_counts_only_if_we_can_pay_it():
    r = assess(_inputs(release_clause=40e6, contract_years=4, minutes_share=0.9, rivals=True, fair_value=90e6))
    assert not any(p.limits for p in r.parts)
    assert _part(r, "availability").reason == "His £40m release clause is within your transfer budget"
    r = assess(_inputs(release_clause=100e6, contract_years=4, contract_months=48))
    assert _part(r, "availability").reason == "Not listed, with 4 years left on his contract"


def test_under_60_of_the_100_known_is_not_enough():
    few = {"our_level": None, "their_level": None, "fair_value": None}  # 50 known
    assert assess(_inputs(**few)).band == Band.NOT_ENOUGH_INFORMATION
    r = assess(_inputs(**{**few, "fair_value": 20e6}))                  # 65 known
    assert r.band != Band.NOT_ENOUGH_INFORMATION
    assert [p.key for p in r.parts if not p.known] == ["pull", "rivalry"] == [p.key for p in r.parts[-2:]]


def test_a_free_agent_has_no_club_to_weigh():
    r = assess(Inputs(free_agent=True))
    assert r.band == Band.FEASIBLE
    assert {p.key for p in r.parts} == {"availability", "affordability", "timing"}
    assert "None" not in " ".join(p.reason for p in r.parts)


def test_a_listed_regular_isnt_shown_as_a_point_in_favour():
    p = _part(assess(_inputs(listed=True, minutes_share=0.91)), "importance")
    assert (p.helps, p.reason) == ("neutral", "Plays 91% of league minutes")


def test_a_regular_who_has_lost_his_place_isnt_held_to_the_starters_limit():
    r = assess(_inputs(minutes_share=0.2, lost_place=(18.2, 72.4), our_level=PL_EUROPE, mid_season=True))
    assert r.band == Band.CHALLENGING  # still not listed, with two years left
    p = _part(r, "importance")
    assert (p.helps, p.limits) == ("for", False)
    assert p.reason == "Has lost his place: 18 minutes a match in the last 5 league matches, 72 before"
    assert _part(r, "timing").helps == "neutral"
    none = _part(assess(_inputs(minutes_share=0.0, lost_place=(0.0, 90.0), minutes_club="Hull")), "importance")
    assert none.reason == "Has lost his place at Hull: no minutes in the last 5 league matches, 90 a match before"


def test_a_fringe_player_may_step_down_for_minutes():
    low = _part(assess(_inputs(their_level=PL_EUROPE, minutes_share=0.1)), "pull")
    assert low.helps == "neutral" and low.reason == "You aren't in Europe; Leeds are in the Champions League"
    assert _part(assess(_inputs(their_level=PL_EUROPE, minutes_share=0.5)), "pull").helps == "against"


@pytest.mark.parametrize("years,months,text", [
    (0.02, 0, "in the last month of his contract"), (0.1, 1, "with 1 month left"), (0.9, 11, "with 11 months left"),
    (1.0, 12, "with 1 year left"), (3.5, 42, "with 3 years 6 months left"), (-0.1, -1, "but his contract has run out")])
def test_contract_time_reads_as_it_does_on_the_page(years, months, text):
    assert text in _part(assess(_inputs(contract_years=years, contract_months=months)), "availability").reason


def test_rivals_work_both_ways_and_each_pair_is_two_clubs():
    assert are_rivals("42", "47") and are_rivals("47", "42")
    assert not are_rivals("42", "49") and not are_rivals(None, "47") and not are_rivals(None, None)
    assert all(len(pair) == 2 for pair in RIVALS)


# ── The two endpoints ─────────────────────────────────────────────────────────

SEASON, LAST = season_of(date.today()), str(int(season_of(date.today())) - 1)
VENDOR = "api_sports_v3"


async def _club(client, db, email, name, team, *, europe=None, budget=80_000_000):
    """A club matched to a statistics team by its name, with 20 matches played."""
    from app.clubs.models import ClubFinance
    from app.world.models import WorldTeam

    tokens = await _register(client, email, club_name=name)
    club_id = uuid.UUID((await client.get("/clubs/me", headers=_auth_headers(tokens))).json()["id"])
    db.add(WorldTeam(vendor=VENDOR, vendor_id=team, name=name))
    for season in (SEASON, LAST):
        db.add(TeamSeasonFixtures(team_vendor_id=team, league_id="39", season=season, played=20))
    if europe:
        db.add(TeamSeasonFixtures(team_vendor_id=team, league_id=europe, season=SEASON, played=6))
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club_id))).scalar_one()
    finance.transfer_budget_total = Decimal(budget)
    await db.commit()
    return {"headers": _auth_headers(tokens), "id": club_id, "team": team, "name": name}


async def _player(db, club, name="Target", *, position=PlayerPosition.DEF, minutes=None, team=None, season=SEASON, years=2, **over):
    p = Player(name=name, position=position, status=PlayerStatus.CONTRACTED, current_club_id=club["id"], **over)
    db.add(p)
    await db.flush()
    db.add(Contract(player_id=p.id, club_id=club["id"], is_active=True, wage_weekly=Decimal(20_000),
                    # The same month, so the wording doesn't depend on the day this runs.
                    end_date=date.today().replace(year=date.today().year + years, day=28)))
    if minutes is not None:
        db.add(PlayerStats(player_id=p.id, vendor=VENDOR, season=season, league_id="39", minutes=minutes,
                           appearances=1, team_vendor_id=(team or club)["team"], team_name=(team or club)["name"]))
    await db.commit()
    return p


async def _value(db, player, amount):
    from app.valuation.models import PlayerValuation, ValuationConfidence

    v = Decimal(amount)
    db.add(PlayerValuation(player_id=player.id, fair_value=v, fair_value_low=v, fair_value_high=v, league_tier=1,
                           performance_score=Decimal(50), confidence=ValuationConfidence.HIGH, model_version="t",
                           age_factor=Decimal(1)))
    await db.commit()


@pytest.fixture
async def market(client: AsyncClient, db):
    ours = await _club(client, db, "fe_us@test.com", "Meridian", "9001", europe="2")
    theirs = await _club(client, db, "fe_them@test.com", "Castlebrook", "9002")
    third = await _club(client, db, "fe_third@test.com", "Thornmere", "9003")
    player = await _player(db, theirs, minutes=900)
    await _value(db, player, 20_000_000)
    return {"us": ours, "them": theirs, "third": third, "player": player}


async def _get(client, club, player):
    r = await client.get(f"/players/{player.id}/feasibility", headers=club["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _reason(result, key):
    return next(p["reason"] for p in result["parts"] if p["key"] == key)


async def test_the_result_for_a_real_player(client, db, market):
    # Nobody else at his club has any statistics, so his cover isn't known.
    assert _reason(await _get(client, market["us"], market["player"]), "importance") == "Plays 50% of league minutes"
    await _player(db, market["them"], "A Midfielder", position=PlayerPosition.MID, minutes=1500)
    r = await _get(client, market["us"], market["player"])
    assert r["band"] == "CHALLENGING"
    assert r["parts"][0]["reason"] == "Not listed, with 2 years left on his contract"
    assert _reason(r, "importance") == "Plays 50% of league minutes, and Castlebrook have no other regular defender"
    assert _reason(r, "pull") == "You're in the Champions League; Castlebrook aren't in Europe"
    assert _reason(r, "affordability") == "His £20m model value is 25% of your remaining transfer budget"
    assert set(r) == {"band", "parts"}  # no total to read as a probability


async def test_only_club_members_get_an_answer(client, db, market):
    url = f"/players/{market['player'].id}/feasibility"
    assert (await client.get(url)).status_code == 401
    agent = _auth_headers(await _register_agent(client, "fe_agent@test.com"))
    assert (await client.get(url, headers=agent)).status_code == 403
    assert (await client.post("/players/feasibility/batch", json={"player_ids": []}, headers=agent)).status_code == 403


async def test_no_answer_for_our_own_or_an_outside_player(client, db, market):
    assert await _get(client, market["them"], market["player"]) is None
    outside = Player(name="Elsewhere", position=PlayerPosition.DEF, status=PlayerStatus.EXTERNAL, team_name="Outside FC")
    db.add(outside)
    await db.commit()
    assert await _get(client, market["us"], outside) is None
    from app.clubs.models import Club

    (await db.get(Club, market["them"]["id"])).playable = False
    await db.commit()
    assert await _get(client, market["us"], market["player"]) is None
    assert (await client.get(f"/players/{uuid.uuid4()}/feasibility", headers=market["us"]["headers"])).status_code == 404


async def test_a_private_player_is_only_for_whoever_added_him(client, db, market):
    from app.players.models import PlayerVisibility

    market["player"].visibility = PlayerVisibility.PRIVATE
    await db.commit()
    r = await client.get(f"/players/{market['player'].id}/feasibility", headers=market["us"]["headers"])
    assert r.status_code == 404
    r = await client.post("/players/feasibility/batch", json={"player_ids": [str(market["player"].id)]},
                          headers=market["us"]["headers"])
    assert r.json() == {"results": {}}


async def test_a_player_who_has_just_moved_is_judged_where_he_played(client, db, market):
    """Two minutes at the new club would make a regular starter look like a spare."""
    moved = await _player(db, market["them"], "Just Moved", minutes=1700, team=market["third"], years=4)
    db.add(PlayerStats(player_id=moved.id, vendor=VENDOR, season=SEASON, league_id="39", minutes=2, appearances=1,
                       team_vendor_id=market["them"]["team"], team_name="Castlebrook"))
    await db.commit()
    r = await _get(client, market["us"], moved)
    assert _reason(r, "importance").startswith("Plays 94% of league minutes for Thornmere")
    assert r["band"] in ("UNLIKELY", "VERY_UNLIKELY")


async def test_matches_missed_injured_dont_make_him_a_fringe_player(client, db, market):
    p = await _player(db, market["them"], "Was Injured", minutes=810)  # 9 of 20 matches
    for n, reason in enumerate(["Knee Injury"] * 10 + ["Inactive"]):
        db.add(PlayerInjuryFixture(player_id=p.id, fixture_vendor_id=f"x{n}", league_id="39", season=SEASON,
                                   team_vendor_id=market["them"]["team"], injury_type="Missing Fixture", reason=reason))
    await db.commit()
    # 10 matches missed injured; left out of one more, which does count.
    assert "Plays 90% of league minutes when available" in _reason(await _get(client, market["us"], p), "importance")


async def _matches(db, club, player, minutes, *, ago=3, competition="Premier League"):
    """His club's league matches, oldest first and a week apart, the latest
    `ago` days back. None: he wasn't in the squad, but a teammate was."""
    mate = Player(name="Teammate", position=PlayerPosition.GK, status=PlayerStatus.CONTRACTED, current_club_id=club["id"])
    db.add(mate)
    await db.flush()
    for row in (await db.execute(select(PlayerStats).where(PlayerStats.player_id == player.id))).scalars():
        row.league_name = "Premier League"
    fixtures = []
    for n, m in enumerate(minutes):
        fixtures.append(f"{competition}-{n}")
        day = date.today() - timedelta(days=ago + 7 * (len(minutes) - 1 - n))
        for who, played in ((mate, 90), (player, m)):
            if played is not None:
                db.add(PlayerFixtureRating(player_id=who.id, fixture_vendor_id=fixtures[-1], fixture_date=day,
                                           league_name=competition, team_vendor_id=club["team"], minutes=played))
    await db.commit()
    return fixtures


# The matches have to fall in this season, which starts in July.
needs_a_season = pytest.mark.skipif(
    date.today() - timedelta(days=80) < date(int(SEASON), 7, 1), reason="too early in the season for ten matches")


@needs_a_season
async def test_a_dropped_regular_is_judged_on_his_recent_matches(client, db, market):
    p = await _player(db, market["them"], "Dropped", minutes=1500)
    assert _reason(await _get(client, market["us"], p), "importance") == "Plays 83% of league minutes"
    await _matches(db, market["them"], p, [90, 90, 80, 90, 90, 0, 20, None, 0, 10])
    r = await _get(client, market["us"], p)
    assert _reason(r, "importance") == "Has lost his place: 6 minutes a match in the last 5 league matches, 88 before"
    assert r["band"] == "CHALLENGING"


@needs_a_season
@pytest.mark.parametrize("minutes,ago", [
    ([90] * 5 + [0, 60, 45, 0, 60], 3),      # 33 a match: still playing some
    ([50] * 5 + [0] * 5, 3),                 # never a regular
    ([90] * 5 + [None] * 5, 3),              # no trace of him: he may have left
    ([90] * 4 + [0] * 5, 3),                 # too few before to know
    ([90] * 5 + [0] * 5, 46),                # out of date
])
async def test_when_we_dont_say_he_has_lost_his_place(client, db, market, minutes, ago):
    p = await _player(db, market["them"], "Regular", minutes=1500)
    await _matches(db, market["them"], p, minutes, ago=ago)
    assert _reason(await _get(client, market["us"], p), "importance").startswith("Plays 83%")


@needs_a_season
async def test_matches_missed_injured_or_in_a_cup_dont_cost_him_his_place(client, db, market):
    p = await _player(db, market["them"], "Hurt", minutes=1500)
    fixtures = await _matches(db, market["them"], p, [90] * 6 + [0] * 4)
    for f in fixtures[-4:]:
        db.add(PlayerInjuryFixture(player_id=p.id, fixture_vendor_id=f, league_id="39", season=SEASON,
                                   team_vendor_id=market["them"]["team"], injury_type="Missing Fixture", reason="Knee Injury"))
    await db.commit()
    assert "lost his place" not in _reason(await _get(client, market["us"], p), "importance")
    rested = await _player(db, market["them"], "Rested", minutes=1500)
    await _matches(db, market["them"], rested, [90] * 5 + [0] * 5, competition="League Cup")
    assert "lost his place" not in _reason(await _get(client, market["us"], rested), "importance")


async def test_too_few_matches_this_season_uses_the_last(client, db, market):
    for row in (await db.execute(select(TeamSeasonFixtures).where(TeamSeasonFixtures.season == SEASON,
                                                                  TeamSeasonFixtures.league_id == "39"))).scalars():
        row.played = 3
    p = await _player(db, market["them"], "Last Season", minutes=1440, season=LAST)
    db.add(PlayerStats(player_id=p.id, vendor=VENDOR, season=SEASON, league_id="39", minutes=0, appearances=0,
                       team_vendor_id=market["them"]["team"], team_name="Castlebrook"))
    await db.commit()
    assert _reason(await _get(client, market["us"], p), "importance").startswith("Played 80% of league minutes last season")


async def test_our_own_offer_doesnt_make_him_look_less_affordable(client, db, market):
    before = await _get(client, market["us"], market["player"])
    r = await client.post("/offers", json={"player_id": str(market["player"].id), "to_club_id": str(market["them"]["id"]),
                                           "fee_amount": 70_000_000}, headers=market["us"]["headers"])
    assert r.status_code == 201, r.text
    assert await _get(client, market["us"], market["player"]) == before


async def test_an_imported_date_is_used_when_his_contract_has_none(client, db, market):
    p = market["player"]
    contract = (await db.execute(select(Contract).where(Contract.player_id == p.id))).scalar_one()
    end, p.contract_expiry = contract.end_date, contract.end_date
    contract.end_date = None
    await db.commit()
    assert _reason(await _get(client, market["us"], p), "availability") == "Not listed, with 2 years left on his contract"
    contract.end_date = end.replace(year=end.year + 1)  # his contract here comes first
    await db.commit()
    assert _reason(await _get(client, market["us"], p), "availability") == "Not listed, with 3 years left on his contract"
    contract.end_date, p.contract_expiry = None, date.today() - timedelta(days=1)
    await db.commit()
    assert _reason(await _get(client, market["us"], p), "availability").endswith("we don't know when his contract ends")


async def test_a_loaned_player_belongs_to_his_parent_club(client, db, market):
    from app.loans.models import LoanStatus, PlayerLoan

    p = market["player"]
    db.add(PlayerLoan(player_id=p.id, parent_club_id=market["third"]["id"], loanee_club_id=market["them"]["id"],
                      status=LoanStatus.ACTIVE, start_date=date.today(), end_date=date.today() + timedelta(days=100)))
    await db.commit()
    assert await _get(client, market["third"], p) is None  # he's theirs
    r = await _get(client, market["us"], p)
    # The active contract is the loan's: its end date isn't when he's free.
    assert _reason(r, "availability") == "Not listed, and we don't know when his contract ends"
    assert _reason(r, "rivalry") == "Thornmere are in your league"


# ── What it must never give away ──────────────────────────────────────────────


async def test_nothing_the_seller_keeps_private_changes_the_result(client, db, market):
    from app.clubs.models import ClubFinance

    before = await _get(client, market["us"], market["player"])
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == market["them"]["id"]))).scalar_one()
    finance.transfer_budget_total = finance.wage_budget_total_weekly = Decimal(0)
    contract = (await db.execute(select(Contract).where(Contract.player_id == market["player"].id))).scalar_one()
    contract.club_valuation, contract.wage_weekly, contract.notes = Decimal(1), Decimal(999_999), "Desperate to sell"
    await db.commit()
    assert await _get(client, market["us"], market["player"]) == before


async def test_another_clubs_interest_never_shows(client, db, market):
    from app.deals.models import Deal, DealStage, DealStatus
    from app.scouting.models import Shortlist, ShortlistItem

    us, them, third, p = market["us"], market["them"], market["third"], market["player"]
    before = await _get(client, us, p)
    r = await client.post("/offers", json={"player_id": str(p.id), "to_club_id": str(them["id"]), "fee_amount": 9_000_000},
                          headers=third["headers"])
    assert r.status_code == 201, r.text
    assert await _get(client, us, p) == before
    shortlist = Shortlist(club_id=third["id"], name="Defenders")
    db.add(shortlist)
    await db.flush()
    db.add(ShortlistItem(shortlist_id=shortlist.id, player_id=p.id, priority=1))
    await db.commit()
    assert await _get(client, us, p) == before
    db.add(Deal(buyer_club_id=third["id"], seller_club_id=them["id"], player_id=p.id, agreed_fee=Decimal(9_000_000),
                status=DealStatus.IN_PROGRESS, stage=DealStage.AGREEMENT))
    await db.commit()
    assert await _get(client, us, p) == before
    assert await _get(client, third, p) is None  # the club signing him has its deal instead


async def test_a_listing_that_shuts_us_out_looks_like_no_listing(client, db, market):
    us, them, third, p = market["us"], market["them"], market["third"], market["player"]
    before = await _get(client, us, p)
    r = await client.post("/sales", json={"player_id": str(p.id), "sale_type": "OPEN_TO_OFFERS", "asking_price": 15_000_000,
                                          "excluded_club_ids": [str(us["id"])]}, headers=them["headers"])
    assert r.status_code == 201, r.text
    assert await _get(client, us, p) == before
    # The control: a club that can see the listing gets a different answer.
    assert _reason(await _get(client, third, p), "availability") == "Listed for sale at £15m"


async def test_a_loan_listing_isnt_for_sale(client, db, market):
    r = await client.post("/sales", json={"player_id": str(market["player"].id), "sale_type": "OPEN_TO_OFFERS",
                                          "availability": "LOAN"}, headers=market["them"]["headers"])
    assert r.status_code == 201, r.text
    assert _reason(await _get(client, market["us"], market["player"]), "availability").startswith(
        "Listed for loan, not for sale, with 2 years left")


# ── The batch ─────────────────────────────────────────────────────────────────


async def test_the_batch_agrees_with_the_page_and_never_asks_per_player(client, db, db_engine, market):
    from app.clubs.models import Club
    from app.feasibility.service import for_club

    players = [await _player(db, market["them" if n % 2 else "third"], f"P{n}", minutes=90 * n) for n in range(12)]
    r = await client.post("/players/feasibility/batch", headers=market["us"]["headers"],
                          json={"player_ids": [str(p.id) for p in players] + [str(uuid.uuid4())]})
    assert r.status_code == 200, r.text
    results = r.json()["results"]
    assert set(results) == {str(p.id) for p in players}
    assert results[str(players[7].id)] == await _get(client, market["us"], players[7])

    club = await db.get(Club, market["us"]["id"])
    counts = []
    for some in (players[:2], players):
        with _QueryCounter(db_engine) as q:
            await for_club(db, club, some)
        counts.append(q.n)
    assert counts[0] == counts[1]


async def test_the_batch_stops_at_fifty(client, market):
    r = await client.post("/players/feasibility/batch", headers=market["us"]["headers"],
                          json={"player_ids": [str(uuid.uuid4()) for _ in range(51)]})
    assert r.status_code == 422


async def test_a_mid_season_window_counts_against_a_regular_starter(client, db, market):
    from app.transfer_window.models import TransferWindow

    p = await _player(db, market["them"], "Starter", minutes=1600)
    assert _reason(await _get(client, market["us"], p), "timing") == "No transfer window is set up"
    year = datetime.now(timezone.utc).year + 1
    window = TransferWindow(name="Winter", opens_at=datetime(year, 1, 1, tzinfo=timezone.utc),
                            closes_at=datetime(year, 2, 1, tzinfo=timezone.utc))
    db.add(window)
    await db.commit()
    assert _reason(await _get(client, market["us"], p), "timing") == "Clubs rarely sell a regular starter mid-season"
    window.opens_at, window.closes_at = datetime(year, 6, 15, tzinfo=timezone.utc), datetime(year, 9, 1, tzinfo=timezone.utc)
    await db.commit()
    assert _reason(await _get(client, market["us"], p), "timing") == "Nothing about the timing stands in the way"
