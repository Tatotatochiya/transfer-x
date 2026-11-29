"""Optional sign-in (deps.get_optional_user): no token is a signed-out viewer;
a token that is sent but no longer valid is a 401, so the web app refreshes
it. Treating an expired token as signed out hid a listing's valuation from
its own club, on and off, until something else refreshed the token."""
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from jose import jwt
from sqlalchemy import select

from app.config import settings
from tests.conftest import _auth_headers, _register
from tests.test_offers import _create_player

pytestmark = pytest.mark.asyncio


def _expired_token(user_id: uuid.UUID, email: str) -> str:
    payload = {"sub": str(user_id), "email": email, "type": "access",
               "exp": datetime.now(UTC) - timedelta(minutes=1)}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


async def _listed_with_a_valuation(client: AsyncClient, db, tokens: dict) -> str:
    from app.valuation.constants import ValuationConfidence
    from app.valuation.models import PlayerValuation

    player = await _create_player(client, _auth_headers(tokens), name="Valued Man")
    db.add(PlayerValuation(
        player_id=uuid.UUID(player["id"]), fair_value=Decimal("26500000"), fair_value_low=Decimal("23400000"),
        fair_value_high=Decimal("29700000"), currency="GBP", performance_score=Decimal("60"),
        confidence=ValuationConfidence.HIGH, model_version="market-v2", league_tier=1, age_factor=Decimal("1"),
        inputs_json={},
    ))
    await db.commit()
    sale = await client.post("/sales", headers=_auth_headers(tokens),
                             json={"player_id": player["id"], "sale_type": "OPEN_TO_OFFERS"})
    assert sale.status_code == 201, sale.text
    return sale.json()["id"]


async def test_an_expired_token_is_a_401_not_a_signed_out_viewer(client: AsyncClient, db):
    from app.auth.models import User

    tokens = await _register(client, "opt_seller@test.com", club_name="Seller FC")
    sale_id = await _listed_with_a_valuation(client, db, tokens)
    user = (await db.execute(select(User).where(User.email == "opt_seller@test.com"))).scalar_one()

    expired = {"Authorization": f"Bearer {_expired_token(user.id, user.email)}"}
    r = await client.get(f"/sales/{sale_id}", headers=expired)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert (await client.get("/players/market", headers={"Authorization": "Bearer not-a-token"})).status_code == 401

    # Signed in: the valuation is there. Signed out (no token): it isn't, and that's fine.
    signed_in = await client.get(f"/sales/{sale_id}", headers=_auth_headers(tokens))
    assert signed_in.status_code == 200 and signed_in.json()["fair_value_signal"]["fair_value"] == "26500000.00"
    signed_out = await client.get(f"/sales/{sale_id}")
    assert signed_out.status_code == 200 and signed_out.json()["fair_value_signal"] is None


async def test_a_signed_out_session_or_a_deactivated_user_is_a_401(client: AsyncClient, db):
    from app.auth.models import User

    tokens = await _register(client, "opt_gone@test.com", club_name="Gone FC")
    assert (await client.get("/players/market", headers=_auth_headers(tokens))).status_code == 200
    user = (await db.execute(select(User).where(User.email == "opt_gone@test.com"))).scalar_one()
    user.is_active = False
    await db.commit()
    assert (await client.get("/players/market", headers=_auth_headers(tokens))).status_code == 401
