"""A club that isn't playable this season (relegated out of the leagues
TransferEx runs) keeps its account and can read, but can't trade, and no one
can make it an offer or enquiry."""
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.conftest import _auth_headers, _register
from tests.test_offers import _create_player, _get_seller_club_id, _give_budget

pytestmark = pytest.mark.asyncio


async def _freeze(db, name: str) -> None:
    from app.clubs.models import Club

    db.expire_all()
    club = (await db.execute(select(Club).where(Club.name == name))).scalar_one()
    club.playable = False
    await db.commit()


@pytest.fixture
async def clubs(client: AsyncClient, db):
    down = await _register(client, "down@test.com", club_name="Relegated FC")
    up = await _register(client, "up@test.com", club_name="Premier FC")
    await _give_budget(db)
    theirs = await _create_player(client, _auth_headers(down), name="Down Man")
    mine = await _create_player(client, _auth_headers(up), name="Up Man")
    return {"down": down, "up": up, "theirs": theirs["id"], "mine": mine["id"],
            "down_id": await _get_seller_club_id(client, _auth_headers(down)),
            "up_id": await _get_seller_club_id(client, _auth_headers(up))}


async def test_a_club_that_isnt_playable_cannot_trade_but_can_read(client: AsyncClient, db, clubs):
    await _freeze(db, "Relegated FC")
    h = _auth_headers(clubs["down"])

    me = await client.get("/clubs/me", headers=h)
    assert me.status_code == 200 and me.json()["playable"] is False

    r = await client.post("/offers", json={"player_id": clubs["mine"], "to_club_id": clubs["up_id"], "fee_amount": 1_000_000}, headers=h)
    assert r.status_code == 403
    assert r.json()["detail"] == "Relegated FC isn't taking part in transfers on TransferEx this season."
    r = await client.post("/sales", json={"player_id": clubs["theirs"], "sale_type": "OPEN_TO_OFFERS"}, headers=h)
    assert r.status_code == 403
    assert (await client.get(f"/clubs/{clubs['down_id']}/players", headers=h)).status_code == 200


async def test_no_one_can_make_it_an_offer_or_enquiry(client: AsyncClient, db, clubs):
    await _freeze(db, "Relegated FC")
    h = _auth_headers(clubs["up"])

    r = await client.post("/offers", json={"player_id": clubs["theirs"], "to_club_id": clubs["down_id"], "fee_amount": 1_000_000}, headers=h)
    assert r.status_code == 400
    assert r.json()["detail"].startswith("He plays for Relegated FC, which isn't taking part")
    r = await client.post("/enquiries", json={"player_id": clubs["theirs"], "body": "Would you sell?"}, headers=h)
    assert r.status_code == 400
    assert "isn't taking part" in r.json()["detail"]


async def test_a_playable_club_is_unaffected(client: AsyncClient, clubs):
    r = await client.post("/offers", json={"player_id": clubs["theirs"], "to_club_id": clubs["down_id"], "fee_amount": 1_000_000},
                          headers=_auth_headers(clubs["up"]))
    assert r.status_code == 201, r.text
    me = await client.get("/clubs/me", headers=_auth_headers(clubs["up"]))
    assert me.json()["playable"] is True
