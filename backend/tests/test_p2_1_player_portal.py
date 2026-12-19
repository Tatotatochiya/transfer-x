"""Regression tests for P2.1 (Player Portal & Club Ownership):
- GET /players/me populates active_deal, active_contract, active_loan
- GET /players/me/deals returns the player's deals
- Contracted players cannot set visibility=PRIVATE (400); free agents can
- Owning club always sees its own PRIVATE players in GET /clubs/{id}/players
- update_player, add_contract, deactivate_contract enforce club ownership + MARKET_WRITE
  rather than player.created_by_user_id (so staff and post-transfer owners work cleanly)
"""

import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from app.players.models import Player, PlayerVisibility
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget
from tests.test_deals import _create_deal_via_offer, _register_player_account

pytestmark = pytest.mark.asyncio


async def test_player_me_returns_active_deal_and_contract_and_blocks_private_for_contracted(
    client: AsyncClient, db
):
    seller = await _register(client, "p21_s@test.com", club_name="P21 Seller FC")
    buyer = await _register(client, "p21_b@test.com", club_name="P21 Buyer FC")
    rival = await _register(client, "p21_r@test.com", club_name="P21 Rival FC")
    await _give_budget(db)

    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    deal = await _create_deal_via_offer(client, buyer, seller, db, fee=7_000_000)
    player_id = deal["player_id"]
    r_c = await client.post(
        f"/players/{player_id}/contracts",
        json={
            "club_id": seller_club_id,
            "start_date": (date.today() - timedelta(days=365)).isoformat(),
            "end_date": (date.today() + timedelta(days=730)).isoformat(),
            "wage_weekly": 45_000,
        },
        headers=_auth_headers(seller),
    )
    assert r_c.status_code == 201, r_c.text

    # Register player account linked to this player
    player_tokens = await _register_player_account(client, "p21_player@test.com", player_id)
    p_h = _auth_headers(player_tokens)

    # GET /players/me now populates active_deal and active_contract!
    me = (await client.get("/players/me", headers=p_h)).json()
    assert me["active_contract"] is not None
    assert me["active_deal"] is not None
    assert me["active_deal"]["id"] == deal["id"]
    assert me["active_deal"]["stage"] == "PERSONAL_TERMS"
    assert me["active_deal"]["buyer_club"]["name"] == "P21 Buyer FC"

    # GET /players/me/deals lists the player's open deal
    my_deals = (await client.get("/players/me/deals", headers=p_h)).json()
    assert [d["id"] for d in my_deals] == [deal["id"]]

    # Contracted player cannot set visibility to PRIVATE (400)
    r_priv = await client.patch("/players/me", json={"visibility": "PRIVATE"}, headers=p_h)
    assert r_priv.status_code == 400
    assert "private" in r_priv.json()["detail"].lower()

    # Even if a legacy row is PRIVATE in DB, owning club still sees it in its squad; rival does not
    row = await db.get(Player, uuid.UUID(player_id))
    row.visibility = PlayerVisibility.PRIVATE
    await db.commit()
    own_squad = (await client.get(f"/clubs/{seller_club_id}/players", headers=_auth_headers(seller))).json()["items"]
    assert any(p["id"] == player_id for p in own_squad)
    rival_squad = (await client.get(f"/clubs/{seller_club_id}/players", headers=_auth_headers(rival))).json()["items"]
    assert not any(p["id"] == player_id for p in rival_squad)


async def test_club_staff_with_market_write_can_edit_player_and_manage_contracts(
    client: AsyncClient, db
):
    club_owner = await _register(client, "p21_own@test.com", club_name="P21 Own FC")
    rival = await _register(client, "p21_oth@test.com", club_name="P21 Other FC")
    own_club_id = await _get_club_id(client, _auth_headers(club_owner))
    rival_club_id = await _get_club_id(client, _auth_headers(rival))

    sd = await _create_staff(client, db, _auth_headers(club_owner), "p21_sd@test.com", "SPORTING_DIRECTOR")
    scout = await _create_staff(client, db, _auth_headers(club_owner), "p21_scout@test.com", "SCOUT")

    # Owner creates a player (so created_by_user_id == owner, NOT sd)
    player = (await client.post(
        "/players",
        json={"name": "P21 Squad Man", "position": "DEF"},
        headers=_auth_headers(club_owner),
    )).json()
    pid = player["id"]

    # Sporting Director (MARKET_WRITE, same owning club) can update player and add/deactivate contracts!
    r_upd = await client.patch(f"/players/{pid}", json={"nationality": "England"}, headers=_auth_headers(sd))
    assert r_upd.status_code == 200, r_upd.text
    assert r_upd.json()["nationality"] == "England"

    # Scout lacks MARKET_WRITE -> 403
    r_scout = await client.patch(f"/players/{pid}", json={"nationality": "Wales"}, headers=_auth_headers(scout))
    assert r_scout.status_code == 403

    # Rival club cannot edit or add contracts -> 404
    r_rival = await client.patch(f"/players/{pid}", json={"nationality": "Spain"}, headers=_auth_headers(rival))
    assert r_rival.status_code == 404

    # SD cannot add a contract belonging to another club -> 403
    r_bad_c = await client.post(
        f"/players/{pid}/contracts",
        json={
            "club_id": rival_club_id,
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=365)).isoformat(),
            "wage_weekly": 30_000,
        },
        headers=_auth_headers(sd),
    )
    assert r_bad_c.status_code == 403

    # SD adds and deactivates a contract for their own club
    r_c = await client.post(
        f"/players/{pid}/contracts",
        json={
            "club_id": own_club_id,
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=365)).isoformat(),
            "wage_weekly": 35_000,
        },
        headers=_auth_headers(sd),
    )
    assert r_c.status_code == 201, r_c.text
    cid = r_c.json()["id"]

    r_del = await client.delete(f"/players/{pid}/contracts/{cid}", headers=_auth_headers(sd))
    assert r_del.status_code == 204, r_del.text
