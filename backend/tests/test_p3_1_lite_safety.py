"""Regression tests for P3.1 (Lite Mode Defaults & Held-Send Safety):
- Role-aware default: OWNER / SPORTING_DIRECTOR / MANAGER of playable clubs default to lite_mode=True;
  SCOUT / FINANCE / READONLY and non-playable clubs default to lite_mode=False
- Conflicting concurrent HELD actions on the same offer return 409
- Held action near offer expiry (<60s) skips the 10-second delay and executes immediately
- Failed held action emits an in-app notification to the user so failures aren't silent
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.clubs.models import Club
from app.lite import held as held_service
from app.lite.models import HeldActionStatus
from app.notifications.models import Notification
from app.offers.models import Offer
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget

pytestmark = pytest.mark.asyncio


async def test_lite_default_is_role_and_playable_aware(client: AsyncClient, db):
    owner = await _register(client, "p31_own@test.com", club_name="P31 Playable FC")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))

    sd = await _create_staff(client, db, _auth_headers(owner), "p31_sd@test.com", "SPORTING_DIRECTOR")
    mgr = await _create_staff(client, db, _auth_headers(owner), "p31_mgr@test.com", "MANAGER")
    fin = await _create_staff(client, db, _auth_headers(owner), "p31_fin@test.com", "FINANCE")
    scout = await _create_staff(client, db, _auth_headers(owner), "p31_scout@test.com", "SCOUT")
    ro = await _create_staff(client, db, _auth_headers(owner), "p31_ro@test.com", "READONLY")

    for tok in (owner, sd, mgr):
        prefs = (await client.get("/users/me/preferences", headers=_auth_headers(tok))).json()
        assert prefs["lite_mode"] is True

    for tok in (fin, scout, ro):
        prefs = (await client.get("/users/me/preferences", headers=_auth_headers(tok))).json()
        assert prefs["lite_mode"] is False

    # Non-playable club defaults to False even for OWNER
    club = await db.get(Club, club_id)
    club.playable = False
    await db.commit()
    prefs = (await client.get("/users/me/preferences", headers=_auth_headers(owner))).json()
    assert prefs["lite_mode"] is False


async def test_held_send_conflict_immediate_near_deadline_and_failure_notification(
    client: AsyncClient, db
):
    seller = await _register(client, "p31_s@test.com", club_name="P31 Seller FC")
    buyer = await _register(client, "p31_b@test.com", club_name="P31 Buyer FC")
    await _give_budget(db)

    s_h, b_h = _auth_headers(seller), _auth_headers(buyer)
    seller_club_id = await _get_club_id(client, s_h)
    p1 = (await client.post("/players", json={"name": "P31 Conflict", "position": "MID"}, headers=s_h)).json()
    p2 = (await client.post("/players", json={"name": "P31 Urgent", "position": "FWD"}, headers=s_h)).json()

    o1 = (await client.post(
        "/offers",
        json={"player_id": p1["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=b_h,
    )).json()

    # Seller holds an accept on o1 -> conflicting second action on o1 is 409!
    r1 = await client.post(
        "/lite/actions",
        json={"kind": "accept", "payload": {"offer_id": o1["id"]}},
        headers=s_h,
    )
    assert r1.status_code == 201, r1.text
    action_id = uuid.UUID(r1.json()["id"])

    r_dup = await client.post(
        "/lite/actions",
        json={"kind": "reject", "payload": {"offer_id": o1["id"]}},
        headers=s_h,
    )
    assert r_dup.status_code == 409

    # If the offer is withdrawn before execution, execute_one marks FAILED and notifies the seller!
    assert (await client.post(f"/offers/{o1['id']}/withdraw", headers=b_h)).status_code == 200
    status_after = await held_service.execute_one(db, action_id, datetime.now(timezone.utc) + timedelta(seconds=20))
    assert status_after == HeldActionStatus.FAILED

    seller_uid = uuid.UUID((await client.get("/auth/me", headers=s_h)).json()["id"])
    notifs = (await db.execute(
        select(Notification).where(Notification.recipient_user_id == seller_uid)
    )).scalars().all()
    assert any("couldn't be sent" in n.message.lower() for n in notifs)

    # Offer expiring in 30s -> skips 10s hold and executes immediately!
    o2 = (await client.post(
        "/offers",
        json={"player_id": p2["id"], "to_club_id": seller_club_id, "fee_amount": 6_000_000},
        headers=b_h,
    )).json()
    o2_row = await db.get(Offer, uuid.UUID(o2["id"]))
    o2_row.expires_at = datetime.now(timezone.utc) + timedelta(seconds=30)
    await db.commit()

    r_urg = await client.post(
        "/lite/actions",
        json={"kind": "accept", "payload": {"offer_id": o2["id"]}},
        headers=s_h,
    )
    assert r_urg.status_code == 201, r_urg.text
    assert r_urg.json()["status"] == "EXECUTED"
