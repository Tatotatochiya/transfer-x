"""P4.1 — Transfers board cross-column enquiries & self-shortlist rejection."""

import pytest
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_player_for_seller, _get_club_id, _give_budget

pytestmark = pytest.mark.asyncio


async def test_board_surfaces_open_enquiry_alongside_offer_and_counts_your_move(
    client: AsyncClient, db
):
    seller = _auth_headers(await _register(client, "p41_seller@test.com", club_name="P41 Sellers"))
    bidder = _auth_headers(await _register(client, "p41_bidder@test.com", club_name="P41 Bidders"))
    enquirer = _auth_headers(await _register(client, "p41_enquirer@test.com", club_name="P41 Enquirers"))
    await _give_budget(db)
    player = await _create_player_for_seller(client, seller)
    seller_club = await _get_club_id(client, seller)

    # Bidder sends an offer and seller counters, so the offer is waiting on bidder ("their").
    offer = (
        await client.post(
            "/offers",
            json={"player_id": player["id"], "to_club_id": seller_club, "fee_amount": 5_000_000},
            headers=bidder,
        )
    ).json()
    counter = await client.post(
        f"/offers/{offer['id']}/counter",
        json={"fee_amount": 6_500_000},
        headers=seller,
    )
    assert counter.status_code == 200, counter.text

    # Enquirer opens an enquiry on the same player — waiting on seller ("your").
    enquiry = (
        await client.post(
            "/enquiries",
            json={"player_id": player["id"], "body": "Would you consider a loan?"},
            headers=enquirer,
        )
    ).json()

    resp = await client.get("/board", headers=seller)
    assert resp.status_code == 200, resp.text
    board = resp.json()

    # Column 1 label reflects both enquiries and listings.
    assert board["columns"][0]["key"] == "talking"
    assert board["columns"][0]["label"] == "Enquiries & listed"

    offers_cards = [c for col in board["columns"] if col["key"] == "offers" for c in col["cards"]]
    assert len(offers_cards) == 1
    card = offers_cards[0]
    assert card["kind"] == "offer"
    assert card["whose_move"] == "their"
    # The open enquiry from Enquirer is surfaced in other_items instead of dropped across columns.
    assert card["others"] == 1
    assert any(
        o["kind"] == "enquiry" and o["entity_id"] == enquiry["id"] and o["whose_move"] == "your"
        for o in card["other_items"]
    )
    # Waiting-on-you count includes the card because an open enquiry needs the seller's reply.
    assert board["counts"]["your_move"] == 1


async def test_cannot_shortlist_own_club_player(client: AsyncClient, db):
    import uuid
    from app.players.models import Player, PlayerStatus

    seller = _auth_headers(await _register(client, "p41_sl_seller@test.com", club_name="P41 Own FC"))
    other = _auth_headers(await _register(client, "p41_sl_other@test.com", club_name="P41 Rival FC"))
    seller_club_id = uuid.UUID(await _get_club_id(client, seller))
    own_player = await _create_player_for_seller(client, seller)
    player_row = await db.get(Player, uuid.UUID(own_player["id"]))
    assert player_row is not None
    player_row.current_club_id = seller_club_id
    player_row.status = PlayerStatus.CONTRACTED
    await db.commit()

    sl = (
        await client.post("/scouting/shortlists", json={"name": "Targets"}, headers=seller)
    ).json()
    bad = await client.post(
        f"/scouting/shortlists/{sl['id']}/items",
        json={"player_id": own_player["id"]},
        headers=seller,
    )
    assert bad.status_code == 400
    assert "already at your club" in bad.json()["detail"].lower()

    # Another club can still shortlist that player.
    other_sl = (
        await client.post("/scouting/shortlists", json={"name": "Rival Targets"}, headers=other)
    ).json()
    ok = await client.post(
        f"/scouting/shortlists/{other_sl['id']}/items",
        json={"player_id": own_player["id"]},
        headers=other,
    )
    assert ok.status_code == 201, ok.text
