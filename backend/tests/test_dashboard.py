"""B2 — Dashboard aggregate endpoint tests."""

import uuid

import pytest
import pytest_asyncio
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register
from tests.test_approvals import _make_target, _offer, _set_threshold
from tests.test_capabilities import _create_staff, _give_budget


@pytest_asyncio.fixture
async def buyer(client: AsyncClient) -> dict:
    return await _register(client, "dash_buyer@test.com", club_name="Dashboard Buyer FC")


@pytest_asyncio.fixture
async def seller(client: AsyncClient) -> dict:
    return await _register(client, "dash_seller@test.com", club_name="Dashboard Seller FC")


async def _create_player_for_seller(client: AsyncClient, seller_headers: dict) -> dict:
    resp = await client.post("/players", json={"name": "Dashboard Player", "position": "FWD"}, headers=seller_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_club_id(client: AsyncClient, headers: dict) -> str:
    resp = await client.get("/clubs/me", headers=headers)
    return resp.json()["id"]


async def _set_deal(db, deal_id: str, **fields) -> None:
    from sqlalchemy import select

    from app.deals.models import Deal

    result = await db.execute(select(Deal).where(Deal.id == uuid.UUID(deal_id)))
    deal = result.scalar_one()
    for key, value in fields.items():
        setattr(deal, key, value)
    await db.commit()


@pytest.mark.asyncio
async def test_dashboard_requires_auth(client: AsyncClient):
    resp = await client.get("/clubs/me/dashboard")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_dashboard_empty_for_fresh_club(client: AsyncClient, buyer: dict):
    resp = await client.get("/clubs/me/dashboard", headers=_auth_headers(buyer))
    assert resp.status_code == 200
    assert resp.json()["waiting_on_you"] == []


@pytest.mark.asyncio
async def test_dashboard_shows_offer_only_to_recipient(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player_for_seller(client, sel_headers)
    seller_club_id = await _get_club_id(client, sel_headers)

    resp = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=buy_headers,
    )
    assert resp.status_code == 201, resp.text
    offer_id = resp.json()["id"]

    seller_dash = await client.get("/clubs/me/dashboard", headers=sel_headers)
    items = seller_dash.json()["waiting_on_you"]
    assert [i for i in items if i["kind"] == "offer" and i["id"] == offer_id]

    # The buyer just sent it themselves — it's the seller's move, not theirs.
    buyer_dash = await client.get("/clubs/me/dashboard", headers=buy_headers)
    assert buyer_dash.json()["waiting_on_you"] == []


@pytest.mark.asyncio
async def test_dashboard_shows_confirmed_deal_to_both_parties(client: AsyncClient, buyer: dict, seller: dict, db):
    from app.deals.models import DealStage

    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player_for_seller(client, sel_headers)
    seller_club_id = await _get_club_id(client, sel_headers)

    offer_resp = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=buy_headers,
    )
    offer_id = offer_resp.json()["id"]
    deal_resp = await client.post(f"/offers/{offer_id}/accept", headers=sel_headers)
    assert deal_resp.status_code == 200, deal_resp.text
    deal_id = deal_resp.json()["id"]

    await _set_deal(db, deal_id, stage=DealStage.CONFIRMED)

    for headers in (buy_headers, sel_headers):
        dash = await client.get("/clubs/me/dashboard", headers=headers)
        items = dash.json()["waiting_on_you"]
        match = [i for i in items if i["kind"] == "deal" and i["id"] == deal_id]
        assert match, dash.json()
        assert match[0]["reason"] == "Complete the transfer"


@pytest.mark.asyncio
async def test_dashboard_shows_pending_approval_to_owner(client: AsyncClient, db, buyer: dict, seller: dict):
    await _give_budget(db)
    await _set_threshold(client, buyer, 5_000_000)
    target = await _make_target(client, seller)
    manager = await _create_staff(client, db, _auth_headers(buyer), "dash_mgr@test.com", "MANAGER")

    resp = await _offer(client, manager, target, 6_000_000)
    assert resp.status_code == 202, resp.text
    approval_id = resp.json()["approval_id"]

    dash = await client.get("/clubs/me/dashboard", headers=_auth_headers(buyer))
    items = dash.json()["waiting_on_you"]
    assert [i for i in items if i["kind"] == "approval" and i["id"] == approval_id]

    # The manager who asked can't approve it: it waits on the owner, not on
    # them, so it isn't on their list (or their badge, Lite and digest).
    mine = (await client.get("/clubs/me/dashboard", headers=_auth_headers(manager))).json()["waiting_on_you"]
    assert not [i for i in mine if i["kind"] == "approval"]
    # They still see it on the approvals page.
    own = await client.get("/clubs/me/approvals", headers=_auth_headers(manager))
    assert own.status_code == 200 and [a for a in own.json() if a["id"] == approval_id]


@pytest.mark.asyncio
async def test_dashboard_items_carry_their_deadline(client: AsyncClient, buyer: dict, seller: dict, db):
    """Urgency is half of "waiting on you". Without a deadline on the item, a
    consumer showing a countdown would have to re-fetch every entity — which is
    the per-row fetching this aggregate exists to avoid."""
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player_for_seller(client, sel_headers)
    seller_club_id = await _get_club_id(client, sel_headers)

    created = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=buy_headers,
    )
    assert created.status_code == 201, created.text

    items = (await client.get("/clubs/me/dashboard", headers=sel_headers)).json()["waiting_on_you"]
    offer_item = next(i for i in items if i["kind"] == "offer")
    assert offer_item["deadline"] is not None
    # and it must be the offer's own expiry, not an arbitrary timestamp
    assert offer_item["deadline"][:10] == created.json()["expires_at"][:10]
