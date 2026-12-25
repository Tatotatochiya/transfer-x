"""Regression tests for UI/UX overhaul Step 1 (P0 live bugs)."""

import pytest
from httpx import AsyncClient

from app.board.service import _money
from app.lite.service import _names
from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_player_for_seller, _get_club_id, _give_budget

pytestmark = pytest.mark.asyncio


def test_board_money_uses_uppercase_suffixes():
    assert _money(35_000_000) == "£35M"
    assert _money(13_200_000) == "£13.2M"
    assert _money(660_000) == "£660K"


def test_lite_names_reconciles_items_and_clubs():
    assert _names(["Chelsea"], 1) == "Chelsea is"
    assert _names(["Chelsea", "Newcastle"], 2) == "Chelsea and Newcastle are"
    assert _names(["Chelsea", "Newcastle", "Villa", "Spurs", "City", "Pool"], 6) == (
        "Chelsea, Newcastle and 4 more are"
    )
    assert _names(["Chelsea", "Newcastle", "Villa", "Spurs", "City", "Pool"], 7) == (
        "Chelsea, Newcastle and 4 more (7 items) are"
    )


async def test_board_counts_several_offers_for_one_player_once(client: AsyncClient, db):
    seller = _auth_headers(await _register(client, "p0_cnt_s@test.com", club_name="P0 Count Sellers"))
    b1 = _auth_headers(await _register(client, "p0_cnt_b1@test.com", club_name="P0 Count B1"))
    b2 = _auth_headers(await _register(client, "p0_cnt_b2@test.com", club_name="P0 Count B2"))
    await _give_budget(db)
    player = await _create_player_for_seller(client, seller)
    seller_club = await _get_club_id(client, seller)

    assert (await client.post("/offers", json={"player_id": player["id"], "to_club_id": seller_club, "fee_amount": 5_000_000}, headers=b1)).status_code == 201
    assert (await client.post("/offers", json={"player_id": player["id"], "to_club_id": seller_club, "fee_amount": 6_000_000}, headers=b2)).status_code == 201

    board = (await client.get("/board", headers=seller)).json()
    # Two offers for one player are one decision, as on the Dashboard.
    assert board["counts"]["your_move"] == 1
    assert board["counts"]["your_move_items"] == 1
