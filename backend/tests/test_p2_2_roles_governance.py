"""Regression tests for P2.2 (Club Roles, Governance & Staff Mobility — D5):
- FINANCE role: CLUB_ADMIN + APPROVE_ACTIONS + FINANCE_WRITE; no MARKET_WRITE / DEAL_WRITE
  (cannot bid/offer/list; CAN decide approvals, mark instalments paid, update clauses, toggle fee visibility)
- READONLY cannot create/edit/delete saved search views (SCOUTING_WRITE required)
- Notification routing includes FINANCE on finance/approval/outcome notices and READONLY on completion/collapse/sell-on
- Detached former staff can be invited by another club and reactivated (career mobility)
- Audited POST /admin/clubs/{id}/transfer-owner hands over Club.user_id cleanly
"""

import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.audit.models import AuditEvent
from app.notifications import service as notif_service
from app.notifications.models import NotificationType
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget
from tests.test_deals import _create_deal_via_offer, _make_superuser

pytestmark = pytest.mark.asyncio


def _token_from(url: str) -> str:
    return url.split("token=")[1]


async def test_finance_role_capabilities_approvals_and_post_completion_writes(client: AsyncClient, db):
    buyer = await _register(client, "p22_b@test.com", club_name="P22 Buyer FC")
    seller = await _register(client, "p22_s@test.com", club_name="P22 Seller FC")
    await _give_budget(db)

    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    p = (await client.post("/players", json={"name": "P22 Target", "position": "MID"}, headers=_auth_headers(seller))).json()

    # Set approval threshold on buyer club and create a FINANCE + MANAGER staff
    assert (await client.patch(
        "/clubs/me/approval-policy", json={"approval_threshold": 5_000_000}, headers=_auth_headers(buyer)
    )).status_code == 200
    fin = await _create_staff(client, db, _auth_headers(buyer), "p22_fin@test.com", "FINANCE")
    mgr = await _create_staff(client, db, _auth_headers(buyer), "p22_mgr@test.com", "MANAGER")

    # Membership confirms FINANCE capabilities
    mem = (await client.get("/clubs/me/membership", headers=_auth_headers(fin))).json()
    assert mem["role"] == "FINANCE"
    assert set(mem["capabilities"]) == {"APPROVE_ACTIONS", "CLUB_ADMIN", "FINANCE_WRITE"}

    # FINANCE cannot bid / make offers or list players (403)
    r_bid = await client.post(
        "/offers",
        json={"player_id": p["id"], "to_club_id": seller_club_id, "fee_amount": 2_000_000},
        headers=_auth_headers(fin),
    )
    assert r_bid.status_code == 403

    # Transfer Manager submits 6M offer -> captured for approval; FINANCE CAN approve it!
    r_cap = await client.post(
        "/offers",
        json={"player_id": p["id"], "to_club_id": seller_club_id, "fee_amount": 6_000_000},
        headers=_auth_headers(mgr),
    )
    assert r_cap.status_code == 202, r_cap.text
    appr_id = r_cap.json()["approval_id"]

    r_app = await client.post(f"/clubs/me/approvals/{appr_id}/approve", headers=_auth_headers(fin))
    assert r_app.status_code == 200, r_app.text
    assert r_app.json()["status"] == "APPROVED_EXECUTED"

    # Completed deal with instalment + clause -> FINANCE can mark instalment paid, update clause, toggle fee visibility
    due = (date.today() + timedelta(days=30)).isoformat()
    deal = await _create_deal_via_offer(
        client, buyer, seller, db, fee=4_000_000,
        instalments=[{"due_date": due, "amount": 4_000_000}],
        clauses=[{"clause_type": "APPEARANCES", "trigger_description": "10 games", "amount": 500_000}],
    )
    # FINANCE cannot collapse an in-progress deal (no DEAL_WRITE)
    assert (await client.post(f"/deals/{deal['id']}/collapse", json={}, headers=_auth_headers(fin))).status_code == 403

    await _make_superuser(db)
    comp = (await client.post(f"/deals/{deal['id']}/staff/complete", headers=_auth_headers(buyer))).json()
    inst_id = comp["instalments"][0]["id"]
    clause_id = comp["clauses"][0]["id"]

    assert (await client.patch(f"/deals/{deal['id']}/instalments/{inst_id}/paid", headers=_auth_headers(fin))).status_code == 200
    assert (await client.patch(
        f"/deals/{deal['id']}/clauses/{clause_id}/status", json={"status": "TRIGGERED"}, headers=_auth_headers(fin)
    )).status_code == 200
    assert (await client.patch(
        f"/deals/{deal['id']}/fee-visibility", json={"fee_undisclosed": True}, headers=_auth_headers(fin)
    )).status_code == 200


