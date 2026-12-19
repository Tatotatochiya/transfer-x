"""Regression tests for P0.1 confidentiality fixes across mandates, Lite, AI,
contracts, deal commissions, and private deal-room comment notifications."""

import json
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select

from app.config import settings
from tests.conftest import _auth_headers, _register
from tests.test_agent_negotiation import _register_agent, _setup_invited_deal
from tests.test_deals import _get_club_id, _register_player_account

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def holder(client: AsyncClient) -> dict:
    return await _register(client, "p0_holder@clubs-example.com", club_name="Holder FC")


@pytest_asyncio.fixture
async def rival(client: AsyncClient) -> dict:
    return await _register(client, "p0_rival@clubs-example.com", club_name="Rival FC")


async def _give_budget(db, amount: Decimal = Decimal("100000000")):
    from app.clubs.models import ClubFinance

    for fin in (await db.execute(select(ClubFinance))).scalars():
        fin.transfer_budget_total = amount
        fin.wage_budget_total_weekly = Decimal("5000000")
    await db.commit()


async def _contracted_player(client, db, club_tokens, *, name="Secret Wage", wage=95_000, estimate=None):
    from app.players.models import Contract, Player

    resp = await client.post("/players", json={"name": name, "position": "MID"}, headers=_auth_headers(club_tokens))
    assert resp.status_code == 201, resp.text
    player = resp.json()
    club_id = await _get_club_id(client, _auth_headers(club_tokens))
    c_resp = await client.post(
        f"/players/{player['id']}/contracts",
        json={
            "club_id": club_id,
            "start_date": "2024-07-01",
            "end_date": "2028-06-30",
            "wage_weekly": wage,
            "release_clause": 40_000_000,
            "notes": "Board floor is 35m",
        },
        headers=_auth_headers(club_tokens),
    )
    assert c_resp.status_code == 201, c_resp.text
    contract = (await db.execute(select(Contract).where(Contract.player_id == uuid.UUID(player["id"])))).scalar_one()
    contract.club_valuation = Decimal("35000000")
    row = await db.get(Player, uuid.UUID(player["id"]))
    row.wage_weekly = Decimal(str(estimate)) if estimate is not None else None
    await db.commit()
    return player


async def test_private_shortlist_never_leaks_club_name_to_agent(client: AsyncClient, db, holder, rival):
    from app.mandates.alerts_service import check_and_create_alerts
    from app.mandates.models import ClientAlert

    player = await _contracted_player(client, db, holder, name="Shortlisted Star")
    agent = await _register_agent(client, "p0_agent_alert@agency.com")
    m_resp = await client.post(
        "/mandates/",
        json={"player_id": player["id"], "exclusive": True},
        headers=_auth_headers(agent),
    )
    assert m_resp.status_code == 201, m_resp.text

    # Rival secretly shortlists the player
    sl_resp = await client.post("/scouting/shortlists", json={"name": "Summer Targets"}, headers=_auth_headers(rival))
    assert sl_resp.status_code == 201, sl_resp.text
    sl_id = sl_resp.json()["id"]
    add_resp = await client.post(
        f"/scouting/shortlists/{sl_id}/items",
        json={"player_id": player["id"], "priority": 1, "notes": "Top target"},
        headers=_auth_headers(rival),
    )
    assert add_resp.status_code == 201, add_resp.text

    await check_and_create_alerts(db)
    await db.commit()

    alerts = (await db.execute(select(ClientAlert))).scalars().all()
    assert not any("Rival FC" in a.message for a in alerts)
    assert not any(a.alert_type.value == "CLUB_INTEREST" for a in alerts)


async def test_lite_offer_draft_never_leaks_rival_contract_wage(client: AsyncClient, db, holder, rival):
    await _give_budget(db)
    no_est = await _contracted_player(client, db, holder, name="No Est Player", wage=95_000, estimate=None)
    with_est = await _contracted_player(client, db, holder, name="With Est Player", wage=95_000, estimate=60_000)

    r1 = await client.get(f"/lite/offer-draft?player_id={no_est['id']}", headers=_auth_headers(rival))
    assert r1.status_code == 200, r1.text
    assert r1.json()["wage_weekly"] is None

    r2 = await client.get(f"/lite/offer-draft?player_id={with_est['id']}", headers=_auth_headers(rival))
    assert r2.status_code == 200, r2.text
    assert r2.json()["wage_weekly"] == 60_000


