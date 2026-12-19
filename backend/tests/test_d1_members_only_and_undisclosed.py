"""Regression tests for D1:
- /sales, /sales/{id}, /sales/{id}/order-book, /transfers, /transfers/analytics require auth (401 signed out)
- PATCH /deals/{id}/fee-visibility lets writing club parties (or staff) toggle fee_undisclosed
- Undisclosed deals hide agreed_fee on /transfers and exclude their fee from /transfers/analytics
  totals, averages, and top-transfer leaderboards while participants still see the fee in /deals/{id}.
"""

from decimal import Decimal

import pytest
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget
from tests.test_deals import _create_deal_via_offer, _make_superuser

pytestmark = pytest.mark.asyncio


async def test_sales_and_transfers_endpoints_are_members_only(client: AsyncClient, db):
    seller = await _register(client, "d1_auth_s@test.com", club_name="D1 Auth Seller")
    s_h = _auth_headers(seller)
    player = (await client.post("/players", json={"name": "D1 Listed", "position": "MID"}, headers=s_h)).json()
    sale = (await client.post("/sales", json={"player_id": player["id"], "sale_type": "OPEN_TO_OFFERS"}, headers=s_h)).json()

    # Signed-out callers are refused with 401
    assert (await client.get("/sales")).status_code == 401
    assert (await client.get(f"/sales/{sale['id']}")).status_code == 401
    assert (await client.get(f"/sales/{sale['id']}/order-book")).status_code == 401
    assert (await client.get("/transfers")).status_code == 401
    assert (await client.get("/transfers/analytics")).status_code == 401

    # Authenticated members succeed
    assert (await client.get("/sales", headers=s_h)).status_code == 200
    assert (await client.get(f"/sales/{sale['id']}", headers=s_h)).status_code == 200
    assert (await client.get(f"/sales/{sale['id']}/order-book", headers=s_h)).status_code == 200
    assert (await client.get("/transfers", headers=s_h)).status_code == 200
    assert (await client.get("/transfers/analytics", headers=s_h)).status_code == 200


async def test_undisclosed_fee_toggle_masks_feed_and_excludes_from_analytics(client: AsyncClient, db):
    buyer = await _register(client, "d1_b@test.com", club_name="D1 Buyer FC")
    seller = await _register(client, "d1_s@test.com", club_name="D1 Seller FC")
    outsider = await _register(client, "d1_o@test.com", club_name="D1 Outsider FC")
    await _give_budget(db)

    readonly_buyer = await _create_staff(client, db, _auth_headers(buyer), "d1_ro@test.com", "READONLY")

    deal_public = await _create_deal_via_offer(client, buyer, seller, db, fee=10_000_000)
    deal_secret = await _create_deal_via_offer(client, buyer, seller, db, fee=40_000_000)

    # Outsider and READONLY cannot toggle fee visibility
    assert (await client.patch(
        f"/deals/{deal_secret['id']}/fee-visibility",
        json={"fee_undisclosed": True},
        headers=_auth_headers(outsider),
    )).status_code == 403
    assert (await client.patch(
        f"/deals/{deal_secret['id']}/fee-visibility",
        json={"fee_undisclosed": True},
        headers=_auth_headers(readonly_buyer),
    )).status_code == 403

    # Buyer with DEAL_WRITE marks the 40M deal undisclosed
    r_hide = await client.patch(
        f"/deals/{deal_secret['id']}/fee-visibility",
        json={"fee_undisclosed": True},
        headers=_auth_headers(buyer),
    )
    assert r_hide.status_code == 200, r_hide.text
    assert r_hide.json()["fee_undisclosed"] is True
    # Participants still see the real fee inside the deal room
    assert Decimal(str(r_hide.json()["agreed_fee"])) == Decimal("40000000")

    # Complete both deals via staff
    await _make_superuser(db)
    assert (await client.post(f"/deals/{deal_public['id']}/staff/complete", headers=_auth_headers(buyer))).status_code == 200
    assert (await client.post(f"/deals/{deal_secret['id']}/staff/complete", headers=_auth_headers(buyer))).status_code == 200

    # Outsider sees both on /transfers, but the 40M deal's fee is masked (null + fee_undisclosed=True)
    feed = (await client.get("/transfers", headers=_auth_headers(outsider))).json()["items"]
    by_id = {t["id"]: t for t in feed}
    assert by_id[deal_secret["id"]]["fee_undisclosed"] is True
    assert by_id[deal_secret["id"]]["agreed_fee"] is None
    assert by_id[deal_public["id"]]["fee_undisclosed"] is False
    assert Decimal(str(by_id[deal_public["id"]]["agreed_fee"])) == Decimal("10000000")

    # Analytics counts both deals in volume (2), but total_spend/avg_fee/highest/top exclude the 40M undisclosed fee!
    analytics = (await client.get("/transfers/analytics", headers=_auth_headers(outsider))).json()
    comp = analytics["completed"]
    assert comp["total_count"] == 2
    assert Decimal(str(comp["total_spend"])) == Decimal("10000000")
    assert Decimal(str(comp["avg_fee"])) == Decimal("10000000")
    assert comp["highest_fee_deal"]["id"] == deal_public["id"]
    assert [t["id"] for t in comp["top_transfers"]] == [deal_public["id"]]
    # P4.2: real deal_type breakdown & filter replace retired Auction/Offer split
    assert comp["by_deal_type"].get("PERMANENT") == 2
    assert by_id[deal_public["id"]]["deal_type"] == "PERMANENT"
    perm_feed = (await client.get("/transfers", params={"deal_type": "PERMANENT"}, headers=_auth_headers(outsider))).json()
    loan_feed = (await client.get("/transfers", params={"deal_type": "LOAN"}, headers=_auth_headers(outsider))).json()
    assert perm_feed["total"] == 2
    assert loan_feed["total"] == 0
