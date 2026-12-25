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


# ── One row per player (app refresh 5.1) ──────────────────────────────────────


def test_rows_waiting_counts_offers_for_one_of_our_players_once():
    from app.dashboard.service import rows_waiting

    rice, saka = uuid.uuid4(), uuid.uuid4()
    assert rows_waiting([]) == 0
    assert rows_waiting([("offer", "SELLING", rice)] * 3 + [("offer", "SELLING", saka)]) == 2
    # Our own bids, enquiries, deals and approvals are one each, whoever they're for.
    assert rows_waiting([("offer", "BUYING", rice), ("offer", "BUYING", rice), ("enquiry", "SELLING", rice),
                         ("deal", "SELLING", rice), ("offer", "SELLING", rice), ("approval", None, None)]) == 6
    # Without a player there's nothing to group by.
    assert rows_waiting([("offer", "SELLING", None)] * 2) == 2


@pytest.mark.asyncio
async def test_every_count_agrees_and_offers_say_loan_and_hidden(client: AsyncClient, buyer: dict, seller: dict, db):
    from sqlalchemy import select

    from app.auth.models import User
    from app.notifications import push
    from app.offers.models import Offer

    other = await _register(client, "dash_other@test.com", club_name="Dash Other")
    await _give_budget(db)
    sel = _auth_headers(seller)
    player = await _create_player_for_seller(client, sel)
    body = {"player_id": player["id"], "to_club_id": await _get_club_id(client, sel), "fee_amount": 5_000_000}
    ids = []
    for who in (buyer, other):
        r = await client.post("/offers", json=body, headers=_auth_headers(who))
        assert r.status_code == 201, r.text
        ids.append(uuid.UUID(r.json()["id"]))
    from app.deals.models import DealType

    first = await db.get(Offer, ids[0])
    first.is_anonymous, first.deal_type = True, DealType.LOAN
    await db.commit()

    items = {i["id"]: i for i in (await client.get("/clubs/me/dashboard", headers=sel)).json()["waiting_on_you"]}
    assert (items[str(ids[0])]["is_loan"], items[str(ids[0])]["club_hidden"]) == (True, True)
    assert (items[str(ids[1])]["is_loan"], items[str(ids[1])]["club_hidden"]) == (False, False)
    # The server's list stays whole (Lite and the emails use it); the counts are of rows.
    assert len(items) == 2
    assert (await client.get("/board", headers=sel)).json()["counts"]["your_move_items"] == 1
    user_id = (await db.execute(select(User.id).where(User.email == "dash_seller@test.com"))).scalar_one()
    push._badge_cache.clear()
    assert await push._badge_count(db, user_id) == 1


@pytest.mark.asyncio
async def test_a_deal_carries_the_day_it_collapses(client: AsyncClient, buyer: dict, seller: dict, db):
    from datetime import datetime, timedelta, timezone

    from app.deals.models import DealStage

    await _give_budget(db)
    sel = _auth_headers(seller)
    player = await _create_player_for_seller(client, sel)
    offer = await client.post("/offers", json={"player_id": player["id"], "to_club_id": await _get_club_id(client, sel),
                                               "fee_amount": 5_000_000}, headers=_auth_headers(buyer))
    deal_id = (await client.post(f"/offers/{offer.json()['id']}/accept", headers=sel)).json()["id"]
    due = datetime.now(timezone.utc) + timedelta(hours=9)
    await _set_deal(db, deal_id, stage=DealStage.CONFIRMED, expires_at=due)
    item, = (await client.get("/clubs/me/dashboard", headers=sel)).json()["waiting_on_you"]
    assert item["kind"] == "deal" and item["deadline"].startswith(due.strftime("%Y-%m-%dT%H:%M"))
    await _set_deal(db, deal_id, expires_at=None)
    item, = (await client.get("/clubs/me/dashboard", headers=sel)).json()["waiting_on_you"]
    assert item["deadline"] is None
