"""Demo mode, the tester in charge (demo/house.py): "When I say" (speed
`manual`) stops house clubs, agents and players moving on their own; the
tester chooses each deal move and its figures, makes a house club bid for a
listed player or against their own offer, and sees every move the house owes."""
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.test_deals import _create_player_for_seller
from tests.test_demo import _start
from tests.test_demo_house import _agent, _offer, _second_house, _tick, demo, demo_on  # noqa: F401

pytestmark = pytest.mark.asyncio


async def _manual(client, demo) -> None:
    await _start(client, demo["tester"])
    r = await client.patch("/demo/run", headers=demo["h"], json={"speed": "manual", "rivals": "never"})
    assert r.status_code == 200 and r.json()["speed"] == "manual", r.text


async def test_when_i_say_nothing_moves_until_the_tester_does(client: AsyncClient, db, demo):
    from app.offers.models import Offer

    await _manual(client, demo)
    offer = await _offer(client, demo, 8_000_000)
    assert await _tick(demo) == 0
    db.expire_all()
    assert (await db.get(Offer, uuid.UUID(offer["id"]))).status.value == "SENT"

    # The offer page and the waiting list say what its rules would do.
    controls = (await client.get(f"/demo/offers/{offer['id']}", headers=demo["h"])).json()
    assert controls["house_move"] and controls["rules"] == "counter at £10m"
    [item] = (await client.get("/demo/waiting", headers=demo["h"])).json()
    assert (item["type"], item["link"]) == ("offer", f"/offers/{offer['id']}")
    assert "its rules say counter at £10m" in item["what"]

    # "Let them move" from the list: its rules, now.
    r = await client.post(f"/demo/waiting/offer/{offer['id']}/move", headers=demo["h"])
    assert r.status_code == 200 and r.json()["done"] == "counter", r.text
    assert (await client.get("/demo/waiting", headers=demo["h"])).json() == []  # now the tester's move
    assert (await client.patch("/demo/run", headers=demo["h"], json={"speed": "slow"})).status_code == 422


async def test_the_tester_chooses_the_agents_move_and_its_figures(client: AsyncClient, db, demo):
    from app.deals.models import Deal
    from app.deals.service import get_agent_negotiation

    await _agent(client, db, demo)
    await _manual(client, demo)
    offer = await _offer(client, demo, 10_000_000)
    assert (await client.post(f"/demo/offers/{offer['id']}/make", headers=demo["h"],
                              json={"action": "accept"})).status_code == 200
    deal_id = (await db.execute(select(Deal.id).where(Deal.player_id == uuid.UUID(demo["player"]["id"])))).scalar_one()
    assert await _tick(demo) == 0  # the agent waits too

    move = (await client.get(f"/demo/deals/{deal_id}", headers=demo["h"])).json()["move"]
    assert (move["kind"], move["choices"], move["values"]) == ("agent_terms", ["propose"], {"commission_pct": "0.05"})
    assert move["who"] == "Andy Agent" and "5% commission" in move["rules"]

    bad = await client.post(f"/demo/deals/{deal_id}/make", headers=demo["h"],
                            json={"choice": "propose", "values": {"commission_pct": 0.5}})
    assert bad.status_code == 409
    wrong = await client.post(f"/demo/deals/{deal_id}/make", headers=demo["h"], json={"choice": "accept"})
    assert wrong.status_code == 409 and "can: propose" in wrong.json()["detail"]
    r = await client.post(f"/demo/deals/{deal_id}/make", headers=demo["h"],
                          json={"choice": "propose", "values": {"commission_pct": 0.08}})
    assert r.status_code == 200 and r.json()["done"] == "agent_terms", r.text
    db.expire_all()
    assert (await get_agent_negotiation(db, deal_id)).commission_pct == Decimal("0.08")

    # The club counters 6%; by its rules the agent would come back at 5.5%. The tester has him take it.
    r = await client.post(f"/deals/{deal_id}/agent-negotiation/club-counter", headers=demo["h"],
                          json={"commission_pct": 0.06, "commission_payer": "BUYER"})
    assert r.status_code == 200, r.text
    move = (await client.get(f"/demo/deals/{deal_id}", headers=demo["h"])).json()["move"]
    assert move["kind"] == "commission_answer" and move["choices"] == ["accept", "counter"]
    assert (await client.post(f"/demo/deals/{deal_id}/make", headers=demo["h"],
                              json={"choice": "accept"})).json()["done"] == "commission_accepted"


