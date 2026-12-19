"""Regression tests for P1.2:
- Bosman pre-contracts: domestic English 30-day vs cross-border 180-day window,
  Art. 18.3 written notice, no seller paperwork/collapse veto, rival offers stay
  open until consent, deferred completion at effective_date + auto-execution job
- Free agents: multi-club parallel approaches until player consents to one,
  playable club check, competing approaches auto-collapsed on consent
- Release clauses: invites mandated agent, closes open listing, skips seller
  agreement step and blocks seller collapse veto
"""

import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.clubs.models import Club, ClubFinance
from app.deals.models import Deal, DealStage, DealStatus
from app.deals.service import execute_due_pre_contracts
from app.notifications.models import Notification
from tests.conftest import _auth_headers, _register
from tests.test_deals import _get_club_id, _give_budget, _make_superuser

pytestmark = pytest.mark.asyncio


async def _set_country(db, club_id: str, country: str) -> None:
    club = (await db.execute(select(Club).where(Club.id == uuid.UUID(club_id)))).scalar_one()
    club.country = country
    await db.commit()


async def _give_full_budget(db) -> None:
    await _give_budget(db)
    for f in (await db.execute(select(ClubFinance))).scalars():
        f.wage_budget_total_weekly = Decimal("500000")
    await db.commit()


async def test_pre_contract_domestic_england_30d_vs_cross_border_180d_and_no_seller_veto(client: AsyncClient, db):
    seller = await _register(client, "p12_pc_s@test.com", club_name="England Seller FC")
    eng_buyer = await _register(client, "p12_pc_eb@test.com", club_name="England Buyer FC")
    esp_buyer = await _register(client, "p12_pc_fb@test.com", club_name="Spain Buyer FC")
    await _give_full_budget(db)

    seller_id = await _get_club_id(client, _auth_headers(seller))
    eng_id = await _get_club_id(client, _auth_headers(eng_buyer))
    esp_id = await _get_club_id(client, _auth_headers(esp_buyer))
    await _set_country(db, seller_id, "England")
    await _set_country(db, eng_id, "England")
    await _set_country(db, esp_id, "Spain")

    player = (await client.post(
        "/players", json={"name": "Bosman Star", "position": "MID"}, headers=_auth_headers(seller),
    )).json()
    end = date.today() + timedelta(days=90)
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": seller_id, "wage_weekly": "40000", "end_date": end.isoformat()},
        headers=_auth_headers(seller),
    )

    # 1. Domestic English club blocked at 90 days (> 30d FA rule)
    r_dom = await client.post(f"/players/{player['id']}/pre-contract", headers=_auth_headers(eng_buyer))
    assert r_dom.status_code == 400
    assert "30 days" in r_dom.json()["detail"].lower()

    # 2. Cross-border Spanish club succeeds at 90 days (<= 180d FIFA rule)
    r_esp = await client.post(f"/players/{player['id']}/pre-contract", headers=_auth_headers(esp_buyer))
    assert r_esp.status_code == 200, r_esp.text
    deal_id = r_esp.json()["id"]

    detail = (await client.get(f"/deals/{deal_id}", headers=_auth_headers(esp_buyer))).json()
    assert detail["effective_date"] == end.isoformat()
    assert detail["expires_at"] is None  # no transfer-window expiry on pre-contracts
    assert all(step["owner"] != "seller" for step in detail["paperwork"])

    # 3. FIFA Art. 18.3 written notice sent to current club
    notifs = (await db.execute(select(Notification))).scalars().all()
    assert any("18.3" in n.message for n in notifs)

    # 4. Current club cannot unilaterally collapse the pre-contract (403)
    r_col = await client.post(
        f"/deals/{deal_id}/collapse", json={"reason": "We want to keep him"}, headers=_auth_headers(seller),
    )
    assert r_col.status_code == 403

    # 5. Deferred completion: club cannot complete before effective_date; job completes once due
    deal_obj = (await db.execute(select(Deal).where(Deal.id == uuid.UUID(deal_id)))).scalar_one()
    deal_obj.stage = DealStage.CONFIRMED
    deal_obj.status = DealStatus.PENDING_COMPLETION
    await db.commit()

    early = await client.post(f"/deals/{deal_id}/advance", headers=_auth_headers(esp_buyer))
    assert early.status_code == 400
    assert end.isoformat() in early.json()["detail"]

    # Simulate expiry date arrived -> scheduled job completes the transfer automatically
    deal_obj.effective_date = date.today()
    await db.commit()
    done = await execute_due_pre_contracts(db)
    await db.commit()
    assert done == 1
    await db.refresh(deal_obj)
    assert deal_obj.status == DealStatus.COMPLETED


