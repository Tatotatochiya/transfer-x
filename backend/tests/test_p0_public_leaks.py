"""Regression tests for P0.3: public and unauthenticated leaks of live deals,
offers competition, email confirm links, player visibility, GET writes, and
unsolicited offer player notifications."""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.auth.models import User
from app.lite import email_actions
from app.notifications.models import Notification
from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_player_for_seller, _get_club_id, _give_budget, _register_player_account

pytestmark = pytest.mark.asyncio


async def test_in_progress_deal_details_redacted_for_outsiders_and_signed_out(client: AsyncClient, db):
    seller = await _register(client, "p03_seller@clubs-example.com", club_name="Seller Deal FC")
    buyer = await _register(client, "p03_buyer@clubs-example.com", club_name="Buyer Deal FC")
    outsider = await _register(client, "p03_outsider@clubs-example.com", club_name="Nosy Rival FC")
    await _give_budget(db)

    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": seller_club_id, "start_date": "2024-07-01", "end_date": "2028-06-30", "wage_weekly": 40_000},
        headers=_auth_headers(seller),
    )

    offer_id = (await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 12_000_000},
        headers=_auth_headers(buyer),
    )).json()["id"]
    deal = (await client.post(f"/offers/{offer_id}/accept", headers=_auth_headers(seller))).json()

    # Participants see full active_deal details
    buyer_view = (await client.get(f"/players/market/{player['id']}", headers=_auth_headers(buyer))).json()["active_deal"]
    assert buyer_view["id"] == deal["id"]
    assert buyer_view["buyer_club"]["name"] == "Buyer Deal FC"
    assert float(buyer_view["agreed_fee"]) == 12_000_000
    assert buyer_view["stage"] is not None

    # Outsider club and signed-out visitor only see status (no buyer, seller, fee, or stage)
    for headers in ({}, _auth_headers(outsider)):
        stub = (await client.get(f"/players/market/{player['id']}", headers=headers)).json()["active_deal"]
        assert stub["status"] == "IN_PROGRESS"
        assert stub["buyer_club"] is None
        assert stub["seller_club"] is None
        assert stub["agreed_fee"] is None
        assert stub["stage"] is None

        squad = (await client.get(f"/clubs/{seller_club_id}/players", headers=headers)).json()["items"]
        row_stub = next(p for p in squad if p["id"] == player["id"])["active_deal"]
        assert row_stub["buyer_club"] is None and row_stub["agreed_fee"] is None and row_stub["stage"] is None


async def test_offers_competition_requires_auth_and_hides_unlisted_offers_from_outsiders(client: AsyncClient, db):
    seller = await _register(client, "p03_comp_s@clubs-example.com", club_name="Comp Seller FC")
    buyer = await _register(client, "p03_comp_b@clubs-example.com", club_name="Comp Buyer FC")
    outsider = await _register(client, "p03_comp_o@clubs-example.com", club_name="Comp Outsider FC")
    await _give_budget(db)

    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": seller_club_id, "start_date": "2024-07-01", "end_date": "2028-06-30", "wage_weekly": 40_000},
        headers=_auth_headers(seller),
    )
    await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 8_000_000},
        headers=_auth_headers(buyer),
    )

    # Signed-out caller gets 401
    assert (await client.get(f"/offers/competition/{player['id']}")).status_code == 401

    # Outsider club cannot probe confidential offers on an unlisted player
    out_book = (await client.get(f"/offers/competition/{player['id']}", headers=_auth_headers(outsider))).json()
    assert out_book["active_count"] is None and out_book["entries"] == []

    # The seller sees the count; the bidder sees its own offer, not that it's alone (review R-05)
    assert (await client.get(f"/offers/competition/{player['id']}", headers=_auth_headers(seller))).json()["active_count"] == 1
    assert (await client.get(f"/offers/competition/{player['id']}", headers=_auth_headers(buyer))).json()["your_entry"] is not None