async def test_a_house_club_bids_for_a_listed_player_when_the_tester_says(client: AsyncClient, db, demo):
    from app.offers.models import Offer, OfferMessage

    mine = await _create_player_for_seller(client, demo["h"])
    await _manual(client, demo)
    sale = (await client.post("/sales", headers=demo["h"], json={
        "player_id": mine["id"], "sale_type": "OPEN_TO_OFFERS", "asking_price": 12_000_000})).json()
    assert await _tick(demo) == 0  # no house club bids on its own
    [item] = (await client.get("/demo/waiting", headers=demo["h"])).json()
    assert item["type"] == "listing"

    listing = (await client.get(f"/demo/sales/{sale['id']}", headers=demo["h"])).json()
    [club] = listing["clubs"]
    assert club["name"] == "House Rovers" and Decimal(club["fee_amount"]) > 0
    r = await client.post(f"/demo/sales/{sale['id']}/house-offer", headers=demo["h"],
                          json={"club_id": club["id"], "fee_amount": 9_500_000})
    assert r.status_code == 201, r.text
    bid = (await db.execute(select(Offer).where(Offer.player_id == uuid.UUID(mine["id"])))).scalar_one()
    assert bid.fee_amount == Decimal(9_500_000) and str(bid.from_club_id) == club["id"]
    said = [m.body for m in (await db.execute(select(OfferMessage).where(OfferMessage.offer_id == bid.id))).scalars()]
    assert any(b.startswith("Automated (demo, the tester's choice): House Rovers would like") for b in said)
    # It can't bid twice, and nobody else's listing is open to this.
    assert (await client.get(f"/demo/sales/{sale['id']}", headers=demo["h"])).json()["clubs"] == []
    assert (await client.get("/demo/waiting", headers=demo["h"])).json() == []


async def test_the_tester_adds_a_rival_and_can_have_the_seller_take_it(client: AsyncClient, db, demo):
    from app.offers.models import Offer

    await _second_house(client, db)
    await _manual(client, demo)
    offer = await _offer(client, demo, 9_000_000)
    controls = (await client.get(f"/demo/offers/{offer['id']}", headers=demo["h"])).json()
    assert [c["name"] for c in controls["rival_clubs"]] == ["House Wanderers"]
    assert "sell_to_rival" not in controls["actions"]

    r = await client.post(f"/demo/offers/{offer['id']}/rival", headers=demo["h"], json={"fee_amount": 11_000_000})
    assert r.status_code == 201, r.text
    controls = (await client.get(f"/demo/offers/{offer['id']}", headers=demo["h"])).json()
    assert controls["rivals"] == [{"club": "House Wanderers", "fee_amount": "11000000.00"}]
    assert "sell_to_rival" in controls["actions"] and controls["rival_clubs"] == []

    r = await client.post(f"/demo/offers/{offer['id']}/make", headers=demo["h"], json={"action": "sell_to_rival"})
    assert r.status_code == 200, r.text
    db.expire_all()
    offers = {o.fee_amount: o.status.value for o in (await db.execute(
        select(Offer).where(Offer.player_id == uuid.UUID(demo["player"]["id"])))).scalars()}
    assert offers == {Decimal(9_000_000): "REJECTED", Decimal(11_000_000): "ACCEPTED"}


async def test_the_tester_sets_the_terms_the_agent_asks_for(client: AsyncClient, db, demo):
    from app.deals.service import get_personal_terms
    from tests.test_demo_house import _deal_at_terms

    await _agent(client, db, demo)
    deal_id = await _deal_at_terms(client, db, demo)  # instant up to here
    await client.patch("/demo/run", headers=demo["h"], json={"speed": "manual"})
    assert await _tick(demo) == 0

    move = (await client.get(f"/demo/deals/{deal_id}", headers=demo["h"])).json()["move"]
    assert move["kind"] == "terms_proposed" and set(move["values"]) == {"wage_weekly", "length_years"}
    r = await client.post(f"/demo/deals/{deal_id}/make", headers=demo["h"],
                          json={"values": {"wage_weekly": 55000, "length_years": 3}})
    assert r.status_code == 200, r.text
    db.expire_all()
    pt = await get_personal_terms(db, uuid.UUID(deal_id))
    assert (pt.wage_weekly, pt.length_years, pt.proposed_by) == (Decimal(55000), 3, "PLAYER")
