"""Regression tests for P1.1:
- D2: club-to-club offers hide buyer wage/contract_years from seller, refuse seller
  countering personal terms, enforce FIFA 5-year max, and validate to_club_id == owner
- Order book excludes loan offers from permanent bid rankings and blocks lowball probes
- Listing exclusions enforced on enquiries, GET /sales, and GET /scouting/market-hits,
  with a genuinely neutral refusal message
- Enquiry detail returns open_sale_id for Enquiry -> Offer handoff
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.clubs.models import ClubFinance
from app.scouting.models import Shortlist, ShortlistItem
from tests.conftest import _auth_headers, _register
from tests.test_offers import _create_player, _get_seller_club_id, _give_budget

pytestmark = pytest.mark.asyncio


async def _give_full_budget(db):
    await _give_budget(db)
    for f in (await db.execute(select(ClubFinance))).scalars():
        f.wage_budget_total_weekly = Decimal("500000")
    await db.commit()


async def test_d2_offer_personal_terms_hidden_from_seller_and_to_club_validated(client: AsyncClient, db):
    seller = await _register(client, "p11_d2_s@test.com", club_name="D2 Seller FC")
    buyer = await _register(client, "p11_d2_b@test.com", club_name="D2 Buyer FC")
    bystander = await _register(client, "p11_d2_x@test.com", club_name="D2 Bystander FC")
    await _give_full_budget(db)

    seller_id = await _get_seller_club_id(client, _auth_headers(seller))
    bystander_id = await _get_seller_club_id(client, _auth_headers(bystander))
    player = await _create_player(client, _auth_headers(seller), name="D2 Player")

    # 1. Contract years > 5 rejected (FIFA 5-year cap)
    r_years = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_id, "fee_amount": 5_000_000, "contract_years": 7},
        headers=_auth_headers(buyer),
    )
    assert r_years.status_code == 422

    # 2. Wrong to_club_id rejected
    r_wrong = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": bystander_id, "fee_amount": 5_000_000},
        headers=_auth_headers(buyer),
    )
    assert r_wrong.status_code == 400
    assert "owns the player" in r_wrong.json()["detail"].lower()

    # 3. Buyer-internal wage_weekly/contract_years hidden from seller; seller cannot counter them
    r_created = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_id,
            "fee_amount": 10_000_000,
            "contract_years": 4,
        },
        headers=_auth_headers(buyer),
    )
    assert r_created.status_code == 201, r_created.text
    created = r_created.json()
    offer_id = created["id"]

    # Buyer still sees their own internal estimate
    buyer_view = (await client.get(f"/offers/{offer_id}", headers=_auth_headers(buyer))).json()
    assert buyer_view["wage_weekly"] is None  # offers never name a wage
    assert buyer_view["contract_years"] == 4

    # Seller never sees buyer's personal terms estimate
    seller_view = (await client.get(f"/offers/{offer_id}", headers=_auth_headers(seller))).json()
    assert seller_view["wage_weekly"] is None
    assert seller_view["contract_years"] is None
    assert seller_view["contract_end_date"] is None
    for ev in seller_view["events"]:
        assert "wage_weekly" not in (ev.get("payload") or {})
        assert "contract_years" not in (ev.get("payload") or {})

    # Seller cannot counter wage_weekly or contract_years
    bad_counter = await client.post(
        f"/offers/{offer_id}/counter",
        json={"fee_amount": 12_000_000, "wage_weekly": 50_000},
        headers=_auth_headers(seller),
    )
    assert bad_counter.status_code == 400
    assert "personal terms" in bad_counter.json()["detail"].lower()
    bad_counter = await client.post(
        f"/offers/{offer_id}/counter", json={"fee_amount": 12_000_000, "contract_years": 2},
        headers=_auth_headers(seller),
    )
    assert bad_counter.status_code == 400
    assert "deal room" in bad_counter.json()["detail"].lower()


async def test_order_book_excludes_loans_and_blocks_lowball_probe(client: AsyncClient, db):
    seller = await _register(client, "p11_ob_s@test.com", club_name="OB Seller FC")
    real_buyer = await _register(client, "p11_ob_b1@test.com", club_name="OB Real Buyer FC")
    probe_buyer = await _register(client, "p11_ob_b2@test.com", club_name="OB Probe Buyer FC")
    loan_buyer = await _register(client, "p11_ob_b3@test.com", club_name="OB Loan Buyer FC")
    await _give_full_budget(db)

    seller_id = await _get_seller_club_id(client, _auth_headers(seller))
    player = await _create_player(client, _auth_headers(seller), name="OB Striker")
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": seller_id, "start_date": "2024-07-01", "end_date": "2028-06-30", "wage_weekly": 30_000},
        headers=_auth_headers(seller),
    )
    sale = (await client.post(
        "/sales",
        json={
            "player_id": player["id"],
            "sale_type": "OPEN_TO_OFFERS",
            "availability": "EITHER",
            "asking_price": 20_000_000,
            "bidder_visibility": "RANKING",
        },
        headers=_auth_headers(seller),
    )).json()

    # Real buyer bids £20m
    assert (await client.post(
        "/offers",
        json={"player_id": player["id"], "sale_id": sale["id"], "to_club_id": seller_id, "fee_amount": 20_000_000},
        headers=_auth_headers(real_buyer),
    )).status_code == 201

    # Loan buyer sends a loan offer
    r_loan = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "sale_id": sale["id"],
            "to_club_id": seller_id,
            "deal_type": "LOAN",
            "loan_start": (date.today() + timedelta(days=1)).isoformat(),
            "loan_end": (date.today() + timedelta(days=180)).isoformat(),
            "loan_fee": 1_000_000,
            "wage_split_pct": 1.0,
        },
        headers=_auth_headers(loan_buyer),
    )
    assert r_loan.status_code == 201, r_loan.text

    # Loan buyer gets no permanent bid tiers or rank
    loan_book = (await client.get(f"/sales/{sale['id']}/order-book", headers=_auth_headers(loan_buyer))).json()
    assert loan_book["tiers"] == []
    assert loan_book["your_rank"] is None

    # Probe buyer sends a £1 lowball bid -> gets no rival tiers or rank
    assert (await client.post(
        "/offers",
        json={"player_id": player["id"], "sale_id": sale["id"], "to_club_id": seller_id, "fee_amount": 1},
        headers=_auth_headers(probe_buyer),
    )).status_code == 201
    probe_book = (await client.get(f"/sales/{sale['id']}/order-book", headers=_auth_headers(probe_buyer))).json()
    assert probe_book["tiers"] == []
    assert probe_book["your_rank"] is None
    probe_comp = (await client.get(f"/offers/competition/{player['id']}", headers=_auth_headers(probe_buyer))).json()
    assert probe_comp["tiers"] == []
    assert probe_comp["your_rank"] is None


async def test_listing_exclusions_enforced_on_enquiries_sales_list_and_market_hits(client: AsyncClient, db):
    seller = await _register(client, "p11_ex_s@test.com", club_name="Excl Seller FC")
    rival = await _register(client, "p11_ex_r@test.com", club_name="Excl Rival FC")
    other = await _register(client, "p11_ex_o@test.com", club_name="Excl Other FC")
    await _give_full_budget(db)

    rival_id = await _get_seller_club_id(client, _auth_headers(rival))
    other_id = await _get_seller_club_id(client, _auth_headers(other))
    player = await _create_player(client, _auth_headers(seller), name="Excl Midfielder")

    # Both rival and other shortlist the player
    for cid in (rival_id, other_id):
        sl = Shortlist(club_id=uuid.UUID(cid), name="Targets")
        db.add(sl)
        await db.flush()
        db.add(ShortlistItem(shortlist_id=sl.id, player_id=uuid.UUID(player["id"])))
    await db.commit()

    sale = (await client.post(
        "/sales",
        json={"player_id": player["id"], "sale_type": "OPEN_TO_OFFERS", "excluded_club_ids": [rival_id]},
        headers=_auth_headers(seller),
    )).json()

    # 1. Excluded club cannot create an enquiry, and refusal message is neutral
    enq_r = await client.post(
        "/enquiries",
        json={"player_id": player["id"], "body": "Is he available?"},
        headers=_auth_headers(rival),
    )
    assert enq_r.status_code == 400
    assert "from your club" not in enq_r.json()["detail"].lower()

    # 2. Excluded listing hidden from GET /sales and GET /scouting/market-hits for rival
    rival_sales = (await client.get("/sales", headers=_auth_headers(rival))).json()["items"]
    assert all(s["id"] != sale["id"] for s in rival_sales)
    rival_hits = (await client.get("/scouting/market-hits", headers=_auth_headers(rival))).json()
    assert all(h["sale_id"] != sale["id"] for h in rival_hits)

    # 3. Non-excluded club sees the listing, gets market hit, and gets open_sale_id on enquiry
    other_sales = (await client.get("/sales", headers=_auth_headers(other))).json()["items"]
    assert any(s["id"] == sale["id"] for s in other_sales)
    other_hits = (await client.get("/scouting/market-hits", headers=_auth_headers(other))).json()
    assert any(h["sale_id"] == sale["id"] for h in other_hits)

    enq_o = (await client.post(
        "/enquiries",
        json={"player_id": player["id"], "body": "Interested in discussing a fee.", "is_anonymous": True},
        headers=_auth_headers(other),
    )).json()
    detail = (await client.get(f"/enquiries/{enq_o['id']}", headers=_auth_headers(other))).json()
    assert detail["open_sale_id"] == sale["id"]
    assert detail["is_anonymous"] is True