async def test_ai_loan_offer_check_never_leaks_rival_contract_wage(client: AsyncClient, db, holder, rival):
    await _give_budget(db)
    player = await _contracted_player(client, db, holder, name="Loan Target", wage=110_000, estimate=None)
    holder_club_id = await _get_club_id(client, _auth_headers(holder))

    resp = await client.post(
        "/ai/offer-check",
        json={
            "terms": {
                "player_id": player["id"],
                "to_club_id": holder_club_id,
                "deal_type": "LOAN",
                "loan_fee": 1_000_000,
                "wage_split_pct": 1.0,
            }
        },
        headers=_auth_headers(rival),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["money"]["wage_this_action"] != 110_000


async def test_ai_player_search_hides_rival_contract_wage_and_private_players(
    client: AsyncClient, db, holder, rival, monkeypatch
):
    from app.ai import service as ai_service
    from app.players.models import Player, PlayerVisibility

    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    async def fake_chat(messages, *, user_id=None, endpoint=None, **_):
        return json.dumps({"position": "MID", "interpreted_as": "midfielders"})

    monkeypatch.setattr(ai_service, "chat", fake_chat)

    pub = await _contracted_player(client, db, holder, name="Public Mid", wage=120_000, estimate=55_000)
    priv = await _contracted_player(client, db, holder, name="Hidden Mid", wage=130_000, estimate=None)
    priv_row = await db.get(Player, uuid.UUID(priv["id"]))
    priv_row.visibility = PlayerVisibility.PRIVATE
    await db.commit()

    resp = await client.post("/ai/player-search", json={"query": "midfielders"}, headers=_auth_headers(rival))
    assert resp.status_code == 200, resp.text
    by_id = {p["player_id"]: p for p in resp.json()["players"]}
    assert priv["id"] not in by_id
    assert pub["id"] in by_id
    assert by_id[pub["id"]]["wage_weekly"] == 55_000  # public estimate, not 120_000


async def test_ai_shortlist_review_blocks_cross_club_idor(client: AsyncClient, db, holder, rival, monkeypatch):
    from app.ai import service as ai_service

    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    ai_service._shortlist_cache.clear()

    async def fake_chat(messages, *, user_id=None, endpoint=None, **_):
        return json.dumps({
            "summary": "Strong shortlist",
            "overall_verdict": "strong",
            "player_assessments": [],
            "top_picks": [],
            "missing_positions": [],
        })

    monkeypatch.setattr(ai_service, "chat", fake_chat)

    player = await _contracted_player(client, db, rival, name="Target Player")
    sl = (await client.post("/scouting/shortlists", json={"name": "Secret Board List"}, headers=_auth_headers(holder))).json()
    await client.post(
        f"/scouting/shortlists/{sl['id']}/items",
        json={"player_id": player["id"], "priority": 1, "notes": "Do not bid over 20m"},
        headers=_auth_headers(holder),
    )

    own = await client.get(f"/ai/shortlist-review/{sl['id']}", headers=_auth_headers(holder))
    assert own.status_code == 200, own.text

    # Rival club must get 404 even when the cache is warm
    other = await client.get(f"/ai/shortlist-review/{sl['id']}", headers=_auth_headers(rival))
    assert other.status_code == 404


async def test_contract_hides_club_valuation_and_notes_from_agent_and_player(client: AsyncClient, db, holder, rival):
    player = await _contracted_player(client, db, holder, name="Valued Star", wage=85_000)

    agent = await _register_agent(client, "p0_agent_val@agency.com")
    m = await client.post("/mandates/", json={"player_id": player["id"], "exclusive": True}, headers=_auth_headers(agent))
    assert m.status_code == 201, m.text

    player_tokens = await _register_player_account(client, "p0_player_val@players.com", player["id"])

    # Holding club sees all four fields
    own = (await client.get(f"/players/market/{player['id']}", headers=_auth_headers(holder))).json()["active_contract"]
    assert float(own["wage_weekly"]) == 85_000
    assert float(own["club_valuation"]) == 35_000_000
    assert own["notes"] == "Board floor is 35m"

    # Player and mandated agent see employment terms (wage, start_date), NEVER club valuation or notes
    for label, tok in (("agent", agent), ("player", player_tokens)):
        view = (await client.get(f"/players/market/{player['id']}", headers=_auth_headers(tok))).json()["active_contract"]
        assert float(view["wage_weekly"]) == 85_000, f"{label} should see wage"
        assert view["start_date"] == "2024-07-01", f"{label} should see start_date"
        assert view["club_valuation"] is None, f"{label} must NOT see club_valuation"
        assert view["notes"] is None, f"{label} must NOT see internal club notes"

    # Rival sees none of the four
    rv = (await client.get(f"/players/market/{player['id']}", headers=_auth_headers(rival))).json()["active_contract"]
    assert all(rv[f] is None for f in ("wage_weekly", "start_date", "club_valuation", "notes"))


async def test_agent_negotiation_and_commission_hidden_from_seller_and_outsiders(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    outsider = await _register(client, "p0_outsider_neg@clubs-example.com", club_name="Outsider FC")
    rival_agent = await _register_agent(client, "p0_rival_neg@agency.com")
    player_tokens = await _register_player_account(client, "p0_player_neg@players.com", ctx["player_id"])

    # Invited agent proposes commission
    patch_resp = await client.patch(
        f"/deals/{ctx['deal_id']}/agent-negotiation/terms",
        json={"commission_pct": 0.06, "commission_payer": "BUYER"},
        headers=_auth_headers(ctx["invited_agent"]),
    )
    assert patch_resp.status_code == 200, patch_resp.text

    # Buying club and invited agent can read GET /agent-negotiation
    assert (await client.get(f"/deals/{ctx['deal_id']}/agent-negotiation", headers=_auth_headers(ctx["buyer"]))).status_code == 200
    assert (await client.get(f"/deals/{ctx['deal_id']}/agent-negotiation", headers=_auth_headers(ctx["invited_agent"]))).status_code == 200

    # Selling club, outsider club, rival agent, and player all get 403
    for tok in (ctx["seller"], outsider, rival_agent, player_tokens):
        r = await client.get(f"/deals/{ctx['deal_id']}/agent-negotiation", headers=_auth_headers(tok))
        assert r.status_code == 403

    # Advance past commission so Deal stores agent_commission_pct/amount
    await client.post(
        f"/deals/{ctx['deal_id']}/agent-negotiation/club-respond",
        json={"agreement": "AGREED"},
        headers=_auth_headers(ctx["buyer"]),
    )
    await client.post(f"/deals/{ctx['deal_id']}/advance", headers=_auth_headers(ctx["invited_agent"]))

    buyer_deal = (await client.get(f"/deals/{ctx['deal_id']}", headers=_auth_headers(ctx["buyer"]))).json()
    seller_deal = (await client.get(f"/deals/{ctx['deal_id']}", headers=_auth_headers(ctx["seller"]))).json()
    player_deal = (await client.get(f"/deals/{ctx['deal_id']}", headers=_auth_headers(player_tokens))).json()

    assert float(buyer_deal["agent_commission_pct"]) == 0.06
    for view in (seller_deal, player_deal):
        assert view["agent_commission_pct"] is None
        assert view["agent_commission_amount"] is None
        assert view["commission_payer"] is None
        assert view["commission_agent_id"] is None


async def test_private_deal_comment_never_notifies_other_club_or_outsider(client: AsyncClient, db, holder, rival):
    from app.notifications.models import Notification

    await _give_budget(db)
    outsider = await _register(client, "p0_comment_outsider@clubs-example.com", club_name="Outsider Comments FC")
    player = await _contracted_player(client, db, holder, name="Comment Target")
    seller_club_id = await _get_club_id(client, _auth_headers(holder))

    offer_id = (await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=_auth_headers(rival),
    )).json()["id"]
    deal_id = (await client.post(f"/offers/{offer_id}/accept", headers=_auth_headers(holder))).json()["id"]

    seller_user_id = (await client.get("/auth/me", headers=_auth_headers(holder))).json()["id"]
    outsider_user_id = (await client.get("/auth/me", headers=_auth_headers(outsider))).json()["id"]

    # Seller posts a SHARED comment first
    parent = (await client.post(
        f"/deals/{deal_id}/comments",
        json={"body": "Shared question", "audience": "SHARED"},
        headers=_auth_headers(holder),
    )).json()

    # Clear notifications before testing the private reply + mention
    for n in (await db.execute(select(Notification))).scalars().all():
        await db.delete(n)
    await db.commit()

    # Buyer posts BUYER_ONLY replying to seller's comment AND mentioning seller + outsider
    resp = await client.post(
        f"/deals/{deal_id}/comments",
        json={
            "body": "Internal max is 8m — do not tell seller",
            "audience": "BUYER_ONLY",
            "parent_id": parent["id"],
            "mentioned_user_ids": [seller_user_id, outsider_user_id],
        },
        headers=_auth_headers(rival),
    )
    assert resp.status_code == 201, resp.text

    notifs = (await db.execute(select(Notification))).scalars().all()
    recipients = {str(n.recipient_user_id) for n in notifs}
    assert seller_user_id not in recipients
    assert outsider_user_id not in recipients
