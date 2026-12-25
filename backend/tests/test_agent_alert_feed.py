"""Review R-16: the agent's home listed 100 equal contract alerts."""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.test_agent_negotiation import _headers, _register_agent

pytestmark = pytest.mark.asyncio


async def _agent(client: AsyncClient, db, email: str):
    from app.auth.models import AgentProfile, User

    tokens = await _register_agent(client, email)
    profile = (await db.execute(
        select(AgentProfile).join(User, User.id == AgentProfile.user_id).where(User.email == email))).scalar_one()
    return tokens, profile


async def _client_of(db, profile, name: str, *, ends_in: int | None, value: int | None = None, **mandate):
    from app.mandates.models import Mandate
    from app.players.models import Player

    player = Player(name=name, contract_expiry=date.today() + timedelta(days=ends_in) if ends_in is not None else None,
                    market_value=Decimal(value) if value else None)
    db.add(player)
    await db.flush()
    m = Mandate(agent_id=profile.id, player_id=player.id, **mandate)
    db.add(m)
    await db.commit()
    return player, m


async def _notices(db, profile):
    from app.notifications.models import Notification, NotificationType

    return list((await db.execute(select(Notification).where(
        Notification.recipient_user_id == profile.user_id, Notification.type == NotificationType.CLIENT_ALERT))).scalars())


async def test_the_feed_shows_each_client_once_soonest_first_with_his_value(client: AsyncClient, db):
    from app.mandates.alerts_service import check_and_create_alerts
    from app.mandates.models import ClientAlert

    tokens, profile = await _agent(client, db, "feed@alerts-example.com")
    await _client_of(db, profile, "Later", ends_in=300, value=9_000_000)
    soon, _ = await _client_of(db, profile, "Soon", ends_in=20, value=2_000_000)
    await check_and_create_alerts(db)
    # Last month's alert for the same client.
    old = (await db.execute(select(ClientAlert).where(ClientAlert.player_id == soon.id))).scalar_one()
    old.created_at = datetime.now(timezone.utc) - timedelta(days=31)
    await db.commit()
    await check_and_create_alerts(db)
    await db.commit()

    got = (await client.get("/agents/me/alerts", headers=_headers(tokens))).json()
    assert [a["player_name"] for a in got] == ["Soon", "Later"]
    assert got[0]["contract_expiry"] == soon.contract_expiry.isoformat()
    assert Decimal(got[0]["value"]) == 2_000_000
    assert "leverage" not in got[0]["message"]


async def test_the_feed_drops_what_no_longer_holds(client: AsyncClient, db):
    from app.mandates.alerts_service import check_and_create_alerts
    from app.mandates.models import AlertSeverity, AlertType, ClientAlert, MandateStatus

    tokens, profile = await _agent(client, db, "stale@alerts-example.com")
    renewed, _ = await _client_of(db, profile, "Renewed", ends_in=60)
    _, left = await _client_of(db, profile, "Left", ends_in=60)
    _, muted = await _client_of(db, profile, "Muted", ends_in=60)
    stays, m = await _client_of(db, profile, "Stays", ends_in=60)
    await check_and_create_alerts(db)
    renewed.contract_expiry = date.today() + timedelta(days=1500)
    left.status = MandateStatus.REVOKED
    muted.alert_contract_expiry_enabled = False
    # A club that scouted him in confidence is never named to his agent.
    db.add(ClientAlert(mandate_id=m.id, agent_id=profile.id, player_id=stays.id, alert_type=AlertType.CLUB_INTEREST,
                       severity=AlertSeverity.GREEN, message="Rival FC shortlisted him", context={}))
    await db.commit()

    r = await client.get("/agents/me/alerts", headers=_headers(tokens))
    assert [a["player_name"] for a in r.json()] == ["Stays"]
    assert "Rival FC" not in r.text


async def test_a_big_roster_gets_one_notification_not_one_each(client: AsyncClient, db):
    from app.mandates.alerts_service import check_and_create_alerts

    _, big = await _agent(client, db, "big@alerts-example.com")
    _, small = await _agent(client, db, "small@alerts-example.com")
    for i in range(5):
        await _client_of(db, big, f"Big {i}", ends_in=30 if i == 0 else 200)
    p, m = await _client_of(db, small, "Only One", ends_in=200)
    assert await check_and_create_alerts(db) == 6
    await db.commit()

    [digest] = await _notices(db, big)
    assert digest.message == "5 of your clients' contracts are running down. 1 ends within 3 months."
    assert digest.link == "/agent/dashboard"
    [single] = await _notices(db, small)
    assert single.message.startswith("Only One's contract ends on ") and single.link == f"/agent/clients/{m.id}"
    assert uuid.UUID(str(single.related_player_id)) == p.id
