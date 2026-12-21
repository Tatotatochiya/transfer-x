"""TX-04: medical notes are health data. The buying club runs the medical;
its members who run the deal (OWNER, SPORTING_DIRECTOR, MANAGER) read the
notes, as do the player and staff. The selling club, and scouts, finance
and read-only staff at either club, see whether he passed, not why."""
import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff
from tests.test_deals import _create_deal_via_offer, _register_player_account

pytestmark = pytest.mark.asyncio

NOTES = "Old hamstring tear, left leg; cleared after scan"


@pytest.fixture
async def medical(client: AsyncClient, db) -> dict:
    from app.deals.models import MedicalCheck, MedicalStatus

    buyer = await _register(client, "tx04_b@test.com", club_name="TX04 Buyer FC")
    seller = await _register(client, "tx04_s@test.com", club_name="TX04 Seller FC")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    db.add(MedicalCheck(deal_id=uuid.UUID(deal["id"]), status=MedicalStatus.PASSED, notes=NOTES))
    await db.commit()
    bh = _auth_headers(buyer)
    return {
        "deal": deal,
        "buyer": buyer,
        "seller": seller,
        "buyer_manager": await _create_staff(client, db, bh, "tx04_mgr@test.com", "MANAGER"),
        "buyer_scout": await _create_staff(client, db, bh, "tx04_scout@test.com", "SCOUT"),
        "buyer_finance": await _create_staff(client, db, bh, "tx04_fin@test.com", "FINANCE"),
        "buyer_readonly": await _create_staff(client, db, bh, "tx04_ro@test.com", "READONLY"),
        "seller_director": await _create_staff(client, db, _auth_headers(seller), "tx04_ssd@test.com", "SPORTING_DIRECTOR"),
    }


async def _seen(client, deal_id, who) -> tuple:
    h = _auth_headers(who)
    alone = (await client.get(f"/deals/{deal_id}/medical-check", headers=h)).json()
    on_deal = (await client.get(f"/deals/{deal_id}", headers=h)).json()["medical_check"]
    return (alone["status"], alone["notes"]), (on_deal["status"], on_deal["notes"])


async def test_the_buying_clubs_deal_roles_read_the_notes(client: AsyncClient, medical):
    for who in ("buyer", "buyer_manager"):
        assert await _seen(client, medical["deal"]["id"], medical[who]) == (("PASSED", NOTES), ("PASSED", NOTES)), who


async def test_everyone_else_on_the_deal_sees_only_whether_he_passed(client: AsyncClient, medical):
    for who in ("seller", "seller_director", "buyer_scout", "buyer_finance", "buyer_readonly"):
        assert await _seen(client, medical["deal"]["id"], medical[who]) == (("PASSED", None), ("PASSED", None)), who


async def test_the_player_reads_his_own_notes(client: AsyncClient, medical):
    player = await _register_player_account(client, "tx04_player@test.com", medical["deal"]["player_id"])
    alone = (await client.get(f"/deals/{medical['deal']['id']}/medical-check", headers=_auth_headers(player))).json()
    assert alone["notes"] == NOTES
