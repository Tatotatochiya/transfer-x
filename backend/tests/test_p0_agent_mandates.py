"""Regression tests for P0.2: agent invite-only registration, mandate confirmation
(TRA-144), verification trust boundaries, and roster import guards."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import settings
from tests.conftest import _auth_headers, _register
from tests.test_agent_negotiation import _register_agent
from tests.test_deals import _get_club_id, _register_player_account

pytestmark = pytest.mark.asyncio


async def test_agent_self_registration_blocked_when_flag_off(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "allow_agent_self_registration", False)
    resp = await client.post("/auth/register", json={
        "email": "blocked_agent@agency.com",
        "password": "password123",
        "user_type": "AGENT",
        "display_name": "Rogue Agent",
        "agency_name": "Rogue Sports",
        "country": "England",
    })
    assert resp.status_code == 403
    assert "invitation" in resp.json()["detail"].lower()


async def test_mandate_starts_pending_and_requires_confirmation(client: AsyncClient, db, monkeypatch):
    from app.players.models import Player

    monkeypatch.setattr(settings, "mandate_requires_confirmation", True)
    club = await _register(client, "p02_club@clubs-example.com", club_name="Mandate FC")
    rival = await _register(client, "p02_rival@clubs-example.com", club_name="Rival Mandate FC")
    player = (await client.post("/players", json={"name": "Confirm Me", "position": "FWD"}, headers=_auth_headers(club))).json()
    player_tokens = await _register_player_account(client, "p02_player@players.com", player["id"])
    agent = await _register_agent(client, "p02_agent@agency.com")

    create_resp = await client.post(
        "/mandates/",
        json={"player_id": player["id"], "exclusive": True},
        headers=_auth_headers(agent),
    )
    assert create_resp.status_code == 201, create_resp.text
    mandate = create_resp.json()
    assert mandate["status"] == "PENDING"

    # Player.agent_id must NOT be overwritten while PENDING
    row = await db.get(Player, uuid.UUID(player["id"]))
    assert row.agent_id is None

    # Rival club cannot see or confirm a PENDING mandate
    assert (await client.get(f"/players/{player['id']}/representation", headers=_auth_headers(rival))).json() == []
    rival_confirm = await client.post(
        f"/players/{player['id']}/representation/{mandate['id']}/confirm",
        headers=_auth_headers(rival),
    )
    assert rival_confirm.status_code == 403

    # The agent who proposed it cannot self-confirm
    self_confirm = await client.post(
        f"/players/{player['id']}/representation/{mandate['id']}/confirm",
        headers=_auth_headers(agent),
    )
    assert self_confirm.status_code == 403

    # Player sees the PENDING mandate with agent name and confirms it
    player_rep = (await client.get(f"/players/{player['id']}/representation", headers=_auth_headers(player_tokens))).json()
    assert len(player_rep) == 1 and player_rep[0]["status"] == "PENDING" and player_rep[0]["agent_name"]

    confirm_resp = await client.post(
        f"/players/{player['id']}/representation/{mandate['id']}/confirm",
        headers=_auth_headers(player_tokens),
    )
    assert confirm_resp.status_code == 200, confirm_resp.text
    assert confirm_resp.json()["status"] == "ACTIVE"

    await db.refresh(row)
    assert row.agent_id is not None


async def test_player_can_decline_pending_mandate(client: AsyncClient, db, monkeypatch):
    monkeypatch.setattr(settings, "mandate_requires_confirmation", True)
    club = await _register(client, "p02_dec_club@clubs-example.com", club_name="Decline Mandate FC")
    player = (await client.post("/players", json={"name": "Decline Me", "position": "MID"}, headers=_auth_headers(club))).json()
    player_tokens = await _register_player_account(client, "p02_dec_player@players.com", player["id"])
    agent = await _register_agent(client, "p02_dec_agent@agency.com")

    mandate = (await client.post(
        "/mandates/",
        json={"player_id": player["id"], "exclusive": True},
        headers=_auth_headers(agent),
    )).json()
    assert mandate["status"] == "PENDING"

    revoke = await client.post(
        f"/players/{player['id']}/representation/{mandate['id']}/revoke",
        headers=_auth_headers(player_tokens),
    )
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["status"] == "REVOKED"


async def test_invited_club_auto_verified_and_unverified_agent_cannot_verify_free_agent(client: AsyncClient, db):
    from app.auth.models import PlayerProfile, User
    from app.clubs.models import Club
    from app.clubs.service import create_club_invitation, create_player_invitation
    from app.players.models import Player, PlayerStatus

    staff = await _register(client, "p02_staff@admin.com", club_name="Staff")
    staff_user = (await db.execute(select(User).where(User.email == "p02_staff@admin.com"))).scalar_one()
    staff_user.is_superuser = True
    await db.commit()

    # Club invited by TransferEx staff is automatically verified
    _inv, raw_club_token = await create_club_invitation(
        db, email="p02_invited@clubs-example.com", club_name="Invited Verified FC", invited_by_user_id=staff_user.id,
    )
    await db.commit()
    join_resp = await client.post(f"/auth/club-invitations/{raw_club_token}/accept", json={"password": "password123"})
    assert join_resp.status_code == 201, join_resp.text
    club = (await db.execute(select(Club).where(Club.name == "Invited Verified FC"))).scalar_one()
    assert club.verified is True

    # Unverified agent inviting a free agent does NOT auto-mint a verified player badge
    agent = await _register_agent(client, "p02_unverified@agency.com")
    agent_id = uuid.UUID((await client.get("/agents/me", headers=_auth_headers(agent))).json()["id"])
    free_agent = Player(name="Free Runner", position="FWD", status=PlayerStatus.FREE_AGENT)
    db.add(free_agent)
    await db.flush()
    await db.commit()
    m = await client.post("/mandates/", json={"player_id": str(free_agent.id), "exclusive": True}, headers=_auth_headers(agent))
    assert m.status_code == 201, m.text
    _pinv, raw_p_token = await create_player_invitation(
        db, player_id=free_agent.id, email="p02_fa@players.com", agent_id=agent_id, invited_by_user_id=staff_user.id,
    )
    await db.commit()
    p_join = await client.post(f"/auth/player-invitations/{raw_p_token}/accept", json={"password": "password123"})
    assert p_join.status_code == 201, p_join.text
    pp = (await db.execute(select(PlayerProfile).where(PlayerProfile.player_id == free_agent.id))).scalar_one()
    assert pp.verified is False


async def test_unverified_agent_cannot_create_global_players_via_roster_import(client: AsyncClient, db):
    from app.auth.models import AgentProfile
    from app.players.models import Player

    agent = await _register_agent(client, "p02_roster@agency.com")
    resp = await client.post(
        "/agents/me/roster/import",
        json={"rows": [{"action": "create", "name": "Fake Global Player", "position": "FWD"}]},
        headers=_auth_headers(agent),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["created"] == 0 and data["skipped"] == 1
    assert any("verified" in e.lower() for e in data["errors"])
    assert (await db.execute(select(Player).where(Player.name == "Fake Global Player"))).scalar_one_or_none() is None

    # Once verified, creating players works
    agent_profile = (await db.execute(select(AgentProfile))).scalars().all()[-1]
    agent_profile.verified = True
    await db.commit()
    resp2 = await client.post(
        "/agents/me/roster/import",
        json={"rows": [{"action": "create", "name": "Verified Global Player", "position": "FWD"}]},
        headers=_auth_headers(agent),
    )
    assert resp2.status_code == 200, resp2.text
    assert resp2.json()["created"] == 1
