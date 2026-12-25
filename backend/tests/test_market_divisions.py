"""The market's division filter (leagues-and-club-teams spec §5.3): Premier
League, Championship, League One, League Two and other, from the player's
club on TransferEx, else the real-world team he plays for."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.world.divisions import division_of, nearby, parse
from tests.conftest import _auth_headers, _register
from tests.test_offers import _create_player

pytestmark = pytest.mark.asyncio


def test_division_rules():
    assert division_of("League One", "England") == "league_one"
    assert division_of("Championship", "Wales") == "championship"  # Cardiff, Swansea
    assert division_of("Premier League", "Ukraine") == "other"
    assert division_of(None, None) == "other"
    assert nearby("premier_league") == ["premier_league", "championship"]
    assert nearby("league_one") == ["championship", "league_one", "league_two"]
    assert nearby("league_two") == ["league_one", "league_two"]
    assert nearby("other") == []
    assert parse("league_one, other") == ["league_one", "other"]
    with pytest.raises(ValueError):
        parse("serie_a")


@pytest.fixture
async def market(db):
    from app.players.models import Player, PlayerStatus
    from app.world.models import WorldTeam

    teams = {
        "Wigan": ("League One", "England"), "Swansea": ("Championship", "Wales"),
        "Notts County": ("League Two", "England"), "Sevilla": ("La Liga", "Spain"),
    }
    for i, (name, (league, country)) in enumerate(teams.items()):
        team = WorldTeam(vendor="api-football", vendor_id=f"div{i}", name=name, league_name=league, country=country)
        db.add(team)
        await db.flush()
        db.add(Player(name=f"{name} Player", position="MID", status=PlayerStatus.EXTERNAL, world_team_id=team.id))
    db.add(Player(name="No Team Player", position="MID", status=PlayerStatus.FREE_AGENT))
    await db.commit()


async def _sign(client, db, email: str, club_name: str, player_name: str):
    """A club with a player under contract to it."""
    from app.clubs.models import Club
    from app.players.models import Player, PlayerStatus

    owner = await _register(client, email, club_name=club_name)
    made = await _create_player(client, _auth_headers(owner), name=player_name)
    club = (await db.execute(select(Club).where(Club.name == club_name))).scalar_one()
    player = (await db.execute(select(Player).where(Player.name == made["name"]))).scalar_one()
    player.current_club_id, player.status = club.id, PlayerStatus.CONTRACTED
    await db.commit()
    return owner, club


async def _names(client, **params) -> set[str]:
    r = await client.get("/players/market", params={"page_size": 100, **params})
    assert r.status_code == 200, r.text
    return {p["name"] for p in r.json()["items"]}


async def test_filtering_by_division(client: AsyncClient, market):
    assert await _names(client, divisions="league_one") == {"Wigan Player"}
    assert await _names(client, divisions="championship,league_two") == {"Swansea Player", "Notts County Player"}
    assert await _names(client, divisions="other") == {"Sevilla Player", "No Team Player"}
    assert len(await _names(client)) == 5
    assert (await client.get("/players/market", params={"divisions": "serie_a"})).status_code == 422


async def test_a_club_on_transferx_decides_its_players_division(client: AsyncClient, db):
    owner, club = await _sign(client, db, "div_owner@test.com", "Div United", "Div Man")
    club.league_name, club.country = "Championship", "England"
    await db.commit()

    assert await _names(client, divisions="championship") == {"Div Man"}
    me = (await client.get("/clubs/me", headers=_auth_headers(owner))).json()
    assert me["division"] == "championship"


async def test_buyable_leaves_out_clubs_not_taking_part(client: AsyncClient, db):
    _, club = await _sign(client, db, "div_down@test.com", "Down Athletic", "Down Man")
    assert "Down Man" in await _names(client, buyable="true")

    club.playable = False
    await db.commit()
    assert "Down Man" not in await _names(client, buyable="true")
    assert "Down Man" in await _names(client)  # still there to scout


async def test_a_listed_player_carries_his_listings_terms(client: AsyncClient, db):
    """Browse players tells a listing without a price from one with none it can
    show. Signed out, neither is there, as `GET /sales` needs a login."""
    rows = {}
    for i, (name, terms) in enumerate({
        "Priced": {"sale_type": "OPEN_TO_OFFERS", "asking_price": 16_000_000},
        "Open": {"sale_type": "OPEN_TO_OFFERS"},
        "Loan Only": {"sale_type": "OPEN_TO_OFFERS", "availability": "LOAN"},
        "Unlisted": None,
    }.items()):
        owner, _ = await _sign(client, db, f"terms{i}@test.com", f"Terms {i} FC", name)
        rows[name] = _auth_headers(owner)
        if terms:
            pid = (await client.get("/players/market", params={"search": name}, headers=rows[name])).json()["items"][0]["id"]
            made = await client.post("/sales", json={"player_id": pid, **terms}, headers=rows[name])
            assert made.status_code == 201, made.text

    async def terms_of(headers=None):
        items = (await client.get("/players/market", headers=headers)).json()["items"]
        return {p["name"]: (p["asking_price"], p["listed_for"]) for p in items if p["name"] in rows}

    assert await terms_of(rows["Unlisted"]) == {
        "Priced": (16_000_000, "TRANSFER"), "Open": (None, "TRANSFER"), "Loan Only": (None, "LOAN"), "Unlisted": (None, None),
    }
    assert set((await terms_of()).values()) == {(None, None)}


async def test_a_listing_that_shuts_a_club_out_tells_it_nothing(client: AsyncClient, db):
    """The list and the player page follow `GET /sales`: the club left out
    gets no price and no sign of the listing's terms; everyone else does."""
    seller, _ = await _sign(client, db, "shut_seller@test.com", "Seller FC", "Shut Man")
    out, out_club = await _sign(client, db, "shut_out@test.com", "Left Out FC", "Other A")
    other, other_club = await _sign(client, db, "shut_other@test.com", "Welcome FC", "Other B")
    h = _auth_headers(seller)
    pid = (await client.get("/players/market", params={"search": "Shut Man"}, headers=h)).json()["items"][0]["id"]
    made = await client.post("/sales", headers=h, json={
        "player_id": pid, "sale_type": "OPEN_TO_OFFERS", "asking_price": 16_000_000, "excluded_club_ids": [str(out_club.id)]})
    assert made.status_code == 201, made.text

    async def seen(headers=None):
        row = (await client.get("/players/market", params={"search": "Shut Man"}, headers=headers)).json()["items"][0]
        page = (await client.get(f"/players/market/{pid}", headers=headers)).json()
        assert (row["asking_price"], row["listed_for"]) == (page["asking_price"], page["listed_for"])
        return page["asking_price"], page["listed_for"]

    assert await seen(_auth_headers(out)) == (None, None)
    assert await seen(_auth_headers(other)) == (16_000_000, "TRANSFER")
    assert await seen(h) == (16_000_000, "TRANSFER")
    assert await seen() == (None, None)

    # Nor through the model: its gap is measured against the asking price.
    from app.players.models import Player
    from app.valuation.service import get_reference_prices
    player = await db.get(Player, uuid.UUID(pid))
    assert await get_reference_prices(db, [player], viewer_club_id=out_club.id) == {}
    assert await get_reference_prices(db, [player], viewer_club_id=other_club.id) == {player.id: 16_000_000}
