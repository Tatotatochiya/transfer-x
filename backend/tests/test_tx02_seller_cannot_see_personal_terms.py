"""TX-02: personal terms are the buying club's and the player's business
(D2). The selling club sees that they exist and where they stand, never the
wage, signing bonus or contract length: not on the deal, its personal-terms
endpoint, its negotiation rounds, its terms history, nor its order book. On
a loan, the wage and its split stay visible: they're a term between the clubs."""
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_deal_via_offer, _create_player_for_seller, _get_club_id, _give_budget

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def clubs(client: AsyncClient) -> dict:
    return {
        "buyer": await _register(client, "tx02_b@test.com", club_name="TX02 Buyer FC"),
        "seller": await _register(client, "tx02_s@test.com", club_name="TX02 Seller FC"),
    }


async def _deal_with_terms(client, db, clubs) -> str:
    deal = await _create_deal_via_offer(client, clubs["buyer"], clubs["seller"], db)
    # The deal's agreed wage: from an offer made before offers stopped naming
    # one (2026-12-22), or the consented terms once applied. Either way the
    # selling club mustn't see it.
    from tests.test_deals import _set_deal

    await _set_deal(db, deal["id"], agreed_wage_weekly=Decimal("60000"))
    r = await client.put(f"/deals/{deal['id']}/personal-terms", headers=_auth_headers(clubs["buyer"]),
                         json={"wage_weekly": 75_000, "signing_bonus": 500_000, "length_years": 4, "note": "Our offer"})
    assert r.status_code == 200, r.text
    return deal["id"]


async def test_the_deal_shows_the_seller_where_terms_stand_but_not_what_they_are(client: AsyncClient, db, clubs):
    deal_id = await _deal_with_terms(client, db, clubs)
    seller, buyer = _auth_headers(clubs["seller"]), _auth_headers(clubs["buyer"])

    theirs = (await client.get(f"/deals/{deal_id}", headers=seller)).json()
    assert theirs["agreed_wage_weekly"] is None
    assert theirs["signing_bonus"] is None and theirs["contract_length_years"] is None
    pt = theirs["personal_terms"]
    assert (pt["wage_weekly"], pt["signing_bonus"], pt["length_years"]) == (None, None, None)
    assert pt["player_consent"] == "PENDING" and pt["proposed_by"] == "BUYER"  # where they stand

    alone = (await client.get(f"/deals/{deal_id}/personal-terms", headers=seller)).json()
    assert (alone["wage_weekly"], alone["signing_bonus"], alone["length_years"]) == (None, None, None)

    # The buying club sees everything.
    own = (await client.get(f"/deals/{deal_id}", headers=buyer)).json()
    assert Decimal(str(own["personal_terms"]["wage_weekly"])) == Decimal("75000")
    assert Decimal(str(own["personal_terms"]["signing_bonus"])) == Decimal("500000")
    assert own["personal_terms"]["length_years"] == 4
    assert Decimal(str(own["agreed_wage_weekly"])) == Decimal("60000")


async def test_the_seller_sees_no_rounds_and_no_wage_in_the_terms_history(client: AsyncClient, db, clubs):
    deal_id = await _deal_with_terms(client, db, clubs)
    seller, buyer = _auth_headers(clubs["seller"]), _auth_headers(clubs["buyer"])

    assert (await client.get(f"/deals/{deal_id}/term-proposals", headers=seller)).json() == []
    rounds = (await client.get(f"/deals/{deal_id}/term-proposals", headers=buyer)).json()
    assert [r["kind"] for r in rounds] == ["PERSONAL_TERMS"]

    # Deals edited before the offer's terms were locked have their terms,
    # wage included, recorded as versions.
    import uuid

    from app.deals.room_service import create_terms_version
    from app.deals.service import get_deal_by_id

    row = await get_deal_by_id(db, uuid.UUID(deal_id))
    await create_terms_version(db, row, changed_by_user_id=None)
    row.sell_on_pct = Decimal("0.1")
    await create_terms_version(db, row, changed_by_user_id=None)
    await db.commit()
    versions = (await client.get(f"/deals/{deal_id}/versions", headers=seller)).json()
    assert len(versions) == 2
    for version in versions:
        assert "agreed_wage_weekly" not in version["terms_snapshot"]
        assert "agreed_fee" in version["terms_snapshot"]
    # The first version against nothing: every field with a value is a change.
    diff = (await client.get(f"/deals/{deal_id}/versions/diff", params={"to_version": 1}, headers=seller)).json()
    assert "agreed_fee" in {c["field"] for c in diff["changes"]}
    assert "agreed_wage_weekly" not in {c["field"] for c in diff["changes"]}

    buyer_versions = (await client.get(f"/deals/{deal_id}/versions", headers=buyer)).json()
    assert all(v["terms_snapshot"]["agreed_wage_weekly"] == "60000.00" for v in buyer_versions)
    buyer_diff = (await client.get(f"/deals/{deal_id}/versions/diff", params={"to_version": 1}, headers=buyer)).json()
    assert "agreed_wage_weekly" in {c["field"] for c in buyer_diff["changes"]}


async def test_the_order_book_carries_no_wage_on_a_permanent_offer(client: AsyncClient, db, clubs):
    await _give_budget(db)
    seller, buyer = _auth_headers(clubs["seller"]), _auth_headers(clubs["buyer"])
    player = await _create_player_for_seller(client, seller)
    sale = (await client.post("/sales", json={"player_id": player["id"], "sale_type": "OPEN_TO_OFFERS"},
                              headers=seller)).json()
    r = await client.post("/offers", headers=buyer, json={
        "player_id": player["id"], "to_club_id": await _get_club_id(client, seller), "sale_id": sale["id"],
        "fee_amount": 9_000_000})
    assert r.status_code == 201, r.text
    book = (await client.get(f"/sales/{sale['id']}/order-book", headers=seller)).json()
    entries = book["entries"] if isinstance(book, dict) else book
    assert entries and all(e["wage_weekly"] is None for e in entries)


async def test_on_a_loan_the_wage_stays_a_term_between_the_clubs(client: AsyncClient, db, clubs):
    from tests.test_loans import _budgets, _club_id, _player_with_contract

    seller, buyer = _auth_headers(clubs["seller"]), _auth_headers(clubs["buyer"])
    await _budgets(db)
    parent = await _club_id(client, seller)
    player = await _player_with_contract(client, db, seller, parent, wage=Decimal("40000"))
    offer = (await client.post("/offers", headers=buyer, json={
        "player_id": player["id"], "to_club_id": parent, "deal_type": "LOAN",
        "loan_start": str(date(2027, 1, 1)), "loan_end": str(date(2027, 6, 30)),
        "loan_fee": 500_000, "wage_split_pct": 0.5})).json()
    deal = (await client.post(f"/offers/{offer['id']}/accept", headers=seller)).json()
    theirs = (await client.get(f"/deals/{deal['id']}", headers=seller)).json()
    assert Decimal(str(theirs["agreed_wage_weekly"])) == Decimal("40000")
    assert Decimal(str(theirs["wage_split_pct"])) == Decimal("0.5")