async def test_used_email_confirm_link_redacts_live_offer_for_non_recipient(client: AsyncClient, db):
    from urllib.parse import parse_qs, urlparse

    seller = await _register(client, "p03_mail_s@clubs-example.com", club_name="Mail Seller FC")
    buyer = await _register(client, "p03_mail_b@clubs-example.com", club_name="Mail Buyer FC")
    await _give_budget(db)

    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": seller_club_id, "start_date": "2024-07-01", "end_date": "2028-06-30", "wage_weekly": 40_000},
        headers=_auth_headers(seller),
    )
    offer = (await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 9_000_000},
        headers=_auth_headers(buyer),
    )).json()
    seller_user = (await db.execute(select(User).where(User.email == "p03_mail_s@clubs-example.com"))).scalar_one()
    buttons = await email_actions.offer_buttons(db, seller_user, uuid.UUID(offer["id"]))
    await db.commit()

    url = next(u for label, u in buttons if label.startswith("Say no"))
    parsed = urlparse(url)
    token = parsed.path.rsplit("/", 1)[1]
    q = {k: v[0] for k, v in parse_qs(parsed.query).items()}

    # Use the token as the seller
    assert (await client.post(f"/lite/confirm/{token}", json={"action": "reject"}, headers=_auth_headers(seller))).status_code == 200

    # Once used, an unauthenticated/forwarded GET no longer leaks live offer fee or counterparty
    stale = (await client.get(f"/lite/confirm/{token}", params=q)).json()
    assert stale["state"] == "used"
    assert stale["card"]["fee"] is None
    assert stale["card"]["other_club"] is None
    assert stale["card"]["status"] is None


async def test_player_visibility_enforced_on_transfers_and_injuries(client: AsyncClient, db):
    from app.players.models import Player, PlayerVisibility

    owner = await _register(client, "p03_vis_o@clubs-example.com", club_name="Vis Owner FC")
    rival = await _register(client, "p03_vis_r@clubs-example.com", club_name="Vis Rival FC")
    player = await _create_player_for_seller(client, _auth_headers(owner))
    row = await db.get(Player, uuid.UUID(player["id"]))
    row.visibility = PlayerVisibility.PRIVATE
    await db.commit()

    # Rival and signed-out get 404 on transfers and injuries
    assert (await client.get(f"/players/market/{player['id']}/transfers")).status_code == 404
    assert (await client.get(f"/players/market/{player['id']}/transfers", headers=_auth_headers(rival))).status_code == 404
    assert (await client.get(f"/players/market/{player['id']}/injuries", headers=_auth_headers(rival))).status_code == 404

    # Owning club still succeeds
    assert (await client.get(f"/players/market/{player['id']}/transfers", headers=_auth_headers(owner))).status_code == 200
    assert (await client.get(f"/players/market/{player['id']}/injuries", headers=_auth_headers(owner))).status_code == 200


async def test_world_team_by_vendor_get_does_not_write_to_db(client: AsyncClient, db):
    from app.fixtures.models import Fixture
    from app.world.models import WorldTeam
    from datetime import datetime, timezone

    db.add(Fixture(
        vendor="api-football",
        fixture_vendor_id=999111,
        league_id=39,
        league_name="Premier League",
        season=2026,
        kickoff_at=datetime.now(timezone.utc),
        status_short="NS",
        home_team_vendor_id=777111,
        home_team_name="Ghost Fixture FC",
        away_team_vendor_id=777222,
        away_team_name="Other Fixture FC",
    ))
    await db.commit()

    resp = await client.get("/world/teams/by-vendor/777111")
    assert resp.status_code == 404
    assert (await db.execute(select(WorldTeam).where(WorldTeam.vendor_id == "777111"))).scalar_one_or_none() is None


async def test_unsolicited_club_offer_does_not_ping_player(client: AsyncClient, db):
    seller = await _register(client, "p03_tap_s@clubs-example.com", club_name="Tap Seller FC")
    buyer = await _register(client, "p03_tap_b@clubs-example.com", club_name="Tap Buyer FC")
    await _give_budget(db)

    player = await _create_player_for_seller(client, _auth_headers(seller))
    player_tokens = await _register_player_account(client, "p03_tap_p@players.com", player["id"])
    player_user_id = (await client.get("/auth/me", headers=_auth_headers(player_tokens))).json()["id"]
    seller_club_id = await _get_club_id(client, _auth_headers(seller))

    resp = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 3_000_000},
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 201, resp.text

    player_notifs = (await db.execute(
        select(Notification).where(Notification.recipient_user_id == uuid.UUID(player_user_id))
    )).scalars().all()
    assert player_notifs == []
