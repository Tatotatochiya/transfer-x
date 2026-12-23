"""Regression tests for P1.3:
- Buyer-only commission authority on club-respond and club-counter (seller gets 403)
- Buyer staff (Sporting Director / Manager) can read/write CLUB_SIDE negotiation
  messages, while selling club is blocked (403) and not notified
- Flat-fee commission counter on £0 deals (free transfers / pre-contracts)
- Commission percentage validation bounds (0 <= pct < 1 -> 422 on 5 = 500%)
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.auth.models import User
from app.clubs.models import ClubFinance
from app.notifications.models import Notification, NotificationType
from tests.conftest import _auth_headers, _register
from tests.test_agent_negotiation import _setup_invited_deal
from tests.test_capabilities import _create_staff

pytestmark = pytest.mark.asyncio


async def test_seller_cannot_respond_or_counter_agent_commission(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    deal_id = ctx["deal_id"]
    agent_h = _auth_headers(ctx["invited_agent"])
    seller_h = _auth_headers(ctx["seller"])

    # Agent proposes 5%
    r = await client.patch(
        f"/deals/{deal_id}/agent-negotiation/terms",
        json={"commission_pct": 0.05, "commission_payer": "BUYER"},
        headers=agent_h,
    )
    assert r.status_code == 200, r.text

    # Selling club gets 403 on both club-respond and club-counter
    assert (await client.post(
        f"/deals/{deal_id}/agent-negotiation/club-respond",
        json={"agreement": "AGREED"},
        headers=seller_h,
    )).status_code == 403
    assert (await client.post(
        f"/deals/{deal_id}/agent-negotiation/club-counter",
        json={"commission_pct": 0.03, "commission_payer": "BUYER"},
        headers=seller_h,
    )).status_code == 403


async def test_buyer_staff_can_message_agent_while_seller_is_blocked_and_unnotified(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    deal_id = ctx["deal_id"]
    buyer_h = _auth_headers(ctx["buyer"])
    seller_h = _auth_headers(ctx["seller"])
    agent_h = _auth_headers(ctx["invited_agent"])

    # Create a Sporting Director on the buying club
    sd = await _create_staff(client, db, buyer_h, "p13_sd@test.com", "SPORTING_DIRECTOR")
    sd_h = _auth_headers(sd)

    # Agent proposes terms to open the negotiation row
    neg = (await client.patch(
        f"/deals/{deal_id}/agent-negotiation/terms",
        json={"commission_pct": 0.05, "commission_payer": "BUYER"},
        headers=agent_h,
    )).json()
    neg_id = neg["id"]

    # Buying-club staff can read and write CLUB_SIDE messages (no longer locked out)
    post_sd = await client.post(
        f"/negotiations/{neg_id}/messages",
        json={"thread": "CLUB_SIDE", "body": "Hi from the sporting director"},
        headers=sd_h,
    )
    assert post_sd.status_code == 201, post_sd.text
    assert len((await client.get(f"/negotiations/{neg_id}/messages", headers=sd_h)).json()) == 1

    # Selling club gets 403 reading or posting CLUB_SIDE negotiation messages
    assert (await client.get(f"/negotiations/{neg_id}/messages", headers=seller_h)).status_code == 403
    assert (await client.post(
        f"/negotiations/{neg_id}/messages",
        json={"thread": "CLUB_SIDE", "body": "Seller snooping"},
        headers=seller_h,
    )).status_code == 403

    # Clear notifications, then agent replies on CLUB_SIDE -> seller must NOT be notified
    for n in (await db.execute(select(Notification))).scalars().all():
        await db.delete(n)
    await db.commit()

    assert (await client.post(
        f"/negotiations/{neg_id}/messages",
        json={"thread": "CLUB_SIDE", "body": "Agent reply"},
        headers=agent_h,
    )).status_code == 201

    seller_uid = (await client.get("/auth/me", headers=seller_h)).json()["id"]
    notifs = (await db.execute(
        select(Notification).where(Notification.type == NotificationType.NEGOTIATION_MESSAGE)
    )).scalars().all()
    assert all(str(n.recipient_user_id) != seller_uid for n in notifs)


async def test_commission_pct_bounds_and_flat_fee_counter_on_zero_fee_deal(client: AsyncClient, db):
    buyer = await _register(client, "p13_ff_b@test.com", club_name="FlatFee Buyer FC")
    agent = (await client.post(
        "/auth/register",
        json={
            "email": "p13_ff_agent@test.com",
            "password": "password123",
            "user_type": "AGENT",
            "display_name": "FlatFee Agent",
            "agency_name": "FlatFee Sports",
            "country": "England",
        },
    )).json()
    buyer_h, agent_h = _auth_headers(buyer), _auth_headers(agent)

    # Free agent with active mandate -> £0 deal starting at AGENT_NEGOTIATION
    player = (await client.post(
        "/players", json={"name": "Free Star", "position": "MID"}, headers=buyer_h,
    )).json()
    assert (await client.post(
        "/mandates/",
        json={"player_id": player["id"], "start_date": "2025-01-01", "end_date": "2028-12-31"},
        headers=agent_h,
    )).status_code == 201
    deal = (await client.post(f"/players/{player['id']}/sign-free-agent", headers=buyer_h)).json()
    deal_id = deal["id"]

    # The commission comes out of the club's transfer budget.
    for f in (await db.execute(select(ClubFinance))).scalars():
        f.transfer_budget_total = Decimal("1000000")
    await db.commit()

    # 1. Passing raw 5 (500%) is rejected with 422
    bad_pct = await client.patch(
        f"/deals/{deal_id}/agent-negotiation/terms",
        json={"commission_pct": 5, "commission_payer": "BUYER"},
        headers=agent_h,
    )
    assert bad_pct.status_code == 422

    # 2. Agent proposes £300k flat fee; buyer counters with £200k flat fee
    assert (await client.patch(
        f"/deals/{deal_id}/agent-negotiation/terms",
        json={"commission_amount": 300_000, "commission_payer": "BUYER"},
        headers=agent_h,
    )).status_code == 200
    ctr = await client.post(
        f"/deals/{deal_id}/agent-negotiation/club-counter",
        json={"commission_amount": 200_000, "commission_payer": "BUYER", "note": "Flat fee cap"},
        headers=buyer_h,
    )
    assert ctr.status_code == 200, ctr.text
    assert float(ctr.json()["commission_amount"]) == 200_000
    assert ctr.json()["commission_pct"] is None
