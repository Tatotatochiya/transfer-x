"""What's going on at another club (app/clubs/facts.py), and what it must never
give away. See docs/feature_spec/club-facts.md."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.common.dates import add_months
from app.config import settings
from app.players.models import Contract, Player, PlayerPosition, PlayerStatus, PlayerTransfer, PlayerVisibility
from app.stats.models import PlayerInjuryFixture, PlayerStats
from tests.conftest import _auth_headers
from tests.test_feasibility import SEASON, VENDOR, _club, _player
from tests.test_isolation import _register_agent
from tests.test_stage5_performance_and_small_fixes import _QueryCounter

TODAY = date.today()
GK, DEF, MID, FWD = PlayerPosition.GK, PlayerPosition.DEF, PlayerPosition.MID, PlayerPosition.FWD


@pytest.fixture
async def clubs(client: AsyncClient, db):
    return {"us": await _club(client, db, "cf_us@test.com", "Meridian", "9001"),
            "them": await _club(client, db, "cf_them@test.com", "Castlebrook", "9002")}


async def _facts(client, viewer, club) -> dict:
    r = await client.get(f"/clubs/{club['id']}/facts", headers=viewer["headers"])
    assert r.status_code == 200, r.text
    return {f["key"]: f for f in r.json()["facts"]}


def _names(fact) -> list[str]:
    return [p["name"] for p in fact["players"]]


async def _ends(db, player, day):
    (await db.execute(select(Contract).where(Contract.player_id == player.id))).scalar_one().end_date = day
    await db.commit()


async def _transfer(db, player, day, *, came="Old FC", went="Castlebrook", out_id="1", in_id="9002", label="Transfer", kind="Transfer"):
    db.add(PlayerTransfer(player_id=player.id, vendor=VENDOR, transfer_date=day, transfer_type=kind, fee_display=label,
                          team_out_name=came, team_out_vendor_id=out_id, team_in_name=went, team_in_vendor_id=in_id))
    await db.commit()


async def _gone(db, name="Gone", position=MID, club=None):
    p = Player(name=name, position=position, status=PlayerStatus.CONTRACTED if club else PlayerStatus.EXTERNAL,
               current_club_id=club["id"] if club else None)
    db.add(p)
    await db.commit()
    return p


def test_months_are_calendar_months():
    assert add_months(date(2026, 12, 30), 18) == date(2028, 6, 30)
    assert add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)
    assert add_months(date(2027, 2, 28), -12) == date(2026, 2, 28)
    assert add_months(date(2026, 1, 5), -1) == date(2025, 12, 5)


async def test_contracts_ending(client, db, clubs):
    them = clubs["them"]
    later, soon, ended, unknown = [await _player(db, them, n) for n in ("Later", "Soon", "Ended", "Unknown")]
    await _player(db, them, "Long", years=4)
    await _ends(db, later, TODAY + timedelta(days=450))
    await _ends(db, soon, TODAY + timedelta(days=100))
    await _ends(db, ended, TODAY - timedelta(days=1))
    await _ends(db, unknown, None)
    f = (await _facts(client, clubs["us"], them))["contracts"]
    assert f["text"] == "2 contracts end within 18 months, 1 of them within a year"
    assert f["note"] == "We know the end date for 4 of 5 players."
    assert _names(f) == ["Soon", "Later"]
    await _ends(db, later, None)
    assert (await _facts(client, clubs["us"], them))["contracts"]["text"] == "1 contract ends within a year"


async def test_an_imported_date_fills_in_for_a_contract_without_one(client, db, clubs):
    them, soon, later = clubs["them"], TODAY + timedelta(days=100), TODAY + timedelta(days=900)
    imported = await _player(db, them, "Imported", contract_expiry=soon)
    past = await _player(db, them, "Imported, passed", contract_expiry=TODAY - timedelta(days=1))
    both = await _player(db, them, "Both", contract_expiry=soon)
    for player, end in ((imported, None), (past, None), (both, later)):
        await _ends(db, player, end)
    f = (await _facts(client, clubs["us"], them))["contracts"]
    assert _names(f) == ["Imported"]
    assert f["note"] == "We know the end date for 2 of 3 players."


async def test_a_loan_ending_isnt_a_contract_ending(client, db, clubs):
    from app.loans.models import LoanStatus, PlayerLoan

    p = await _player(db, clubs["them"], "Borrowed", contract_expiry=TODAY + timedelta(days=100))
    await _ends(db, p, TODAY + timedelta(days=100))
    db.add(PlayerLoan(player_id=p.id, parent_club_id=clubs["us"]["id"], loanee_club_id=clubs["them"]["id"],
                      status=LoanStatus.ACTIVE, start_date=TODAY, end_date=TODAY + timedelta(days=100)))
    await db.commit()
    assert "contracts" not in await _facts(client, clubs["us"], clubs["them"])


async def test_regulars_by_position(client, db, clubs):
    them = clubs["them"]
    for name, position, minutes in (("Keeper", GK, 1800), ("Back A", DEF, 900), ("Back B", DEF, 1700), ("Mid", MID, 1000), ("Spare", FWD, 899)):
        await _player(db, them, name, position=position, minutes=minutes)
    f = (await _facts(client, clubs["us"], them))["regulars"]
    assert f["text"] == "4 regulars: 1 goalkeeper, 2 defenders, 1 midfielder and no forwards"
    assert _names(f) == ["Keeper", "Back A", "Back B", "Mid"]
    assert f["note"] == "A regular has played 900 league minutes or more this season, here or at another club."
    assert f["players"][0]["detail"] == "1,800 league minutes"


async def test_who_hardly_plays(client, db, clubs):
    them = clubs["them"]
    await _player(db, them, "Fringe", minutes=448)   # 24.9% of 20 matches
    await _player(db, them, "Quarter", minutes=450)  # exactly 25%
    hurt = await _player(db, them, "Hurt", minutes=440)
    new = await _player(db, them, "New", minutes=90)
    await _player(db, them, "No record")
    for n in range(10):  # 440 of the 900 he was available for
        db.add(PlayerInjuryFixture(player_id=hurt.id, fixture_vendor_id=f"h{n}", league_id="39", season=SEASON,
                                   team_vendor_id="9002", injury_type="Missing Fixture", reason="Knee Injury"))
    await _transfer(db, new, max(date(int(SEASON), 9, 1), TODAY - timedelta(days=5)) if TODAY >= date(int(SEASON), 9, 1) else TODAY)
    f = (await _facts(client, clubs["us"], them))["little_played"]
    if TODAY >= date(int(SEASON), 9, 1):  # before September nobody has joined late
        assert _names(f) == ["Fringe"]
        assert f["text"] == "1 player has played under 25% of league minutes this season"
    assert f["players"][-1]["detail"] == "24% of league minutes"


async def test_joined_and_left(client, db, clubs):
    us, them = clubs["us"], clubs["them"]
    signed = await _player(db, them, "Signed")
    day = TODAY - timedelta(days=60)
    for n, came in enumerate(("Leeds", "Leeds United", "Leeds")):  # the feed repeats itself
        await _transfer(db, signed, day + timedelta(days=n), came=came)
    sold = await _gone(db, "Sold", club=us)
    await _transfer(db, sold, day, came="Castlebrook", out_id="9002", went="Ashington AFC", in_id="77")
    await _transfer(db, sold, day - timedelta(days=1), came="Castlebrook", out_id="9002", went="Meridian", in_id="9001", label="Free agent")
    passing = await _gone(db, "Passing through")
    await _transfer(db, passing, day - timedelta(days=30))
    await _transfer(db, passing, day, came="Castlebrook", out_id="9002", went="Far FC", in_id="78")
    f = await _facts(client, us, them)
    assert f["joined"]["text"] == "1 player joined in the last 12 months" and _names(f["joined"]) == ["Signed"]
    assert f["joined"]["players"][0]["detail"].startswith("From Leeds, ")
    assert f["left"]["text"] == "2 players left in the last 12 months"
    assert {p["name"]: p["detail"].split(",")[0] for p in f["left"]["players"]} == {"Sold": "To Meridian", "Passing through": "To Far FC"}


@pytest.mark.parametrize("over", [
    {"label": "Return from loan"}, {"label": "Back from Loan"}, {"label": None, "kind": "Loan"}, {"label": "Raise"},
    {"came": "Castlebrook U21"}, {"out_id": "9002"}, {"day": TODAY - timedelta(days=400)}, {"day": TODAY + timedelta(days=3)},
])
async def test_what_isnt_a_player_joining(client, db, clubs, over):
    p = await _player(db, clubs["them"], "Stayed")
    await _transfer(db, p, **{"day": TODAY - timedelta(days=30), **over})
    f = await _facts(client, clubs["us"], clubs["them"])
    assert "joined" not in f and "left" not in f


async def test_someone_still_here_hasnt_left(client, db, clubs):
    p = await _player(db, clubs["them"], "Stayed")
    await _transfer(db, p, TODAY - timedelta(days=30), came="Castlebrook", out_id="9002", went="Leicester", in_id="46")
    assert "left" not in await _facts(client, clubs["us"], clubs["them"])


@pytest.mark.parametrize("is_test,enabled,counts", [(False, True, True), (True, True, False), (False, False, False)])
async def test_only_real_deals_count(client, db, clubs, monkeypatch, is_test, enabled, counts):
    from app.deals.models import Deal, DealStage, DealStatus

    monkeypatch.setattr(settings, "transferx_deal_fees_enabled", enabled)
    p = await _player(db, clubs["them"], "Bought")
    db.add(Deal(buyer_club_id=clubs["them"]["id"], seller_club_id=clubs["us"]["id"], player_id=p.id, agreed_fee=Decimal(9_000_000),
                status=DealStatus.COMPLETED, stage=DealStage.COMPLETED, is_test=is_test, fee_undisclosed=True,
                completed_at=datetime.now(timezone.utc) - timedelta(days=2)))
    await db.commit()
    r = await _facts(client, clubs["us"], clubs["them"])
    assert ("joined" in r) is counts
    if counts:
        assert r["joined"]["players"][0]["detail"].startswith("From Meridian, ")
        assert "9" not in r["joined"]["text"]


async def test_nothing_to_say_says_nothing(client, db, clubs):
    assert await _facts(client, clubs["us"], clubs["them"]) == {}


async def test_only_club_staff_may_look(client, db, clubs):
    url = f"/clubs/{clubs['them']['id']}/facts"
    assert (await client.get(url)).status_code == 401
    agent = _auth_headers(await _register_agent(client, "cf_agent@test.com"))
    assert (await client.get(url, headers=agent)).status_code == 403
    assert (await client.get(f"/clubs/{uuid.uuid4()}/facts", headers=clubs["us"]["headers"])).status_code == 404


async def test_a_private_player_is_only_in_his_own_clubs_facts(client, db, clubs):
    p = await _player(db, clubs["them"], "Hidden", minutes=1800, visibility=PlayerVisibility.PRIVATE)
    await _ends(db, p, TODAY + timedelta(days=100))
    gone = await _gone(db, "Hidden and gone")
    gone.visibility = PlayerVisibility.PRIVATE
    await _transfer(db, gone, TODAY - timedelta(days=30), came="Castlebrook", out_id="9002", went="Far FC", in_id="78")
    assert await _facts(client, clubs["us"], clubs["them"]) == {}
    assert set(await _facts(client, clubs["them"], clubs["them"])) == {"contracts", "regulars", "left"}


async def test_open_business_changes_nothing(client, db, clubs):
    """Deals, offers, listings and money must not show, even by a number moving."""
    from app.clubs.models import ClubFinance
    from app.deals.models import Deal, DealStage, DealStatus

    us, them = clubs["us"], clubs["them"]
    third = await _club(client, db, "cf_third@test.com", "Thornmere", "9003")
    p = await _player(db, them, "Target", minutes=1800)
    await _ends(db, p, TODAY + timedelta(days=200))
    before = await _facts(client, us, them)
    r = await client.post("/offers", json={"player_id": str(p.id), "to_club_id": str(them["id"]), "fee_amount": 9_000_000}, headers=third["headers"])
    assert r.status_code == 201, r.text
    r = await client.post("/sales", json={"player_id": str(p.id), "sale_type": "FIXED_PRICE", "asking_price": 20_000_000, "excluded_club_ids": [str(us["id"])]}, headers=them["headers"])
    assert r.status_code == 201, r.text
    db.add(Deal(buyer_club_id=third["id"], seller_club_id=them["id"], player_id=p.id, agreed_fee=Decimal(9_000_000),
                status=DealStatus.IN_PROGRESS, stage=DealStage.AGREEMENT))
    contract = (await db.execute(select(Contract).where(Contract.player_id == p.id))).scalar_one()
    contract.club_valuation, contract.wage_weekly, contract.notes = Decimal(1), Decimal(999_999), "Desperate to sell"
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == them["id"]))).scalar_one()
    finance.transfer_budget_total = Decimal(0)
    await db.commit()
    assert await _facts(client, us, them) == before


# ── The lines on a player's page ──────────────────────────────────────────────


async def _lines(client, viewer, player):
    r = await client.get(f"/players/{player.id}/club-facts", headers=viewer["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def test_the_lines_are_about_players_in_his_position(client, db, clubs):
    us, them = clubs["us"], clubs["them"]
    target = await _player(db, them, "Target", years=0)
    await _ends(db, target, TODAY + timedelta(days=100))
    assert await _lines(client, us, target) == {"club_name": "Castlebrook", "lines": []}
    day = TODAY - timedelta(days=60)
    mate, other = await _player(db, them, "Mate"), await _player(db, them, "Forward", position=FWD)
    for p in (target, mate, other):
        await _transfer(db, p, day)
        await _ends(db, p, TODAY + timedelta(days=100))
    assert (await _lines(client, us, target))["lines"] == [
        "1 defender joined in the last 12 months", "1 other defender has a contract ending within a year"]
    for name in ("Out A", "Out B"):
        await _transfer(db, await _gone(db, name, position=DEF), day, came="Castlebrook", out_id="9002", went="Far FC", in_id="78")
    assert (await _lines(client, us, target))["lines"][0] == "1 defender joined in the last 12 months and 2 left"


async def test_no_lines_for_our_own_player_or_one_with_no_club(client, db, clubs):
    p = await _player(db, clubs["them"], "Theirs")
    assert await _lines(client, clubs["them"], p) is None
    assert await _lines(client, clubs["us"], await _gone(db)) is None
    p.visibility = PlayerVisibility.PRIVATE
    await db.commit()
    assert (await client.get(f"/players/{p.id}/club-facts", headers=clubs["us"]["headers"])).status_code == 404
    assert (await client.get(f"/players/{p.id}/club-facts")).status_code == 401


async def test_a_bigger_squad_takes_no_more_queries(client, db, clubs, db_engine):
    from app.clubs.facts import for_club
    from app.clubs.models import Club

    club, counts = await db.get(Club, clubs["them"]["id"]), []
    for n in range(8):
        p = await _player(db, clubs["them"], f"P{n}", minutes=100 + n * 200)
        await _transfer(db, p, TODAY - timedelta(days=40))
        await _ends(db, p, TODAY + timedelta(days=90))
        if n in (1, 7):
            await db.refresh(club)
            with _QueryCounter(db_engine) as q:
                await for_club(db, club)
            counts.append(q.n)
    assert counts[0] == counts[1]