async def test_free_agent_allows_parallel_approaches_until_player_consents(client: AsyncClient, db):
    b1 = await _register(client, "p12_fa_b1@test.com", club_name="FA Buyer One")
    b2 = await _register(client, "p12_fa_b2@test.com", club_name="FA Buyer Two")
    await _give_full_budget(db)

    player = (await client.post(
        "/players", json={"name": "Free Agent Ace", "position": "FWD"}, headers=_auth_headers(b1),
    )).json()

    # Both clubs can approach the free agent concurrently (no exclusive squatting)
    r1 = await client.post(f"/players/{player['id']}/sign-free-agent", headers=_auth_headers(b1))
    r2 = await client.post(f"/players/{player['id']}/sign-free-agent", headers=_auth_headers(b2))
    assert r1.status_code == 200, r1.text
    assert r2.status_code == 200, r2.text
    d1_id, d2_id = r1.json()["id"], r2.json()["id"]

    # Same club cannot open a duplicate approach
    dup = await client.post(f"/players/{player['id']}/sign-free-agent", headers=_auth_headers(b1))
    assert dup.status_code == 409

    # Buyer 1 advances to PERSONAL_TERMS, proposes terms, uploads signed terms, records consent, advances to PAPERWORK
    await client.post(f"/deals/{d1_id}/advance", headers=_auth_headers(b1))
    await client.put(
        f"/deals/{d1_id}/personal-terms",
        json={"wage_weekly": 25_000, "length_years": 3},
        headers=_auth_headers(b1),
    )
    up = await client.post(
        f"/deals/{d1_id}/attachments",
        files={"file": ("signed.pdf", io.BytesIO(b"%PDF-1.4\nsigned"), "application/pdf")},
        headers=_auth_headers(b1),
    )
    assert up.status_code == 201, up.text
    r_con = await client.post(
        f"/deals/{d1_id}/personal-terms/player-consent",
        json={"agreement": "AGREED", "evidence_attachment_id": up.json()["id"]},
        headers=_auth_headers(b1),
    )
    assert r_con.status_code == 200, r_con.text
    adv = await client.post(f"/deals/{d1_id}/advance", headers=_auth_headers(b1))
    assert adv.status_code == 200, adv.text
    assert adv.json()["stage"] == "PAPERWORK"

    # Competing free-agent approach by Buyer 2 is now automatically collapsed
    d2 = (await client.get(f"/deals/{d2_id}", headers=_auth_headers(b2))).json()
    assert d2["status"] == "COLLAPSED"


async def test_release_clause_invites_agent_closes_sale_and_removes_seller_veto(client: AsyncClient, db):
    seller = await _register(client, "p12_rc_s@test.com", club_name="RC Seller FC")
    buyer = await _register(client, "p12_rc_b@test.com", club_name="RC Buyer FC")
    agent = (await client.post(
        "/auth/register",
        json={
            "email": "p12_rc_agent@test.com",
            "password": "password123",
            "user_type": "AGENT",
            "display_name": "RC Agent",
            "agency_name": "RC Sports",
            "country": "England",
        },
    )).json()
    await _give_full_budget(db)

    seller_id = await _get_club_id(client, _auth_headers(seller))
    player = (await client.post(
        "/players", json={"name": "Buyout Wing", "position": "FWD"}, headers=_auth_headers(seller),
    )).json()
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": seller_id, "wage_weekly": "40000", "release_clause": 15_000_000},
        headers=_auth_headers(seller),
    )
    # Mandate + open listing on the player
    m = await client.post(
        "/mandates/",
        json={"player_id": player["id"], "start_date": "2025-01-01", "end_date": "2028-12-31"},
        headers=_auth_headers(agent),
    )
    assert m.status_code == 201, m.text
    sale = (await client.post(
        "/sales",
        json={"player_id": player["id"], "sale_type": "OPEN_TO_OFFERS", "asking_price": 25_000_000},
        headers=_auth_headers(seller),
    )).json()

    r = await client.post(f"/players/{player['id']}/trigger-release-clause", headers=_auth_headers(buyer))
    assert r.status_code == 200, r.text
    deal_id = r.json()["id"]

    # 1. Mandated agent was invited (stage starts at AGENT_NEGOTIATION)
    detail = (await client.get(f"/deals/{deal_id}", headers=_auth_headers(buyer))).json()
    assert detail["is_release_clause"] is True
    assert detail["stage"] == "AGENT_NEGOTIATION"
    assert all(step["owner"] != "seller" for step in detail["paperwork"])

    # 2. Open sale listing was closed
    sale_after = (await client.get(f"/sales/{sale['id']}", headers=_auth_headers(seller))).json()
    assert sale_after["status"] == "CLOSED"

    # 3. Seller cannot collapse a release-clause buyout (403)
    col = await client.post(
        f"/deals/{deal_id}/collapse", json={"reason": "Not for sale"}, headers=_auth_headers(seller),
    )
    assert col.status_code == 403
