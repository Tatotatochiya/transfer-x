"""Regression tests for P2.3 (Admin Blind Spots & Agent Cleanup):
- Admin removing club staff detaches & deactivates User instead of hard-deleting it
- Admin deals-by-stage and health checks include AGENT_NEGOTIATION and PERSONAL_TERMS
- AgentDealInvitation auto-resolves PENDING -> ACCEPTED on first negotiation proposal
- GET /agents/me/commissions returns player_name, buyer_club_name, seller_club_name
- Agents can mark CONFIRMED -> INVOICED, cannot unilaterally mark PAID (403);
  only the paying club (DEAL_WRITE or FINANCE_WRITE) or staff can mark PAID.
"""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.admin import service as admin_service
from app.agents.models import AgentCommission, AgentDealInvitation, CommissionStatus, InvitationStatus
from app.auth.models import User
from app.deals.models import Deal, DealStage, DealStatus
from tests.conftest import _auth_headers, _register
from tests.test_agent_negotiation import _setup_invited_deal
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget
from tests.test_deals import _make_superuser

pytestmark = pytest.mark.asyncio


async def test_admin_delete_staff_soft_deactivates_user_and_health_checks_early_stages(
    client: AsyncClient, db
):
    owner = await _register(client, "p23_own@test.com", club_name="P23 Club FC")
    club_id = await _get_club_id(client, _auth_headers(owner))
    staff_tokens = await _create_staff(client, db, _auth_headers(owner), "p23_staff@test.com", "SCOUT")
    staff_uid = uuid.UUID((await client.get("/auth/me", headers=_auth_headers(staff_tokens))).json()["id"])

    admin = await _register(client, "p23_adm@test.com", club_name="P23 Admin Ops")
    await _make_superuser(db)

    staff_rows = (await client.get(f"/admin/clubs/{club_id}/staff", headers=_auth_headers(admin))).json()
    staff_row_id = staff_rows[0]["id"]

    r_del = await client.request(
        "DELETE",
        f"/admin/clubs/{club_id}/staff/{staff_row_id}",
        json={"reason": "Staff member left the club"},
        headers=_auth_headers(admin),
    )
    assert r_del.status_code == 204, r_del.text

    # User record is preserved (deactivated, NOT hard-deleted)
    user_row = await db.get(User, staff_uid)
    assert user_row is not None
    assert user_row.is_active is False

    # Health & stage metrics include AGENT_NEGOTIATION and PERSONAL_TERMS
    ctx = await _setup_invited_deal(client, db)
    deal = await db.get(Deal, uuid.UUID(ctx["deal_id"]))
    assert deal.stage == DealStage.AGENT_NEGOTIATION
    deal.updated_at = datetime.now(timezone.utc) - timedelta(days=5)
    await db.commit()

    by_stage = await admin_service.get_deals_by_stage(db)
    assert by_stage["AGENT_NEGOTIATION"] >= 1
    assert "PERSONAL_TERMS" in by_stage

    health = await admin_service.get_health_report(db)
    assert any("early negotiation" in i["message"].lower() for i in health["issues"])


async def test_agent_invitation_auto_resolves_and_commission_paid_requires_paying_club(
    client: AsyncClient, db
):
    ctx = await _setup_invited_deal(client, db)
    deal_id = ctx["deal_id"]
    agent_h = _auth_headers(ctx["invited_agent"])
    buyer_h = _auth_headers(ctx["buyer"])
    seller_h = _auth_headers(ctx["seller"])

    # Invitation starts PENDING; first negotiation proposal auto-resolves it to ACCEPTED
    inv = (await db.execute(
        select(AgentDealInvitation).where(AgentDealInvitation.deal_id == uuid.UUID(deal_id))
    )).scalar_one()
    assert inv.status == InvitationStatus.PENDING

    r_prop = await client.patch(
        f"/deals/{deal_id}/agent-negotiation/terms",
        json={"commission_pct": 0.05, "commission_payer": "BUYER"},
        headers=agent_h,
    )
    assert r_prop.status_code == 200, r_prop.text
    await db.refresh(inv)
    assert inv.status == InvitationStatus.ACCEPTED

    # Create a CONFIRMED commission for this deal/agent to test lifecycle & names
    comm = AgentCommission(
        deal_id=uuid.UUID(deal_id),
        agent_id=inv.agent_id,
        amount=Decimal("250000"),
        pct=Decimal("0.05"),
        payer="BUYER",
        status=CommissionStatus.CONFIRMED,
    )
    db.add(comm)
    await db.commit()

    # GET /agents/me/commissions includes player & club names (not just raw UUIDs)
    c_list = (await client.get("/agents/me/commissions", headers=agent_h)).json()["commissions"]
    row = next(c for c in c_list if c["id"] == str(comm.id))
    assert row["player_name"] is not None
    assert row["buyer_club_name"] is not None

    # Agent can invoice CONFIRMED -> INVOICED
    r_inv = await client.patch(
        f"/agents/me/commissions/{comm.id}/status",
        json={"status": "INVOICED"},
        headers=agent_h,
    )
    assert r_inv.status_code == 200, r_inv.text
    assert r_inv.json()["status"] == "INVOICED"

    # Agent CANNOT unilaterally mark INVOICED -> PAID (403)
    r_self_paid = await client.patch(
        f"/agents/me/commissions/{comm.id}/status",
        json={"status": "PAID"},
        headers=agent_h,
    )
    assert r_self_paid.status_code == 403

    # Selling club cannot mark buyer's commission paid (403)
    assert (await client.patch(f"/agents/commissions/{comm.id}/paid", headers=seller_h)).status_code == 403

    # Buying club's FINANCE staff CAN mark the commission PAID (200)
    fin = await _create_staff(client, db, buyer_h, "p23_bfin@test.com", "FINANCE")
    r_paid = await client.patch(f"/agents/commissions/{comm.id}/paid", headers=_auth_headers(fin))
    assert r_paid.status_code == 200, r_paid.text
    assert r_paid.json()["status"] == "PAID"
    assert r_paid.json()["paid_at"] is not None
