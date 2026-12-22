"""Stage 3 of the 2026-12-21 review: small fixes users would notice.

- TX-08: "Retract counter" takes back only the seller's counter.
- TX-10: the approval screen's budget-after goes below zero, measured as the offer reserves it.
- TX-11: Finance staff, who can approve, are told about approval requests.
- TX-16: an expired token closes live updates with 4001 (refresh), a sign-out with 4003 (stay closed).
- TX-25: Lite holds take the club's finance lock; failures and pre-contract notices have their own types.
- TX-38: the listing guide doesn't cut the model's price twice for a short contract.
"""

import asyncio
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.clubs.models import ClubFinance
from app.notifications.models import Notification, NotificationType
from app.offers.models import Offer, OfferStatus
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff
from tests.test_deals import _create_player_for_seller, _get_club_id

pytestmark = pytest.mark.asyncio


async def _budget(db, transfer: int = 100_000_000):
    for f in (await db.execute(select(ClubFinance))).scalars():
        f.transfer_budget_total = Decimal(transfer)
        f.wage_budget_total_weekly = Decimal(1_000_000)
    await db.commit()


async def _threshold(client, owner, amount):
    r = await client.patch("/clubs/me/approval-policy", json={"approval_threshold": amount}, headers=_auth_headers(owner))
    assert r.status_code == 200, r.text


async def _offer(client, buyer, seller, fee=5_000_000) -> dict:
    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club = await _get_club_id(client, _auth_headers(seller))
    r = await client.post("/offers", json={"player_id": player["id"], "to_club_id": seller_club, "fee_amount": fee},
                          headers=_auth_headers(buyer))
    assert r.status_code == 201, r.text
    return r.json()


async def _reserved(db, club_id: str) -> Decimal:
    fin = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == uuid.UUID(club_id)))).scalar_one()
    await db.refresh(fin)
    return fin.transfer_reserved


# ── TX-08 ─────────────────────────────────────────────────────────────────────


async def test_retracting_a_counter_puts_the_buyers_offer_back(client: AsyncClient, db):
    buyer = await _register(client, "s3_b1@test.com", club_name="S3 Buyers FC")
    seller = await _register(client, "s3_s1@test.com", club_name="S3 Sellers FC")
    await _budget(db)
    offer = await _offer(client, buyer, seller, fee=5_000_000)
    buyer_club = await _get_club_id(client, _auth_headers(buyer))
    held_before = await _reserved(db, buyer_club)

    r = await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 8_000_000}, headers=_auth_headers(seller))
    assert r.status_code == 200, r.text

    r = await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(seller))
    assert r.status_code == 200, r.text
    back = r.json()
    # The offer goes on, on the buyer's terms, and it's the seller's decision again.
    assert back["status"] == OfferStatus.SENT.value
    assert Decimal(str(back["fee_amount"])) == Decimal("5000000")
    assert await _reserved(db, buyer_club) == held_before
    events = [e["event_type"] for e in back["events"]]
    assert events[-1] == "COUNTER_RETRACTED" and "WITHDRAWN" not in events

    # The buyer is told; the seller can now accept the original offer.
    note = (await db.execute(select(Notification).where(Notification.link == f"/offers/{offer['id']}")
                             .order_by(Notification.created_at.desc()))).scalars().first()
    assert note is not None and "took back its counter" in note.message
    r = await client.post(f"/offers/{offer['id']}/accept", headers=_auth_headers(seller))
    assert r.status_code == 200, r.text


async def test_a_counter_can_only_be_taken_back_once_and_the_buyer_still_withdraws(client: AsyncClient, db):
    buyer = await _register(client, "s3_b2@test.com", club_name="S3 Buyers Two")
    seller = await _register(client, "s3_s2@test.com", club_name="S3 Sellers Two")
    await _budget(db)
    offer = await _offer(client, buyer, seller)
    # Nothing to take back before a counter.
    assert (await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(seller))).status_code == 400
    await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 9_000_000}, headers=_auth_headers(seller))
    assert (await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(seller))).status_code == 200
    assert (await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(seller))).status_code == 400

    # Buyer counter-of-counter, seller counters again, retracts: back to COUNTERED on the buyer's terms.
    await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 7_000_000}, headers=_auth_headers(seller))
    await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 6_000_000}, headers=_auth_headers(buyer))
    await client.post(f"/offers/{offer['id']}/counter", json={"fee_amount": 6_500_000}, headers=_auth_headers(seller))
    r = await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(seller))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == OfferStatus.COUNTERED.value
    assert Decimal(str(r.json()["fee_amount"])) == Decimal("6000000")

    r = await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(buyer))
    assert r.status_code == 200 and r.json()["status"] == OfferStatus.WITHDRAWN.value


