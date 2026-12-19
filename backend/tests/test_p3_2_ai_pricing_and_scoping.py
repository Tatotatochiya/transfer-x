"""Regression tests for P3.2 (AI Pricing Integrity & Analyst Role Scoping):
- _prices no longer double-discounts fair_value by 0.7 for expiring contracts
- suggested_counter_fee for buyer anchors on fair_value/valuation rather than fabricating 0.95*fee
- AI Analyst tool catalogue and run_tool enforce capability scoping (SCOUT cannot invoke
  team_activity, money, or conversation; OWNER/SD can; FINANCE can invoke money/team_activity)
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.ai.analyst.tools import Ctx, allowed_tool_names, run_tool
from app.auth.models import User
from app.clubs.models import Club
from app.lite import service as lite_service
from app.offers.models import Offer, OfferStatus
from app.players.models import Player
from app.valuation.models import PlayerValuation
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff, _get_club_id, _give_budget

pytestmark = pytest.mark.asyncio


async def test_prices_do_not_double_discount_and_buyer_counter_uses_fair_value(
    client: AsyncClient, db
):
    seller = await _register(client, "p32_s@test.com", club_name="P32 Seller FC")
    buyer = await _register(client, "p32_b@test.com", club_name="P32 Buyer FC")
    await _give_budget(db)

    seller_club_id = uuid.UUID(await _get_club_id(client, _auth_headers(seller)))
    p = (await client.post("/players", json={"name": "P32 Valued", "position": "MID"}, headers=_auth_headers(seller))).json()
    pid = uuid.UUID(p["id"])

    # Expiring contract (6 months left) + model fair_value 10M
    await client.post(
        f"/players/{pid}/contracts",
        json={
            "club_id": str(seller_club_id),
            "start_date": (date.today() - timedelta(days=365)).isoformat(),
            "end_date": (date.today() + timedelta(days=180)).isoformat(),
            "wage_weekly": 40_000,
        },
        headers=_auth_headers(seller),
    )
    from app.valuation.constants import ValuationConfidence

    db.add(PlayerValuation(
        player_id=pid,
        fair_value=Decimal("10000000"),
        fair_value_low=Decimal("8000000"),
        fair_value_high=Decimal("12000000"),
        performance_score=Decimal("70.00"),
        confidence=ValuationConfidence.MEDIUM,
        model_version="market-v2",
        league_tier=1,
        age_factor=Decimal("1.00"),
        inputs_json={},
    ))
    await db.commit()

    player_row = await db.get(Player, pid)
    prices = await lite_service._prices(db, [player_row])
    # No 0.7x double discount: keeps full 10M model fair value
    assert prices[pid][0] == 10_000_000.0
    assert prices[pid][1] == "model"

    # Buyer receives seller ask of 14M (above 10M model) -> counter anchored toward 10M (midpoint 12M), NOT 0.95*14M
    offer_data = (await client.post(
        "/offers",
        json={"player_id": str(pid), "to_club_id": str(seller_club_id), "fee_amount": 9_000_000},
        headers=_auth_headers(buyer),
    )).json()
    await client.post(
        f"/offers/{offer_data['id']}/counter",
        json={"fee_amount": 14_000_000},
        headers=_auth_headers(seller),
    )
    offer_row = await db.get(Offer, uuid.UUID(offer_data["id"]))
    offer_row.player = player_row
    suggested = await lite_service.suggested_counter_fee(
        db, offer_row, side="buyer", your_move=True, valuation=None
    )
    assert suggested == 12_000_000.0

    # Seller asks 9M (already below 10M model) -> does NOT fabricate a 0.95*9M counter!
    offer_row.fee_amount = Decimal("9000000")
    suggested_below = await lite_service.suggested_counter_fee(
        db, offer_row, side="buyer", your_move=True, valuation=None
    )
    assert suggested_below is None


async def test_analyst_tools_are_capability_scoped(client: AsyncClient, db):
    owner = await _register(client, "p32_own@test.com", club_name="P32 Analyst FC")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))
    club = await db.get(Club, club_id)

    scout = await _create_staff(client, db, _auth_headers(owner), "p32_scout@test.com", "SCOUT")
    fin = await _create_staff(client, db, _auth_headers(owner), "p32_fin@test.com", "FINANCE")

    owner_u = (await db.execute(select(User).where(User.email == "p32_own@test.com"))).scalar_one()
    scout_u = (await db.execute(select(User).where(User.email == "p32_scout@test.com"))).scalar_one()
    fin_u = (await db.execute(select(User).where(User.email == "p32_fin@test.com"))).scalar_one()

    owner_tools = await allowed_tool_names(db, owner_u)
    scout_tools = await allowed_tool_names(db, scout_u)
    fin_tools = await allowed_tool_names(db, fin_u)

    assert {"team_activity", "money", "conversation"}.issubset(owner_tools)
    assert "team_activity" not in scout_tools
    assert "money" not in scout_tools
    assert "conversation" not in scout_tools
    assert "search_players" in scout_tools

    assert "money" in fin_tools and "team_activity" in fin_tools
    assert "conversation" not in fin_tools

    # Direct defense-in-depth call through run_tool blocks SCOUT on restricted tools
    res = await run_tool(Ctx(db=db, club=club, user=scout_u), "team_activity", {})
    assert res.rows == []
    assert "does not have access" in (res.note or "")
