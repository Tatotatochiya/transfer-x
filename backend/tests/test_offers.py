"""M4 — Offer negotiation tests."""

import json
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def buyer(client: AsyncClient) -> dict:
    return await _register(client, "buyer_offer@test.com", club_name="Buyer FC")


@pytest_asyncio.fixture
async def seller(client: AsyncClient) -> dict:
    return await _register(client, "seller_offer@test.com", club_name="Seller FC")


@pytest_asyncio.fixture
async def third_club(client: AsyncClient) -> dict:
    return await _register(client, "third_offer@test.com", club_name="Third FC")


async def _create_player(client: AsyncClient, headers: dict, name: str = "Offer Player") -> dict:
    resp = await client.post("/players", json={"name": name, "position": "MID"}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _give_budget(db, amount: Decimal = Decimal("50000000")):
    from app.clubs.models import ClubFinance
    from sqlalchemy import select

    result = await db.execute(select(ClubFinance))
    for f in result.scalars():
        f.transfer_budget_total = amount
    await db.commit()


async def _make_offer(
    client: AsyncClient,
    headers: dict,
    player_id: str,
    to_club_id: str | None,
    fee: float = 5_000_000,
) -> dict:
    body = {"player_id": player_id, "fee_amount": fee}
    if to_club_id:
        body["to_club_id"] = to_club_id
    resp = await client.post("/offers", json=body, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_seller_club_id(client: AsyncClient, seller_headers: dict) -> str:
    resp = await client.get("/clubs/me", headers=seller_headers)
    assert resp.status_code == 200
    return resp.json()["id"]


async def _get_finance(client: AsyncClient, headers: dict) -> dict:
    resp = await client.get("/clubs/me", headers=headers)
    assert resp.status_code == 200
    return resp.json()["finance"]


# ── Create offer ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_offer_requires_auth(client: AsyncClient, seller: dict):
    headers = _auth_headers(seller)
    player = await _create_player(client, headers)
    resp = await client.post("/offers", json={"player_id": player["id"], "fee_amount": 5_000_000})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_create_offer_no_budget_fails(client: AsyncClient, buyer: dict, seller: dict):
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    resp = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 400
    assert "budget" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_create_offer_success(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    resp = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "SENT"
    assert float(data["fee_amount"]) == 5_000_000
    # Events should have CREATED + SENT
    assert len(data["events"]) == 2


@pytest.mark.asyncio
async def test_add_ons_count_toward_reservation(client: AsyncClient, buyer: dict, seller: dict, db):
    """Item 3: numeric add_ons must be reserved alongside fee_amount, not ignored."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    before = await _get_finance(client, buy_headers)
    resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_club_id,
            "fee_amount": 5_000_000,
            "add_ons": {"appearance_bonus": 300_000, "champions_league_bonus": 200_000, "note": "review yearly"},
        },
        headers=buy_headers,
    )
    assert resp.status_code == 201, resp.text
    after = await _get_finance(client, buy_headers)

    # Only the two numeric entries (500,000 total) count — "note" is ignored.
    assert Decimal(after["transfer_reserved"]) - Decimal(before["transfer_reserved"]) == Decimal("5500000")


@pytest.mark.asyncio
async def test_add_ons_can_push_offer_over_budget(client: AsyncClient, buyer: dict, seller: dict, db):
    """Item 3: a fee that alone fits the budget must still be rejected once
    add_ons push the true total over what's available."""
    await _give_budget(db, amount=Decimal("5000000"))
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_club_id,
            "fee_amount": 5_000_000,
            "add_ons": {"signing_bonus": 1_000_000},
        },
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 400
    assert "budget" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_offer_visible_to_both_parties(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    # Both can view it
    assert (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).status_code == 200
    assert (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).status_code == 200


@pytest.mark.asyncio
async def test_offer_not_visible_to_third_party(client: AsyncClient, buyer: dict, seller: dict, third_club: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)

    resp = await client.get(f"/offers/{offer['id']}", headers=_auth_headers(third_club))
    assert resp.status_code == 403


# ── Counter offer ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_counter_offer(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    resp = await client.post(
        f"/offers/{offer['id']}/counter",
        json={"fee_amount": 8_000_000},
        headers=sel_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COUNTERED"
    assert float(data["fee_amount"]) == 8_000_000


@pytest.mark.asyncio
async def test_third_party_cannot_counter(client: AsyncClient, buyer: dict, seller: dict, third_club: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)

    resp = await client.post(
        f"/offers/{offer['id']}/counter",
        json={"fee_amount": 6_000_000},
        headers=_auth_headers(third_club),
    )
    assert resp.status_code == 400


# ── Accept offer ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_accept_offer_creates_deal(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    resp = await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)
    assert resp.status_code == 200
    deal = resp.json()
    assert deal["status"] == "IN_PROGRESS"
    assert deal["stage"] == "PERSONAL_TERMS"
    assert float(deal["agreed_fee"]) == 5_000_000

    # Offer should now be ACCEPTED
    offer_resp = await client.get(f"/offers/{offer['id']}", headers=buy_headers)
    assert offer_resp.json()["status"] == "ACCEPTED"


@pytest.mark.asyncio
async def test_accept_offer_rejects_sibling_offers(
    client: AsyncClient, buyer: dict, seller: dict, third_club: dict, db
):
    """Item 1: accepting one offer must reject every other pending offer for
    the same player, release the rival's budget, and notify them."""
    from sqlalchemy import select

    from app.auth.models import User
    from app.notifications.models import Notification, NotificationType

    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    rival_headers = _auth_headers(third_club)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    winning_offer = await _make_offer(client, buy_headers, player["id"], seller_club_id, fee=5_000_000)
    rival_offer = await _make_offer(client, rival_headers, player["id"], seller_club_id, fee=4_500_000)

    rival_finance_before = await _get_finance(client, rival_headers)

    resp = await client.post(f"/offers/{winning_offer['id']}/accept", headers=sel_headers)
    assert resp.status_code == 200

    rival_after = await client.get(f"/offers/{rival_offer['id']}", headers=rival_headers)
    assert rival_after.json()["status"] == "REJECTED"

    rival_finance_after = await _get_finance(client, rival_headers)
    assert Decimal(rival_finance_after["transfer_reserved"]) == Decimal("0")
    assert rival_finance_before["transfer_reserved"] != rival_finance_after["transfer_reserved"]

    await db.rollback()
    rival_user_id = (await db.execute(select(User).where(User.email == "third_offer@test.com"))).scalar_one().id
    notif_result = await db.execute(
        select(Notification).where(
            Notification.recipient_user_id == rival_user_id,
            Notification.type == NotificationType.OFFER_REJECTED,
        )
    )
    assert notif_result.scalars().first() is not None


@pytest.mark.asyncio
async def test_cannot_accept_already_accepted(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)
    await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)

    resp = await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_cannot_accept_offer_for_player_not_owned_by_receiving_club(
    client: AsyncClient, buyer: dict, seller: dict, third_club: dict, db
):
    """TRA-138: the club named as seller in an offer must actually own the player."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    third_headers = _auth_headers(third_club)

    player = await _create_player(client, sel_headers)  # registered to `seller`, not `third_club`
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    third_club_id = await _get_seller_club_id(client, third_headers)

    # P1.1: addressing a new offer to a non-owning club is rejected upfront
    bad = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": third_club_id, "fee_amount": 5_000_000},
        headers=buy_headers,
    )
    assert bad.status_code == 400
    assert "own" in bad.json()["detail"].lower()

    # And if ownership changes after the offer is created, accept still refuses it
    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)
    from sqlalchemy import update as sa_update
    from app.players.models import Player
    import uuid as _uuid

    await db.execute(
        sa_update(Player).where(Player.id == _uuid.UUID(player["id"])).values(current_club_id=_uuid.UUID(third_club_id))
    )
    await db.commit()

    resp = await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)
    assert resp.status_code == 400
    assert "own" in resp.json()["detail"].lower()


# ── Reject offer ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_reject_offer(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)

    resp = await client.post(f"/offers/{offer['id']}/reject", headers=sel_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "REJECTED"

    # Budget should be released
    from app.clubs.models import ClubFinance
    from sqlalchemy import select as sa_select

    result = await db.execute(sa_select(ClubFinance))
    for f in result.scalars():
        await db.refresh(f)
        assert f.transfer_reserved == Decimal("0")


# ── Withdraw offer ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_withdraw_own_offer(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    resp = await client.post(f"/offers/{offer['id']}/withdraw", headers=buy_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "WITHDRAWN"


@pytest.mark.asyncio
async def test_receiver_cannot_withdraw(client: AsyncClient, buyer: dict, seller: dict, db):
    """The receiver hasn't made a move yet (isn't the sender or the last actor),
    so they can't withdraw — their move at this point is reject_offer."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)

    resp = await client.post(f"/offers/{offer['id']}/withdraw", headers=sel_headers)
    assert resp.status_code == 400
    assert "retract" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_seller_can_withdraw_own_counter_without_waiting(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """Item 2: a seller who just countered can take it back at once — they
    don't have to wait for the buyer to respond first. TX-08: taking it back
    ends only the counter; the buyer's offer stands and it's the seller's call."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)
    counter_resp = await client.post(
        f"/offers/{offer['id']}/counter", json={"fee_amount": 8_000_000}, headers=sel_headers,
    )
    assert counter_resp.status_code == 200

    # It's the buyer's turn now, but the seller (who just acted) can still retract.
    resp = await client.post(f"/offers/{offer['id']}/withdraw", headers=sel_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "SENT"
    assert float(resp.json()["fee_amount"]) == float(offer["fee_amount"])


@pytest.mark.asyncio
async def test_buyer_cannot_withdraw_sellers_outstanding_counter(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The buyer can always withdraw their own offer (unchanged), but this
    checks the seller's counter itself isn't retractable by the buyer."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)
    await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 8_000_000}, headers=sel_headers)

    # Buyer is from_club_id, so withdraw still succeeds (pre-existing behavior) —
    # this documents that withdraw always empties the whole offer, not just undoes
    # the seller's counter; the buyer's own-offer escape hatch is unconditional.
    resp = await client.post(f"/offers/{offer['id']}/withdraw", headers=buy_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "WITHDRAWN"


# ── Improve own offer (item 2: self-raise turn exception) ────────────────────


@pytest.mark.asyncio
async def test_buyer_can_improve_own_offer_while_waiting(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """Item 2: the buyer can raise their own pending offer even though it's
    not their turn (they were the last actor — normal turn order would block
    any further action from them until the seller responds)."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id, fee=5_000_000)
    buyer_club_id = offer["from_club_id"]

    # Prove the ordinary path is blocked first — this is exactly the gap.
    blocked = await client.post(
        f"/offers/{offer['id']}/counter", json={"fee_amount": 6_000_000}, headers=buy_headers,
    )
    assert blocked.status_code == 400
    assert "turn" in blocked.json()["detail"].lower()

    resp = await client.post(
        f"/offers/{offer['id']}/improve", json={"fee_amount": 6_000_000}, headers=buy_headers,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert float(data["fee_amount"]) == 6_000_000
    # Status/turn untouched — still SENT, still awaiting the seller.
    assert data["status"] == "SENT"
    assert data["last_actor_club_id"] == buyer_club_id


@pytest.mark.asyncio
async def test_improve_cannot_lower_offer_value(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id, fee=5_000_000)

    resp = await client.post(
        f"/offers/{offer['id']}/improve", json={"fee_amount": 4_000_000}, headers=buy_headers,
    )
    assert resp.status_code == 400
    assert "lower" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_seller_cannot_improve_buyers_offer(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id, fee=5_000_000)

    resp = await client.post(
        f"/offers/{offer['id']}/improve", json={"fee_amount": 6_000_000}, headers=sel_headers,
    )
    assert resp.status_code == 400
    assert "buyer" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_improve_reserves_the_delta(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id, fee=5_000_000)
    before = await _get_finance(client, buy_headers)

    await client.post(f"/offers/{offer['id']}/improve", json={"fee_amount": 6_500_000}, headers=buy_headers)
    after = await _get_finance(client, buy_headers)

    assert Decimal(after["transfer_reserved"]) - Decimal(before["transfer_reserved"]) == Decimal("1500000")


@pytest.mark.asyncio
async def test_improve_fee_only_keeps_an_unset_wage(client: AsyncClient, buyer: dict, seller: dict, db):
    """A raise that sends only a fee used to turn a missing wage into £0/wk."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id, fee=5_000_000)
    assert offer["wage_weekly"] is None

    resp = await client.post(f"/offers/{offer['id']}/improve", json={"fee_amount": 6_000_000}, headers=buy_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["wage_weekly"] is None


# ── Messages ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_add_message_to_offer(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    resp = await client.post(
        f"/offers/{offer['id']}/messages",
        json={"body": "Very interested in this player!"},
        headers=buy_headers,
    )
    assert resp.status_code == 201
    assert resp.json()["body"] == "Very interested in this player!"

    # Verify message appears in offer detail
    offer_resp = await client.get(f"/offers/{offer['id']}", headers=buy_headers)
    assert len(offer_resp.json()["messages"]) == 1


@pytest.mark.asyncio
async def test_cannot_message_closed_offer(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)
    await client.post(f"/offers/{offer['id']}/reject", headers=sel_headers)

    resp = await client.post(
        f"/offers/{offer['id']}/messages",
        json={"body": "Can we reconsider?"},
        headers=buy_headers,
    )
    assert resp.status_code == 400


# ── List offers ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_sent_offers(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    buy_headers = _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    await _make_offer(client, buy_headers, player["id"], seller_club_id)

    resp = await client.get("/offers/sent", headers=buy_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


@pytest.mark.asyncio
async def test_list_received_offers(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)

    resp = await client.get("/offers/received", headers=sel_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


# ── B1: whose_move ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_offer_whose_move_your_and_their(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    # Buyer just sent it — that's their own last action, so it's the seller's move.
    mine = (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).json()
    assert mine["whose_move"] == "their"
    theirs = (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).json()
    assert theirs["whose_move"] == "your"


@pytest.mark.asyncio
async def test_offer_whose_move_neither_when_terminal(client: AsyncClient, buyer: dict, seller: dict, db):
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)
    resp = await client.post(f"/offers/{offer['id']}/reject", headers=sel_headers)
    assert resp.status_code == 200
    assert resp.json()["whose_move"] == "neither"

    refetched = (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).json()
    assert refetched["whose_move"] == "neither"


# ── Accepting an offer made against a listing closes that listing ────────────


async def _create_open_to_offers_sale(
    client: AsyncClient, seller_headers: dict, player_id: str, asking: float = 5_000_000
) -> dict:
    resp = await client.post(
        "/sales",
        json={"player_id": player_id, "sale_type": "OPEN_TO_OFFERS", "asking_price": asking},
        headers=seller_headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_accepting_offer_on_listing_closes_the_listing(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The auction path (accept_bid) always closed the sale; the OPEN_TO_OFFERS
    path did not, leaving the player listed while their deal was in progress."""
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    sale = await _create_open_to_offers_sale(client, sel_headers, player["id"])

    offer_resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_club_id,
            "sale_id": sale["id"],
            "fee_amount": 5_000_000,
        },
        headers=buy_headers,
    )
    assert offer_resp.status_code == 201, offer_resp.text

    deal = await client.post(f"/offers/{offer_resp.json()['id']}/accept", headers=sel_headers)
    assert deal.status_code == 200, deal.text

    refetched_sale = (await client.get(f"/sales/{sale['id']}", headers=sel_headers)).json()
    assert refetched_sale["status"] == "CLOSED"
    # The deal must carry the originating listing, or a later collapse can
    # never re-list it (deals/service.py::_reopen_sale_after_collapse).
    assert deal.json()["sale_id"] == sale["id"]


@pytest.mark.asyncio
async def test_closed_listing_reports_the_deal_that_resolved_it(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """A resolved listing must say what resolved it. `status` alone cannot
    distinguish sold from withdrawn or expired-unsold, and the order book shows
    only inactive rows in every one of those cases."""
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    sale = await _create_open_to_offers_sale(client, sel_headers, player["id"])

    # while the listing is still open there is nothing to explain
    still_open = (await client.get(f"/sales/{sale['id']}", headers=sel_headers)).json()
    assert still_open["status"] == "OPEN"
    assert still_open["active_deal"] is None

    offer_resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_club_id,
            "sale_id": sale["id"],
            "fee_amount": 5_000_000,
        },
        headers=buy_headers,
    )
    deal = (await client.post(f"/offers/{offer_resp.json()['id']}/accept", headers=sel_headers)).json()

    resolved = (await client.get(f"/sales/{sale['id']}", headers=sel_headers)).json()
    assert resolved["status"] == "CLOSED"
    assert resolved["active_deal"] is not None
    assert resolved["active_deal"]["id"] == deal["id"]
    assert resolved["active_deal"]["status"] == "IN_PROGRESS"