# ── TX-10, TX-11 ──────────────────────────────────────────────────────────────


async def test_budget_after_shows_the_overspend_and_counts_add_ons(client: AsyncClient, db):
    buyer = await _register(client, "s3_b3@test.com", club_name="S3 Buyers Three")
    seller = await _register(client, "s3_s3@test.com", club_name="S3 Sellers Three")
    await _budget(db, transfer=10_000_000)
    await _threshold(client, buyer, 1_000_000)
    mgr = await _create_staff(client, db, _auth_headers(buyer), "s3_mgr3@test.com", "MANAGER")
    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club = await _get_club_id(client, _auth_headers(seller))
    r = await client.post("/offers", json={"player_id": player["id"], "to_club_id": seller_club,
                                           "fee_amount": 9_000_000, "add_ons": {"appearances": 3_000_000}},
                          headers=_auth_headers(mgr))
    assert r.status_code == 202, r.text
    approval_id = r.json()["approval_id"]
    view = (await client.get(f"/clubs/me/approvals/{approval_id}", headers=_auth_headers(buyer))).json()
    # 10m budget, 9m fee + 3m add-ons: 2m over, not "£0 left" and not "£1m left".
    assert Decimal(str(view["budget_after"])) == Decimal("-2000000")


async def test_finance_staff_hear_about_approval_requests_and_the_requester_doesnt(client: AsyncClient, db):
    buyer = await _register(client, "s3_b4@test.com", club_name="S3 Buyers Four")
    seller = await _register(client, "s3_s4@test.com", club_name="S3 Sellers Four")
    await _budget(db)
    await _threshold(client, buyer, 1_000_000)
    fin = await _create_staff(client, db, _auth_headers(buyer), "s3_fin4@test.com", "FINANCE")
    sd = await _create_staff(client, db, _auth_headers(buyer), "s3_sd4@test.com", "SPORTING_DIRECTOR")
    mgr = await _create_staff(client, db, _auth_headers(buyer), "s3_mgr4@test.com", "MANAGER")
    scout = await _create_staff(client, db, _auth_headers(buyer), "s3_sc4@test.com", "SCOUT")
    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club = await _get_club_id(client, _auth_headers(seller))
    r = await client.post("/offers", json={"player_id": player["id"], "to_club_id": seller_club, "fee_amount": 5_000_000},
                          headers=_auth_headers(mgr))
    assert r.status_code == 202, r.text

    async def told(tokens) -> bool:
        uid = (await client.get("/auth/me", headers=_auth_headers(tokens))).json()["id"]
        return (await db.execute(select(Notification.id).where(
            Notification.recipient_user_id == uuid.UUID(uid),
            Notification.type == NotificationType.APPROVAL_REQUESTED,
        ))).first() is not None

    assert await told(buyer) and await told(sd) and await told(fin)
    assert not await told(mgr) and not await told(scout)


# ── TX-16 ─────────────────────────────────────────────────────────────────────


async def test_an_expired_token_closes_live_updates_with_4001(client: AsyncClient, db, db_engine, monkeypatch):
    from app.ws import router as ws_router

    class _FakeWS:
        def __init__(self, first_json):
            self.first_json = first_json
            self.closed_code = None

        async def accept(self):
            pass

        async def receive_json(self):
            return self.first_json

        async def close(self, code: int = 1000, reason: str | None = None):
            self.closed_code = code

    tokens = await _register(client, "s3_ws@test.com", club_name="S3 WS FC")
    monkeypatch.setattr(ws_router, "session_factory", async_sessionmaker(db_engine, expire_on_commit=False))
    payload = ws_router.auth_service.decode_access_token(tokens["access_token"])
    # The token has expired by the time it reaches the socket (decoding would refuse it, so stub that).
    monkeypatch.setattr(ws_router.auth_service, "decode_access_token", lambda t: payload)
    monkeypatch.setattr(ws_router.time, "time", lambda: float(payload["exp"]) + 1)
    ws = _FakeWS(first_json={"type": "auth", "token": tokens["access_token"]})
    await asyncio.wait_for(ws_router.websocket_endpoint(ws), timeout=2.0)
    assert ws.closed_code == ws_router.CLOSE_TOKEN_EXPIRED == 4001


