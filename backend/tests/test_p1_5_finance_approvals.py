"""Regression tests for P1.5:
- Server-computed budget_after on GET /clubs/me/approvals (and single view):
  - CREATE_OFFER subtracts full amount
  - IMPROVE_OFFER / buyer ACCEPT_OFFER subtract only the delta above already-reserved fee
  - Seller ACCEPT_OFFER returns budget_after=None (incoming sale brings cash in)
- GET /clubs/me/commitments returns row-level attribution matching ClubFinance
  for reserved offers, in-progress deals (including add-ons), and completed deals
  with unpaid instalments, updating when an instalment is marked paid.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget
from tests.test_deals import _create_deal_via_offer, _make_superuser

pytestmark = pytest.mark.asyncio


async def _set_threshold(client: AsyncClient, owner: dict, amount: float | None):
    resp = await client.patch(
        "/clubs/me/approval-policy",
        json={"approval_threshold": amount},
        headers=_auth_headers(owner),
    )
    assert resp.status_code == 200, resp.text


async def test_approvals_budget_after_for_create_improve_buyer_accept_and_seller_accept(
    client: AsyncClient, db
):
    buyer = await _register(client, "p15_b@test.com", club_name="P15 Buyers FC")
    seller = await _register(client, "p15_s@test.com", club_name="P15 Sellers FC")
    await _give_budget(db)  # 100M transfer budget each
    await _set_threshold(client, buyer, 5_000_000)
    await _set_threshold(client, seller, 5_000_000)

    b_mgr = await _create_staff(client, db, _auth_headers(buyer), "p15_bmgr@test.com", "MANAGER")
    s_mgr = await _create_staff(client, db, _auth_headers(seller), "p15_smgr@test.com", "MANAGER")

    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    p1 = (await client.post("/players", json={"name": "P15 Create", "position": "FWD"}, headers=_auth_headers(seller))).json()
    p2 = (await client.post("/players", json={"name": "P15 Improve", "position": "MID"}, headers=_auth_headers(seller))).json()
    p3 = (await client.post("/players", json={"name": "P15 Counter", "position": "DEF"}, headers=_auth_headers(seller))).json()

    # 1. Buyer manager CREATE_OFFER 10M (budget remaining 100M -> budget_after 90M)
    r_create = await client.post(
        "/offers",
        json={"player_id": p1["id"], "to_club_id": seller_club_id, "fee_amount": 10_000_000},
        headers=_auth_headers(b_mgr),
    )
    assert r_create.status_code == 202, r_create.text
    create_appr_id = r_create.json()["approval_id"]

    # 2. Buyer owner sends 4M offer (under threshold, reserves 4M -> remaining 96M),
    #    then buyer manager improves to 9M (delta = 5M -> budget_after 91M, NOT 87M!)
    r_o2 = await client.post(
        "/offers",
        json={"player_id": p2["id"], "to_club_id": seller_club_id, "fee_amount": 4_000_000},
        headers=_auth_headers(buyer),
    )
    assert r_o2.status_code == 201, r_o2.text
    o2_id = r_o2.json()["id"]

    r_imp = await client.post(
        f"/offers/{o2_id}/improve",
        json={"fee_amount": 9_000_000},
        headers=_auth_headers(b_mgr),
    )
    assert r_imp.status_code == 202, r_imp.text
    improve_appr_id = r_imp.json()["approval_id"]

    # 3. Buyer owner sends 6M offer (reserves 6M -> remaining 90M),
    #    seller manager tries to accept 6M (captured as seller ACCEPT_OFFER -> budget_after MUST be None!),
    #    seller owner counters to 11M, buyer manager accepts 11M (delta = 5M -> budget_after 85M!)
    r_o3 = await client.post(
        "/offers",
        json={"player_id": p3["id"], "to_club_id": seller_club_id, "fee_amount": 6_000_000},
        headers=_auth_headers(buyer),
    )
    assert r_o3.status_code == 201, r_o3.text
    o3_id = r_o3.json()["id"]

    r_s_acc = await client.post(f"/offers/{o3_id}/accept", headers=_auth_headers(s_mgr))
    assert r_s_acc.status_code == 202, r_s_acc.text
    seller_accept_id = r_s_acc.json()["approval_id"]

    r_cnt = await client.post(
        f"/offers/{o3_id}/counter",
        json={"fee_amount": 11_000_000},
        headers=_auth_headers(seller),
    )
    assert r_cnt.status_code == 200, r_cnt.text

    r_b_acc = await client.post(f"/offers/{o3_id}/accept", headers=_auth_headers(b_mgr))
    assert r_b_acc.status_code == 202, r_b_acc.text
    buyer_accept_id = r_b_acc.json()["approval_id"]

    # Verify list endpoint for buyer (remaining is now 90M after 4M + 6M reserved)
    b_list = (await client.get("/clubs/me/approvals?approval_status=PENDING", headers=_auth_headers(buyer))).json()
    by_id = {a["id"]: a for a in b_list}
    # CREATE_OFFER 10M against 90M remaining -> 80M
    assert Decimal(str(by_id[create_appr_id]["budget_after"])) == Decimal("80000000")
    # IMPROVE_OFFER 9M (already reserved 4M, delta 5M) against 90M remaining -> 85M
    assert Decimal(str(by_id[improve_appr_id]["budget_after"])) == Decimal("85000000")
    # Buyer ACCEPT_OFFER 11M (already reserved 6M, delta 5M) against 90M remaining -> 85M
    assert Decimal(str(by_id[buyer_accept_id]["budget_after"])) == Decimal("85000000")

    # Verify list AND single view for seller: incoming sale MUST NOT subtract from transfer budget
    s_list = (await client.get("/clubs/me/approvals?approval_status=PENDING", headers=_auth_headers(seller))).json()
    s_by_id = {a["id"]: a for a in s_list}
    assert s_by_id[seller_accept_id]["budget_after"] is None
    s_one = (await client.get(f"/clubs/me/approvals/{seller_accept_id}", headers=_auth_headers(seller))).json()
    assert s_one["budget_after"] is None


async def test_commitments_endpoint_tracks_offers_deals_addons_and_instalment_payments(
    client: AsyncClient, db
):
    buyer = await _register(client, "p15_cb@test.com", club_name="P15 Commit Buyer")
    seller = await _register(client, "p15_cs@test.com", club_name="P15 Commit Seller")
    await _give_budget(db)

    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    p_offer = (await client.post("/players", json={"name": "Reserved Offer Guy", "position": "MID"}, headers=_auth_headers(seller))).json()

    # Open offer reserving 3M
    r_offer = await client.post(
        "/offers",
        json={"player_id": p_offer["id"], "to_club_id": seller_club_id, "fee_amount": 3_000_000},
        headers=_auth_headers(buyer),
    )
    assert r_offer.status_code == 201, r_offer.text

    # Accepted offer with 10M fee in two 5M instalments + 1M add-on -> 11M committed
    due1 = (date.today() + timedelta(days=30)).isoformat()
    due2 = (date.today() + timedelta(days=180)).isoformat()
    deal = await _create_deal_via_offer(
        client,
        buyer,
        seller,
        db,
        fee=10_000_000,
        instalments=[{"due_date": due1, "amount": 5_000_000}, {"due_date": due2, "amount": 5_000_000}],
        clauses=[{"clause_type": "APPEARANCES", "trigger_description": "20 appearances", "amount": 1_000_000}],
    )

    c1 = (await client.get("/clubs/me/commitments", headers=_auth_headers(buyer))).json()
    assert Decimal(str(c1["total_transfer_reserved"])) == Decimal("3000000")
    assert Decimal(str(c1["total_transfer_committed"])) == Decimal("11000000")
    by_kind = {item["kind"]: item for item in c1["items"]}
    assert Decimal(str(by_kind["offer"]["transfer_amount"])) == Decimal("3000000")
    assert Decimal(str(by_kind["deal"]["transfer_amount"])) == Decimal("11000000")

    # Complete the deal via staff -> add-on hold released; 10M stays committed across 2 unpaid instalments
    await _make_superuser(db)
    r_comp = await client.post(f"/deals/{deal['id']}/staff/complete", headers=_auth_headers(buyer))
    assert r_comp.status_code == 200, r_comp.text
    completed = r_comp.json()
    inst1_id = completed["instalments"][0]["id"]
    clause_id = completed["clauses"][0]["id"]

    c2 = (await client.get("/clubs/me/commitments", headers=_auth_headers(buyer))).json()
    assert Decimal(str(c2["total_transfer_committed"])) == Decimal("10000000")
    deal_item = next(i for i in c2["items"] if i["kind"] == "deal")
    assert Decimal(str(deal_item["transfer_amount"])) == Decimal("10000000")
    assert "instalments" in deal_item["releases_when"].lower()

    # Mark first instalment paid -> committed drops to 5M; update clause PENDING -> TRIGGERED -> PAID
    r_paid = await client.patch(f"/deals/{deal['id']}/instalments/{inst1_id}/paid", headers=_auth_headers(buyer))
    assert r_paid.status_code == 200, r_paid.text
    c3 = (await client.get("/clubs/me/commitments", headers=_auth_headers(buyer))).json()
    assert Decimal(str(c3["total_transfer_committed"])) == Decimal("5000000")

    r_trig = await client.patch(
        f"/deals/{deal['id']}/clauses/{clause_id}/status",
        json={"status": "TRIGGERED"},
        headers=_auth_headers(buyer),
    )
    assert r_trig.status_code == 200, r_trig.text
    assert r_trig.json()["status"] == "TRIGGERED"

    r_cpaid = await client.patch(
        f"/deals/{deal['id']}/clauses/{clause_id}/status",
        json={"status": "PAID"},
        headers=_auth_headers(buyer),
    )
    assert r_cpaid.status_code == 200, r_cpaid.text
    assert r_cpaid.json()["status"] == "PAID"