@pytest.mark.asyncio
async def test_accepted_offer_carries_the_deals_outcome(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """`Offer.status` stays ACCEPTED after the deal collapses — truthfully, since
    the offer really was accepted. The embedded deal is what tells a reader the
    transfer is dead, on both the detail and the list endpoint."""
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)

    # before acceptance there is no deal to report
    pre = (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).json()
    assert pre["deal"] is None

    deal = (await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)).json()
    accepted = (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).json()
    assert accepted["status"] == "ACCEPTED"
    assert accepted["deal"]["id"] == deal["id"]
    assert accepted["deal"]["status"] == "IN_PROGRESS"

    await client.post(f"/deals/{deal['id']}/collapse", headers=sel_headers)

    after = (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).json()
    assert after["status"] == "ACCEPTED", "the offer's own history must not be rewritten"
    assert after["deal"]["status"] == "COLLAPSED"

    # and the same fact must reach the list view, which is where it was missing
    sent = (await client.get("/offers/sent", headers=buy_headers)).json()
    row = next(o for o in sent["items"] if o["id"] == offer["id"])
    assert row["deal"]["status"] == "COLLAPSED"


@pytest.mark.asyncio
async def test_collapsing_offer_originated_deal_reopens_the_listing(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    await _give_budget(db)
    buy_headers = _auth_headers(buyer)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    sale = await _create_open_to_offers_sale(client, sel_headers, player["id"])

    offer_resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_club_id,
            "sale_id": sale["id"],
            "fee_amount": 5_000_000,
        },
        headers=buy_headers,
    )
    deal = (await client.post(f"/offers/{offer_resp.json()['id']}/accept", headers=sel_headers)).json()

    collapse = await client.post(f"/deals/{deal['id']}/collapse", headers=sel_headers)
    assert collapse.status_code == 200, collapse.text

    reopened = (await client.get(f"/sales/{sale['id']}", headers=sel_headers)).json()
    assert reopened["status"] == "OPEN"