# ── TX-25 ─────────────────────────────────────────────────────────────────────


async def test_a_lite_hold_takes_the_finance_lock_and_a_failure_has_its_own_type(client: AsyncClient, db, monkeypatch):
    from app.clubs import service as clubs_service
    from app.lite.models import HeldActionStatus
    from tests.test_lite_held import _hold, _run_due

    buyer = await _register(client, "s3_b5@test.com", club_name="S3 Buyers Five")
    seller = await _register(client, "s3_s5@test.com", club_name="S3 Sellers Five")
    await _budget(db)
    offer = await _offer(client, buyer, seller)

    locked = []
    real = clubs_service.get_finance_for_update

    async def spy(db_, club_id):
        locked.append(club_id)
        return await real(db_, club_id)

    monkeypatch.setattr(clubs_service, "get_finance_for_update", spy)
    action = (await _hold(client, seller, "accept", {"offer_id": offer["id"]})).json()
    seller_club = await _get_club_id(client, _auth_headers(seller))
    assert str(locked[0]) == seller_club
    # A second tap on the same offer is refused while the first is held.
    assert (await _hold(client, seller, "accept", {"offer_id": offer["id"]})).status_code == 409

    assert (await client.post(f"/offers/{offer['id']}/withdraw", headers=_auth_headers(buyer))).status_code == 200
    assert await _run_due(db, action["id"]) == HeldActionStatus.FAILED
    types = (await db.execute(select(Notification.type).where(Notification.link == f"/lite/actions/{action['id']}"))).scalars().all()
    assert types == [NotificationType.HELD_ACTION_FAILED]


def test_new_notification_types_have_a_tier_a_category_and_a_lock_screen_title():
    from app.notifications.tiers import CATEGORIES, HIDDEN_TITLES, TIERS

    for t in (NotificationType.HELD_ACTION_FAILED, NotificationType.PRE_CONTRACT_NOTICE):
        assert t in TIERS and t in HIDDEN_TITLES
        assert sum(t in group for group in CATEGORIES.values()) == 1


# ── TX-38 ─────────────────────────────────────────────────────────────────────


async def test_the_listing_guide_takes_the_model_price_as_it_is_for_a_short_contract(client: AsyncClient, db, monkeypatch):
    from app.ai import assist

    seller = await _register(client, "s3_s6@test.com", club_name="S3 Sellers Six")
    player = await _create_player_for_seller(client, _auth_headers(seller))
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(seller)))
    me = (await client.get("/auth/me", headers=_auth_headers(seller))).json()

    async def facts(db_, pid, cid):
        return {"name": "X", "months_left_on_contract": 6, "fee_model": {"fair_value": 8_000_000}}

    async def no_comps(*a, **k):
        return []

    monkeypatch.setattr(assist, "_player_facts", facts)
    monkeypatch.setattr(assist, "_comparables", no_comps)
    out = await assist.listing_advice(db, uuid.UUID(player["id"]), viewer_club_id=club_id, user_id=uuid.UUID(me["id"]))
    # The model already prices in the six months left: 8m, not 5.6m.
    assert out["guide_price"] == 8_000_000
    assert out["guide_basis"] == "model"

    async def comps(*a, **k):
        return [{"fee": 10_000_000}]

    monkeypatch.setattr(assist, "_comparables", comps)
    out = await assist.listing_advice(db, uuid.UUID(player["id"]), viewer_club_id=club_id, user_id=uuid.UUID(me["id"]))
    # Only the comparables' share is cut: 0.6 × 8m + 0.4 × 7m = 7.6m, rounded to 7.5m.
    assert out["guide_price"] == 7_500_000
