"""Regression tests for P3.3 (Notification Tiers, Quiet Hours, Email Safety & Demo Guardrails):
- DEAL_AGENT_INVITED is YOUR_MOVE; DEAL_PAPERWORK, PERSONAL_TERMS_DECISION, DEAL_COMPLETED,
  APPROVAL_DECIDED are HEADS_UP (promoted out of FYI)
- DEADLINE_DAY, OFFER_EXPIRING, and RELEASE_CLAUSE_TRIGGERED break through quiet hours
- push_hide_amounts defaults to True for new users
- Email HTML escapes messages & links, and email subjects scrub £/€/$ figures
- Demo mode blocks keeping changes when demo_allow_keep=False (403) and blocks adopting
  deals whose counterparty is not a house_club
"""

from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient

from app.config import settings
from app.demo import service as demo_service
from app.notifications import email as email_mod
from app.notifications import push as push_mod
from app.notifications.models import NotificationType as T
from app.notifications.tiers import Tier, tier_of
from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_deal_via_offer, _give_budget, _make_superuser

pytestmark = pytest.mark.asyncio


async def test_notification_tiers_quiet_breakthrough_and_email_sanitisation(client: AsyncClient):
    assert tier_of(T.DEAL_AGENT_INVITED) is Tier.YOUR_MOVE
    for ntype in (T.DEAL_PAPERWORK, T.PERSONAL_TERMS_DECISION, T.DEAL_COMPLETED, T.APPROVAL_DECIDED):
        assert tier_of(ntype) is Tier.HEADS_UP

    quiet_end = datetime.now(timezone.utc) + timedelta(hours=6)
    for urgent in (T.DEADLINE_DAY, T.OFFER_EXPIRING, T.RELEASE_CLAUSE_TRIGGERED):
        assert push_mod._breaks_through(Tier.HEADS_UP, urgent, None, quiet_end) is True

    # push_hide_amounts defaults to True
    user = await _register(client, "p33_prefs@test.com", club_name="P33 Privacy FC")
    prefs = (await client.get("/users/me/preferences", headers=_auth_headers(user))).json()
    assert prefs["push_hide_amounts"] is True

    # Email HTML escapes payloads and subject scrubs amounts
    rendered = email_mod._render_html('<script>alert(1)</script>', 'https://example.com/?a=1&b="2"')
    assert "<script>" not in rendered and "&lt;script&gt;" in rendered
    assert "&quot;2&quot;" in rendered
    subj = email_mod._scrub_subject_amounts("Offer of £25,000,000 received for Star (£12.5m)")
    assert "£" not in subj and "25,000,000" not in subj and "12.5m" not in subj


async def test_demo_guardrails_block_keep_and_live_club_adoption(client: AsyncClient, db, monkeypatch):
    monkeypatch.setattr(settings, "demo_enabled", True)
    monkeypatch.setattr(settings, "demo_allow_keep", False)

    buyer = await _register(client, "p33_db@test.com", club_name="P33 Demo Buyer")
    seller = await _register(client, "p33_ds@test.com", club_name="P33 Live Seller")
    await _give_budget(db)

    deal = await _create_deal_via_offer(client, buyer, seller, db, fee=5_000_000)

    # Make buyer a superuser so they can start a demo run
    await _make_superuser(db)
    r_start = await client.post("/demo/run", headers=_auth_headers(buyer))
    assert r_start.status_code in (200, 201), r_start.text

    # "End, keep changes" is refused (403) when demo_allow_keep is False
    r_keep = await client.post("/demo/run/keep", headers=_auth_headers(buyer))
    assert r_keep.status_code == 403

    # Adopting a deal whose counterparty (P33 Live Seller) is NOT a house_club is refused (409)
    r_adopt = await client.post(f"/demo/deals/{deal['id']}/adopt", headers=_auth_headers(buyer))
    assert r_adopt.status_code == 409
    assert "house club" in r_adopt.json()["detail"].lower()