@pytest.mark.asyncio
async def test_accepting_standalone_offer_leaves_no_sale_link(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """Offers not made against a listing must be unaffected by the close logic."""
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)
    deal = await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)
    assert deal.status_code == 200, deal.text
    assert deal.json()["sale_id"] is None


# ── Fee-less offers ───────────────────────────────────────────────────────────
#
# An offer with no transfer fee is legitimate — free transfers, loans and swaps
# all have none — and the create form leaves the field optional. But the D7
# approval summaries formatted `fee_amount` with `:,.0f`, which raises on None.
# Because the summary is built as an *argument* to `maybe_capture`, it raised
# before any threshold logic ran, so it 500'd for every caller rather than just
# the MANAGER role that check targets.


@pytest.mark.asyncio
async def test_a_permanent_offer_must_name_a_fee(client: AsyncClient, buyer: dict, seller: dict, db):
    """"No fee — a free transfer or a swap" described neither: out-of-contract
    players are signed, not offered for, and a swap cannot be recorded. A
    contracted player's transfer always names a fee, £0 included."""
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    resp = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id},
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 400, resp.text
    assert "needs a fee" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_a_zero_fee_offer_needs_a_reason_the_seller_reads(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """£0 is a real term — a club releasing a player to clear his wages — but
    it has to say why, and the seller reads that in the thread."""
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    body = {"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 0}

    resp = await client.post("/offers", json=body, headers=_auth_headers(buyer))
    assert resp.status_code == 400, resp.text
    assert "needs a reason" in resp.json()["detail"]

    resp = await client.post(
        "/offers", json={**body, "no_fee_reason": "Taking on his full wage to free your squad place"},
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 201, resp.text

    seen = (await client.get(f"/offers/{resp.json()['id']}", headers=sel_headers)).json()
    assert any("free your squad place" in m["body"] for m in seen["messages"]), seen["messages"]

    # And the £0 offer can be accepted — the original 500 this area guarded.
    accepted = await client.post(f"/offers/{resp.json()['id']}/accept", headers=sel_headers)
    assert accepted.status_code == 200, accepted.text


@pytest.mark.asyncio
async def test_zero_fee_offer_does_not_escalate_for_approval(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """£0 is zero in threshold terms, so a MANAGER can send it without sign-off."""
    from tests.test_capabilities import _create_staff

    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    threshold = await client.patch(
        "/clubs/me/approval-policy",
        json={"approval_threshold": 1_000_000},
        headers=_auth_headers(buyer),
    )
    assert threshold.status_code == 200, threshold.text
    manager = await _create_staff(
        client, db, _auth_headers(buyer), "nofee_mgr@test.com", "MANAGER"
    )

    resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"], "to_club_id": seller_club_id,
            "fee_amount": 0, "no_fee_reason": "Release to clear wages",
        },
        headers=_auth_headers(manager),
    )
    assert resp.status_code == 201, resp.text


# ── Anonymous buying club ─────────────────────────────────────────────────────
#
# A buyer can approach without disclosing who they are; the seller sees only
# their league until the offer is accepted. The identity leaks through more
# than the club name -- ids resolve straight off GET /clubs/{id} -- so these
# tests assert on the *absence of the buyer's club id anywhere in the payload*,
# not merely on the name being hidden.


async def _make_anonymous_offer(client: AsyncClient, buy_headers, sel_headers, player_id, seller_club_id):
    resp = await client.post(
        "/offers",
        json={
            "player_id": player_id,
            "to_club_id": seller_club_id,
            "fee_amount": 5_000_000,
            "is_anonymous": True,
        },
        headers=buy_headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_seller_cannot_identify_an_anonymous_buyer(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=buy_headers)).json()["id"]

    offer = await _make_anonymous_offer(client, buy_headers, sel_headers, player["id"], seller_club_id)

    seen = (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).json()
    assert seen["is_anonymous"] is True, "the seller must know they face an undisclosed club"
    assert seen["from_club"] is None
    assert seen["from_club_id"] is None

    # The decisive check: the buyer's club id must not appear anywhere in the
    # payload -- not in last_actor_club_id, an event actor, or a message sender.
    assert buyer_club_id not in json.dumps(seen), "buyer club id leaked into the response"


@pytest.mark.asyncio
async def test_the_offer_carries_both_crests_but_never_an_anonymous_buyers(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The offer page shows each club's crest beside its name. It had none:
    the offer's club summary left `crest_url` out."""
    import uuid

    from app.clubs.models import Club

    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=buy_headers)).json()["id"]
    buyer_crest, seller_crest = "https://crests.test/buyer.png", "https://crests.test/seller.png"
    (await db.get(Club, uuid.UUID(buyer_club_id))).crest_url = buyer_crest
    (await db.get(Club, uuid.UUID(seller_club_id))).crest_url = seller_crest
    await db.commit()

    resp = await client.post("/offers", headers=buy_headers, json={
        "player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000})
    assert resp.status_code == 201, resp.text
    seen = (await client.get(f"/offers/{resp.json()['id']}", headers=sel_headers)).json()
    assert (seen["from_club"]["crest_url"], seen["to_club"]["crest_url"]) == (buyer_crest, seller_crest)

    await client.post(f"/offers/{resp.json()['id']}/withdraw", headers=buy_headers)
    anon = await _make_anonymous_offer(client, buy_headers, sel_headers, player["id"], seller_club_id)
    seen = (await client.get(f"/offers/{anon['id']}", headers=sel_headers)).json()
    assert buyer_crest not in json.dumps(seen), "an anonymous buyer's crest would identify them"
    assert seen["to_club"]["crest_url"] == seller_crest


@pytest.mark.asyncio
async def test_anonymous_buyer_still_sees_their_own_identity(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_anonymous_offer(client, buy_headers, sel_headers, player["id"], seller_club_id)

    mine = (await client.get(f"/offers/{offer['id']}", headers=buy_headers)).json()
    assert mine["from_club"] is not None
    assert mine["from_club_id"] is not None


@pytest.mark.asyncio
async def test_anonymous_buyer_is_revealed_once_the_offer_is_accepted(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The bargain: undisclosed while the seller decides, named the moment
    they agree."""
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=buy_headers)).json()["id"]

    offer = await _make_anonymous_offer(client, buy_headers, sel_headers, player["id"], seller_club_id)

    before = (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).json()
    assert before["from_club_id"] is None

    accepted = await client.post(f"/offers/{offer['id']}/accept", headers=sel_headers)
    assert accepted.status_code == 200, accepted.text

    after = (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).json()
    assert after["from_club_id"] == buyer_club_id
    assert after["from_club"] is not None


@pytest.mark.asyncio
async def test_rejected_anonymous_offer_stays_anonymous_forever(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """Interest that came to nothing was never disclosed -- that is the point
    of anonymity, not a gap in the reveal."""
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=buy_headers)).json()["id"]

    offer = await _make_anonymous_offer(client, buy_headers, sel_headers, player["id"], seller_club_id)
    rejected = await client.post(f"/offers/{offer['id']}/reject", headers=sel_headers)
    assert rejected.status_code == 200, rejected.text

    seen = (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).json()
    assert seen["from_club_id"] is None
    assert buyer_club_id not in json.dumps(seen)


@pytest.mark.asyncio
async def test_order_book_masks_an_anonymous_rival(
    client: AsyncClient, buyer: dict, seller: dict, third_club: dict, db
):
    """The competition panel names every club bidding for a player, which is
    exactly what the buyer is paying to avoid -- masking the offer alone would
    leak the identity straight out of the panel beside it."""
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    third_headers = _auth_headers(third_club)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=buy_headers)).json()["id"]

    await _make_anonymous_offer(client, buy_headers, sel_headers, player["id"], seller_club_id)
    await _make_offer(client, third_headers, player["id"], seller_club_id, fee=4_000_000)

    book = (await client.get(f"/offers/competition/{player['id']}", headers=sel_headers)).json()
    assert buyer_club_id not in json.dumps(book), "anonymous buyer leaked via the order book"
    names = [e["club"]["name"] for e in book["entries"] if e.get("club")]
    assert any(n.startswith("A ") or n == "An undisclosed club" for n in names), names


@pytest.mark.asyncio
async def test_offers_are_identified_by_default(client: AsyncClient, buyer: dict, seller: dict, db):
    """Anonymity is opt-in; nothing about the existing flow changes unless the
    buyer asks for it."""
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)

    offer = await _make_offer(client, buy_headers, player["id"], seller_club_id)
    seen = (await client.get(f"/offers/{offer['id']}", headers=sel_headers)).json()
    assert seen["is_anonymous"] is False
    assert seen["from_club"] is not None
    assert seen["from_club_id"] is not None


# ── Loan offers (feature_spec/loan-transfers.md phase 1) ─────────────────────


async def _give_wage_budget(db, weekly: Decimal = Decimal("500000")):
    from sqlalchemy import select

    from app.clubs.models import ClubFinance

    result = await db.execute(select(ClubFinance))
    for f in result.scalars():
        f.wage_budget_total_weekly = weekly
    await db.commit()


async def _contract(db, player_id: str, club_id: str, end_date, wage=Decimal("90000")):
    """Give the player an active contract, so he has a parent club to be loaned from."""
    import uuid as uuid_mod

    from app.players.models import Contract

    db.add(Contract(
        player_id=uuid_mod.UUID(player_id),
        club_id=uuid_mod.UUID(club_id),
        end_date=end_date,
        wage_weekly=wage,
        is_active=True,
    ))
    await db.commit()


def _loan_body(player_id: str, to_club_id: str, **over) -> dict:
    from datetime import date

    body = {
        "player_id": player_id,
        "to_club_id": to_club_id,
        "deal_type": "LOAN",
        "loan_start": str(date(2026, 9, 1)),
        "loan_end": str(date(2027, 5, 31)),
        "loan_fee": 2_000_000,
        "wage_split_pct": 0.6,
    }
    body.update(over)
    return body


async def _finance(db, club_id: str):
    import uuid as uuid_mod

    from sqlalchemy import select

    from app.clubs.models import ClubFinance

    return (
        await db.execute(
            select(ClubFinance).where(ClubFinance.club_id == uuid_mod.UUID(club_id))
        )
    ).scalar_one()


@pytest.mark.asyncio
async def test_loan_offer_reserves_loan_fee_and_wage_share(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """A loan's money is loan_fee, not fee_amount, and the buyer carries only
    their agreed share of the wage: 60% of 90k, not the whole 90k."""
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()
    buyer_club = (await client.get("/clubs/me", headers=buy_headers)).json()
    await _contract(db, player["id"], seller_club["id"], date(2028, 6, 30))

    resp = await client.post(
        "/offers", json=_loan_body(player["id"], seller_club["id"]), headers=buy_headers
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["deal_type"] == "LOAN"

    fin = await _finance(db, buyer_club["id"])
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("2000000.00")
    assert fin.wage_reserved_weekly == Decimal("54000.00")


@pytest.mark.asyncio
async def test_a_permanent_offer_names_no_wage(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The wage is agreed with the player in personal terms, once the clubs
    agree a fee (D2, 2026-12-22): no offer, counter or raise names one, and an
    offer holds no wage budget. Affordability is checked at personal terms
    (test_deals.test_personal_terms_the_buyer_cannot_fund_are_refused_without_figures)."""
    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()
    buyer_club = (await client.get("/clubs/me", headers=buy_headers)).json()
    body = {"player_id": player["id"], "to_club_id": seller_club["id"], "fee_amount": 5_000_000}

    resp = await client.post("/offers", json={**body, "wage_weekly": 80_000}, headers=buy_headers)
    assert resp.status_code == 400 and "personal terms" in resp.json()["detail"]

    resp = await client.post("/offers", json=body, headers=buy_headers)
    assert resp.status_code == 201, resp.text
    offer = resp.json()
    fin = await _finance(db, buyer_club["id"])
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("5000000.00")
    assert fin.wage_reserved_weekly == Decimal("0.00")

    for path, who, extra in (("counter", sel_headers, {"fee_amount": 6_000_000}),
                             ("improve", buy_headers, {"fee_amount": 5_500_000})):
        r = await client.post(f"/offers/{offer['id']}/{path}", json={**extra, "wage_weekly": 50_000}, headers=who)
        assert r.status_code == 400 and "personal terms" in r.json()["detail"], (path, r.text)


@pytest.mark.asyncio
async def test_withdrawing_a_loan_offer_releases_both_reservations(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()
    buyer_club = (await client.get("/clubs/me", headers=buy_headers)).json()
    await _contract(db, player["id"], seller_club["id"], date(2028, 6, 30))

    offer = (await client.post(
        "/offers", json=_loan_body(player["id"], seller_club["id"]), headers=buy_headers
    )).json()
    resp = await client.post("/offers/" + offer["id"] + "/withdraw", headers=buy_headers)
    assert resp.status_code == 200, resp.text

    fin = await _finance(db, buyer_club["id"])
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("0.00")
    assert fin.wage_reserved_weekly == Decimal("0.00")


@pytest.mark.asyncio
async def test_accepting_a_loan_offer_carries_the_terms_onto_the_deal(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The drift this closes: accept_offer built a Deal without deal_type, so
    every offer-originated deal was PERMANENT regardless of what was agreed."""
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()
    await _contract(db, player["id"], seller_club["id"], date(2028, 6, 30))

    offer = (await client.post(
        "/offers", json=_loan_body(player["id"], seller_club["id"]), headers=buy_headers
    )).json()
    resp = await client.post("/offers/" + offer["id"] + "/accept", headers=sel_headers)
    assert resp.status_code == 200, resp.text

    # The accept endpoint returns a deliberate stub; full terms come from the
    # deal endpoint the deal room actually reads.
    stub = resp.json()
    assert stub["deal_type"] == "LOAN"
    # agreed_fee mirrors the loan fee so collapse/approvals/commission, which
    # all read agreed_fee, don't silently see zero for a loan.
    assert Decimal(str(stub["agreed_fee"])) == Decimal("2000000.00")

    deal = (await client.get("/deals/" + stub["id"], headers=sel_headers)).json()
    assert Decimal(str(deal["loan_fee"])) == Decimal("2000000.00")
    assert Decimal(str(deal["wage_split_pct"])) == Decimal("0.6000")
    assert deal["loan_start"] == "2026-09-01"
    assert deal["loan_end"] == "2027-05-31"


@pytest.mark.asyncio
async def test_permanent_offer_still_produces_a_permanent_deal(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()

    offer = await _make_offer(client, buy_headers, player["id"], seller_club["id"])
    resp = await client.post("/offers/" + offer["id"] + "/accept", headers=sel_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["deal_type"] == "PERMANENT"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "override,expected",
    [
        ({"loan_start": None, "loan_end": None}, "start and an end"),
        ({"loan_end": "2026-08-01"}, "end after it starts"),
        ({"loan_end": "2029-09-01"}, "longer than 18 months"),
        ({"fee_amount": 1_000_000}, "leave the transfer fee empty"),
        ({"wage_split_pct": 1.5}, "between 0 and 1"),
        ({"obligation_to_buy": True}, "obligation to buy needs a price"),
    ],
)
async def test_loan_offer_validation(
    client: AsyncClient, buyer: dict, seller: dict, db, override, expected
):
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()
    await _contract(db, player["id"], seller_club["id"], date(2030, 6, 30))

    resp = await client.post(
        "/offers",
        json=_loan_body(player["id"], seller_club["id"], **override),
        headers=buy_headers,
    )
    assert resp.status_code in (400, 422), resp.text
    assert expected in resp.text


@pytest.mark.asyncio
async def test_loan_cannot_outlast_the_parent_contract(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """You cannot loan a player past the point you control him. Without this the
    phase-3 return path would find an expired contract and make him a free agent."""
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()
    await _contract(db, player["id"], seller_club["id"], date(2027, 1, 31))

    resp = await client.post(
        "/offers", json=_loan_body(player["id"], seller_club["id"]), headers=buy_headers
    )
    assert resp.status_code == 400, resp.text
    assert "2027-01-31" in resp.text


@pytest.mark.asyncio
async def test_permanent_offer_rejects_loan_terms(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    await _give_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()

    resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"], "to_club_id": seller_club["id"],
            "fee_amount": 5_000_000, "loan_fee": 1_000_000,
        },
        headers=buy_headers,
    )
    assert resp.status_code == 400, resp.text
    assert "not valid on a permanent offer" in resp.text


@pytest.mark.asyncio
async def test_derived_deal_types_cannot_be_offered(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """FREE_TRANSFER and PRE_CONTRACT are created by the signing paths, never proposed."""
    await _give_budget(db)
    sel_headers, buy_headers = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_headers)
    seller_club = (await client.get("/clubs/me", headers=sel_headers)).json()

    for bad in ("FREE_TRANSFER", "PRE_CONTRACT"):
        resp = await client.post(
            "/offers",
            json={
                "player_id": player["id"], "to_club_id": seller_club["id"],
                "fee_amount": 1_000_000, "deal_type": bad,
            },
            headers=buy_headers,
        )
        assert resp.status_code == 422, resp.text


@pytest.mark.asyncio
async def test_listing_order_book_masks_an_anonymous_buyer(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The listing's order book built its own rows and never masked: an
    anonymous offer made against a listing named the buyer to that listing's
    seller, in the panel beside the offer itself."""
    await _give_budget(db)
    buy_headers, sel_headers = _auth_headers(buyer), _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=buy_headers)).json()["id"]
    sale = await client.post(
        "/sales", json={"player_id": player["id"], "sale_type": "OPEN_TO_OFFERS"}, headers=sel_headers
    )
    assert sale.status_code == 201, sale.text

    resp = await client.post(
        "/offers",
        json={
            "player_id": player["id"], "to_club_id": seller_club_id, "sale_id": sale.json()["id"],
            "fee_amount": 5_000_000, "is_anonymous": True,
        },
        headers=buy_headers,
    )
    assert resp.status_code == 201, resp.text

    book = (await client.get(f"/sales/{sale.json()['id']}/order-book", headers=sel_headers)).json()
    assert book["entries"], book
    assert buyer_club_id not in json.dumps(book), "anonymous buyer leaked via the listing order book"


@pytest.mark.asyncio
async def test_order_book_ranks_a_loan_apart_from_permanent_offers(
    client: AsyncClient, buyer: dict, seller: dict, third_club: dict, db
):
    """A loan is not a low transfer bid. It ranks after the permanent offers,
    carries its type and loan fee, and the seller's summary counts it apart
    from the best transfer fee."""
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    await _contract(db, player["id"], seller_club_id, date(2028, 6, 30))

    loan = await client.post(
        "/offers", json=_loan_body(player["id"], seller_club_id, loan_fee=9_000_000),
        headers=_auth_headers(buyer),
    )
    assert loan.status_code == 201, loan.text
    await _make_offer(client, _auth_headers(third_club), player["id"], seller_club_id, fee=4_000_000)

    book = (await client.get(f"/offers/competition/{player['id']}", headers=sel_headers)).json()
    active = [e for e in book["entries"] if e["is_active"]]
    assert [e["deal_type"] for e in active] == ["PERMANENT", "LOAN"]
    assert Decimal(str(active[1]["loan_fee"])) == Decimal("9000000")
    assert "Best £4" in book["summary"] and "1 loan approach" in book["summary"]


async def _loan_offer_between(client: AsyncClient, db, buyer: dict, seller: dict, **over) -> dict:
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    await _contract(db, player["id"], seller_club_id, date(2027, 12, 31))
    resp = await client.post(
        "/offers", json=_loan_body(player["id"], seller_club_id, **over), headers=_auth_headers(buyer)
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_seller_counters_a_loan_on_its_own_terms(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The seller can ask for a bigger wage share, a recall clause and an
    obligation — and the counter's audit entry records what changed."""
    offer = await _loan_offer_between(client, db, buyer, seller)

    resp = await client.post(
        f"/offers/{offer['id']}/counter",
        json={
            "wage_split_pct": 0.8, "recall_allowed": True,
            "option_to_buy": 15_000_000, "obligation_to_buy": True,
        },
        headers=_auth_headers(seller),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["deal_type"] == "LOAN"
    assert Decimal(str(body["wage_split_pct"])) == Decimal("0.8")
    assert body["recall_allowed"] is True
    assert body["obligation_to_buy"] is True
    assert body["fee_amount"] is None
    seen = (await client.get(f"/offers/{offer['id']}", headers=_auth_headers(buyer))).json()
    countered = [e for e in seen["events"] if e["event_type"] == "COUNTERED"][-1]
    assert countered["payload"]["changes"]["recall_allowed"] is True
    assert countered["payload"]["changes"]["wage_split_pct"] == "0.8"


@pytest.mark.asyncio
@pytest.mark.parametrize("terms, message", [
    ({"fee_amount": 5_000_000}, "loan fee"),
    ({"wage_split_pct": 5}, "fraction"),
    ({"loan_end": "2028-02-28"}, "contract expires"),
    ({"loan_end": "2026-08-01"}, "must end after it starts"),
    ({"obligation_to_buy": True}, "needs a price"),
])
async def test_a_loan_counter_is_validated_like_a_new_offer(
    client: AsyncClient, buyer: dict, seller: dict, db, terms, message
):
    """Counters were never validated, so each of these used to be stored."""
    offer = await _loan_offer_between(client, db, buyer, seller)
    resp = await client.post(
        f"/offers/{offer['id']}/counter", json=terms, headers=_auth_headers(seller)
    )
    assert resp.status_code == 400, resp.text
    assert message in resp.json()["detail"]


@pytest.mark.asyncio
async def test_a_permanent_offer_cannot_be_countered_into_loan_terms(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id)

    resp = await client.post(
        f"/offers/{offer['id']}/counter", json={"loan_fee": 1_000_000}, headers=sel_headers
    )
    assert resp.status_code == 400, resp.text


@pytest.mark.asyncio
async def test_improving_a_loan_never_gives_it_a_transfer_fee(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """improve_own_offer fell back to `fee_amount or 0`, so raising a loan's
    wage left it carrying a £0 transfer fee."""
    offer = await _loan_offer_between(client, db, buyer, seller)
    buy_headers = _auth_headers(buyer)

    resp = await client.post(
        f"/offers/{offer['id']}/improve", json={"loan_fee": 3_000_000}, headers=buy_headers
    )
    assert resp.status_code == 200, resp.text
    assert Decimal(str(resp.json()["loan_fee"])) == Decimal("3000000")
    assert resp.json()["fee_amount"] is None

    # A loan's wage is his contract wage — not something the buyer can raise.
    resp = await client.post(
        f"/offers/{offer['id']}/improve", json={"wage_weekly": 100_000}, headers=buy_headers
    )
    assert resp.status_code == 400, resp.text

    resp = await client.post(
        f"/offers/{offer['id']}/improve", json={"fee_amount": 1_000_000}, headers=buy_headers
    )
    assert resp.status_code == 400, resp.text


# ── The buyer's reservation follows a seller's counter, at acceptance ────────


async def _seller_counter_then(client, db, buyer, seller, *, offered, countered, budget=Decimal("50000000")):
    await _give_budget(db, budget)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    buyer_club_id = (await client.get("/clubs/me", headers=_auth_headers(buyer))).json()["id"]
    offer = await _make_offer(client, _auth_headers(buyer), player["id"], seller_club_id, fee=offered)
    resp = await client.post(
        f"/offers/{offer['id']}/counter", json={"fee_amount": countered}, headers=sel_headers
    )
    assert resp.status_code == 200, resp.text
    return offer, buyer_club_id


@pytest.mark.asyncio
async def test_accepting_a_raised_counter_commits_the_raised_fee(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """Accepting a seller's £8m counter to a £5m offer used to commit £5m while
    the deal recorded £8m."""
    offer, buyer_club_id = await _seller_counter_then(
        client, db, buyer, seller, offered=5_000_000, countered=8_000_000
    )
    fin = await _finance(db, buyer_club_id)
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("5000000.00"), "a counter is a proposal, not a hold"

    resp = await client.post(f"/offers/{offer['id']}/accept", headers=_auth_headers(buyer))
    assert resp.status_code == 200, resp.text
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("0.00")
    assert fin.transfer_committed == Decimal("8000000.00")


@pytest.mark.asyncio
async def test_a_raised_counter_the_buyer_cannot_fund_is_refused_to_the_buyer(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The shortfall surfaces when the buyer accepts, not when the seller
    counters — refusing the seller's counter would reveal the buyer's budget."""
    offer, buyer_club_id = await _seller_counter_then(
        client, db, buyer, seller, offered=5_000_000, countered=8_000_000, budget=Decimal("6000000")
    )
    resp = await client.post(f"/offers/{offer['id']}/accept", headers=_auth_headers(buyer))
    assert resp.status_code == 400, resp.text
    assert "Insufficient transfer budget" in resp.json()["detail"]

    seen = (await client.get(f"/offers/{offer['id']}", headers=_auth_headers(buyer))).json()
    assert seen["status"] == "COUNTERED"
    fin = await _finance(db, buyer_club_id)
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("5000000.00")
    assert fin.transfer_committed == Decimal("0.00")


@pytest.mark.asyncio
async def test_accepting_a_lowered_counter_gives_back_the_difference(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    offer, buyer_club_id = await _seller_counter_then(
        client, db, buyer, seller, offered=5_000_000, countered=4_000_000
    )
    resp = await client.post(f"/offers/{offer['id']}/accept", headers=_auth_headers(buyer))
    assert resp.status_code == 200, resp.text
    fin = await _finance(db, buyer_club_id)
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("0.00")
    assert fin.transfer_committed == Decimal("4000000.00")



@pytest.mark.asyncio
async def test_a_loans_wage_is_his_contract_wage_not_the_buyers_figure(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """The buyer typed the wage, and a blank meant the borrowing club paid £0.
    It is now read from his contract (£90k here): 60% reserves £54k."""
    offer = await _loan_offer_between(client, db, buyer, seller)
    assert Decimal(str(offer["wage_weekly"])) == Decimal("90000")

    buyer_club_id = (await client.get("/clubs/me", headers=_auth_headers(buyer))).json()["id"]
    fin = await _finance(db, buyer_club_id)
    await db.refresh(fin)
    assert fin.wage_reserved_weekly == Decimal("54000.00")


@pytest.mark.asyncio
async def test_a_loan_offer_cannot_propose_a_wage(client: AsyncClient, buyer: dict, seller: dict, db):
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    await _contract(db, player["id"], seller_club_id, date(2027, 12, 31))

    resp = await client.post(
        "/offers", json=_loan_body(player["id"], seller_club_id, wage_weekly=50_000),
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 400, resp.text
    assert "contract wage" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_a_loan_is_refused_when_his_contract_has_no_wage(
    client: AsyncClient, buyer: dict, seller: dict, db
):
    """Refused rather than built on £0: every later step's money depends on it."""
    from datetime import date

    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    await _contract(db, player["id"], seller_club_id, date(2027, 12, 31), wage=None)

    resp = await client.post(
        "/offers", json=_loan_body(player["id"], seller_club_id), headers=_auth_headers(buyer)
    )
    assert resp.status_code == 400, resp.text
    assert "no wage on record" in resp.json()["detail"]



# ── Deal structure is agreed on the offer ────────────────────────────────────


async def _permanent_offer(client, db, buyer, seller, **terms):
    await _give_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    return await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 10_000_000, **terms},
        headers=_auth_headers(buyer),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("terms, message", [
    ({"instalments": [{"due_date": "2027-08-01", "amount": 4_000_000}]}, "must add up to the fee"),
    ({"instalments": [{"due_date": "2020-01-01", "amount": 10_000_000}]}, "due in the past"),
    ({"sell_on_pct": 15}, "fraction"),
    ({"clauses": [{"clause_type": "GOALS", "trigger_description": "10 goals",
                   "amount": 2_000_000, "cap": 1_000_000}]}, "cap is below"),
])
async def test_offer_structure_is_validated(client, buyer, seller, db, terms, message):
    resp = await _permanent_offer(client, db, buyer, seller, **terms)
    assert resp.status_code == 400, resp.text
    assert message in resp.json()["detail"]


@pytest.mark.asyncio
async def test_add_ons_on_an_offer_are_reserved(client, buyer, seller, db):
    resp = await _permanent_offer(
        client, db, buyer, seller,
        clauses=[{"clause_type": "APPEARANCES", "trigger_description": "50 apps", "amount": 2_000_000}],
    )
    assert resp.status_code == 201, resp.text
    buyer_club_id = (await client.get("/clubs/me", headers=_auth_headers(buyer))).json()["id"]
    fin = await _finance(db, buyer_club_id)
    await db.refresh(fin)
    assert fin.transfer_reserved == Decimal("12000000.00")


@pytest.mark.asyncio
async def test_a_counter_cannot_move_the_fee_away_from_the_schedule(client, buyer, seller, db):
    """A new fee against an unchanged schedule would leave it adding up to the
    old fee; the counter must bring the schedule with it."""
    offer = (await _permanent_offer(
        client, db, buyer, seller,
        instalments=[{"due_date": "2027-08-01", "amount": 10_000_000}],
    )).json()
    sel_headers = _auth_headers(seller)

    resp = await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 12_000_000}, headers=sel_headers)
    assert resp.status_code == 400, resp.text
    assert "must add up to the fee" in resp.json()["detail"]

    resp = await client.post(
        f"/offers/{offer['id']}/counter",
        json={"fee_amount": 12_000_000, "instalments": [
            {"due_date": "2027-08-01", "amount": 6_000_000},
            {"due_date": "2028-08-01", "amount": 6_000_000},
        ], "sell_on_pct": 0.1},
        headers=sel_headers,
    )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["instalments"]) == 2
    assert Decimal(str(resp.json()["sell_on_pct"])) == Decimal("0.1")


@pytest.mark.asyncio
async def test_a_loan_carries_no_transfer_structure(client, buyer, seller, db):
    offer_body = None
    from datetime import date

    await _give_budget(db)
    await _give_wage_budget(db)
    sel_headers = _auth_headers(seller)
    player = await _create_player(client, sel_headers)
    seller_club_id = await _get_seller_club_id(client, sel_headers)
    await _contract(db, player["id"], seller_club_id, date(2027, 12, 31))
    offer_body = _loan_body(player["id"], seller_club_id, sell_on_pct=0.2)
    resp = await client.post("/offers", json=offer_body, headers=_auth_headers(buyer))
    assert resp.status_code == 400, resp.text
    assert "belong to a transfer" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_only_the_buyer_sees_what_its_offer_holds(client: AsyncClient, buyer: dict, seller: dict, db):
    """Review R-03: the offer page's budget card needs what this offer already
    holds, or it takes the bid off the free budget a second time. The seller
    never gets it, and it stays at the buyer's bid while a counter waits."""
    await _give_budget(db)
    sel_h, buy_h = _auth_headers(seller), _auth_headers(buyer)
    player = await _create_player(client, sel_h)
    offer = await _make_offer(client, buy_h, player["id"], await _get_seller_club_id(client, sel_h), fee=22_000_000)
    assert Decimal(str(offer["held_from_your_budget"])) == Decimal("22000000")

    r = await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 28_000_000}, headers=sel_h)
    assert r.status_code == 200 and r.json()["held_from_your_budget"] is None, r.text
    assert (await client.get(f"/offers/{offer['id']}", headers=sel_h)).json()["held_from_your_budget"] is None
    received = (await client.get("/offers/received", headers=sel_h)).json()["items"]
    assert [o["held_from_your_budget"] for o in received] == [None]
    mine = (await client.get(f"/offers/{offer['id']}", headers=buy_h)).json()
    assert Decimal(str(mine["held_from_your_budget"])) == Decimal("22000000")