async def test_readonly_search_views_blocked_and_notification_routing(client: AsyncClient, db):
    owner = await _register(client, "p22_ro_own@test.com", club_name="P22 RO Club")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))
    ro = await _create_staff(client, db, _auth_headers(owner), "p22_ro@test.com", "READONLY")
    scout = await _create_staff(client, db, _auth_headers(owner), "p22_sc@test.com", "SCOUT")
    fin = await _create_staff(client, db, _auth_headers(owner), "p22_fn@test.com", "FINANCE")

    # READONLY and FINANCE cannot create saved search views (SCOUTING_WRITE required)
    assert (await client.post(
        "/clubs/me/search-views", json={"name": "Nope", "filters": {}}, headers=_auth_headers(ro)
    )).status_code == 403
    assert (await client.post(
        "/clubs/me/search-views", json={"name": "NopeFin", "filters": {}}, headers=_auth_headers(fin)
    )).status_code == 403

    # SCOUT can create, update, and delete saved search views
    r_sv = await client.post(
        "/clubs/me/search-views", json={"name": "U21 Wingers", "filters": {"position": "FWD"}}, headers=_auth_headers(scout)
    )
    assert r_sv.status_code == 201, r_sv.text
    vid = r_sv.json()["id"]
    assert (await client.patch(f"/clubs/me/search-views/{vid}", json={"name": "U21 Forwards"}, headers=_auth_headers(ro))).status_code == 403
    assert (await client.delete(f"/clubs/me/search-views/{vid}", headers=_auth_headers(ro))).status_code == 403
    assert (await client.delete(f"/clubs/me/search-views/{vid}", headers=_auth_headers(scout))).status_code == 204

    ro_uid = uuid.UUID((await client.get("/auth/me", headers=_auth_headers(ro))).json()["id"])
    fin_uid = uuid.UUID((await client.get("/auth/me", headers=_auth_headers(fin))).json()["id"])

    completed_recips = await notif_service.club_recipient_user_ids(db, club_id, NotificationType.DEAL_COMPLETED)
    assert ro_uid in completed_recips and fin_uid in completed_recips

    inst_recips = await notif_service.club_recipient_user_ids(db, club_id, NotificationType.INSTALMENT_DUE)
    assert fin_uid in inst_recips and ro_uid not in inst_recips


async def test_detached_staff_mobility_and_audited_club_ownership_transfer(client: AsyncClient, db):
    club_a = await _register(client, "p22_a@test.com", club_name="Club Alpha FC")
    club_b = await _register(client, "p22_b2@test.com", club_name="Club Beta FC")
    club_a_id = await _get_club_id(client, _auth_headers(club_a))

    # Club A invites Alex, Alex joins, then Club A removes Alex
    inv_a = (await client.post(
        "/clubs/me/staff/invitations",
        json={"email": "alex.mobile@test.com", "role": "SCOUT"},
        headers=_auth_headers(club_a),
    )).json()
    alex_a = (await client.post(
        f"/auth/invitations/{_token_from(inv_a['accept_url'])}/accept",
        json={"password": "password123"},
    )).json()
    team_a = (await client.get("/clubs/me/staff", headers=_auth_headers(club_a))).json()["staff"]
    assert (await client.delete(f"/clubs/me/staff/{team_a[0]['id']}", headers=_auth_headers(club_a))).status_code == 204
    # Old token immediately 401s
    assert (await client.get("/clubs/me/membership", headers=_auth_headers(alex_a))).status_code == 401

    # Career mobility: Club B can invite Alex with their real email and Alex joins Club B!
    r_inv_b = await client.post(
        "/clubs/me/staff/invitations",
        json={"email": "alex.mobile@test.com", "role": "SPORTING_DIRECTOR"},
        headers=_auth_headers(club_b),
    )
    assert r_inv_b.status_code == 201, r_inv_b.text
    alex_b = (await client.post(
        f"/auth/invitations/{_token_from(r_inv_b.json()['accept_url'])}/accept",
        json={"password": "newpassword123"},
    )).json()
    mem_b = (await client.get("/clubs/me/membership", headers=_auth_headers(alex_b))).json()
    assert mem_b["club"]["name"] == "Club Beta FC"
    assert mem_b["role"] == "SPORTING_DIRECTOR"

    # Audited admin ownership transfer on Club A: promote a staff member to OWNER
    sd_a = await _create_staff(client, db, _auth_headers(club_a), "p22_newown@test.com", "SPORTING_DIRECTOR")
    new_owner_uid = (await client.get("/auth/me", headers=_auth_headers(sd_a))).json()["id"]

    admin = await _register(client, "p22_admin@test.com", club_name="Admin Ops FC")
    await _make_superuser(db)
    r_tx = await client.post(
        f"/admin/clubs/{club_a_id}/transfer-owner",
        json={
            "new_owner_user_id": new_owner_uid,
            "demote_previous_role": "SPORTING_DIRECTOR",
            "reason": "Ownership handover following CEO change",
        },
        headers=_auth_headers(admin),
    )
    assert r_tx.status_code == 200, r_tx.text

    assert (await client.get("/clubs/me/membership", headers=_auth_headers(sd_a))).json()["role"] == "OWNER"
    assert (await client.get("/clubs/me/membership", headers=_auth_headers(club_a))).json()["role"] == "SPORTING_DIRECTOR"

    events = (await db.execute(select(AuditEvent).where(AuditEvent.action == "admin.club.owner_transferred"))).scalars().all()
    assert len(events) == 1
