"""Asking TransferEx to bring an outside club in (world/bring_in.py): a club
records its interest from a player's page; staff see the demand per club.
Only the asking club and staff ever see a request."""
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.conftest import _auth_headers, _register
from tests.test_offers import _create_player

pytestmark = pytest.mark.asyncio


async def _outside(db, name: str, team_name: str = "Wigan Athletic"):
    from app.players.models import Player, PlayerStatus
    from app.world.models import WorldTeam

    team = (await db.execute(select(WorldTeam).where(WorldTeam.name == team_name))).scalar_one_or_none()
    if team is None:
        team = WorldTeam(vendor="api-football", vendor_id=f"bi-{team_name}", name=team_name,
                         league_name="League One", country="England")
        db.add(team)
        await db.flush()
    player = Player(name=name, position="MID", status=PlayerStatus.EXTERNAL, world_team_id=team.id, team_name=team_name)
    db.add(player)
    await db.commit()
    return player


async def _admin(client, db) -> dict:
    from app.auth.models import User

    tokens = await _register(client, "staff@bi-example.com", club_name="Staff FC")
    user = (await db.execute(select(User).where(User.email == "staff@bi-example.com"))).scalar_one()
    user.is_superuser = True
    await db.commit()
    return tokens


async def test_a_club_asks_once_and_only_it_sees_the_request(client: AsyncClient, db):
    from app.audit.models import AuditEvent

    buyer = await _register(client, "bi_buyer@test.com", club_name="Buyer FC")
    rival = await _register(client, "bi_rival@test.com", club_name="Rival FC")
    player = await _outside(db, "Third Tier Talent")
    url = f"/players/{player.id}/bring-in"

    assert (await client.get(url, headers=_auth_headers(buyer))).json() is None
    first = await client.post(url, headers=_auth_headers(buyer))
    assert first.status_code == 201, first.text
    assert first.json()["team_name"] == "Wigan Athletic"
    again = await client.post(url, headers=_auth_headers(buyer))
    assert again.status_code == 200 and again.json()["requested_at"] == first.json()["requested_at"]

    assert (await client.get(url, headers=_auth_headers(buyer))).json()["team_name"] == "Wigan Athletic"
    assert (await client.get(url, headers=_auth_headers(rival))).json() is None  # confidential
    events = (await db.execute(select(AuditEvent).where(AuditEvent.action == "BRING_IN_REQUESTED"))).scalars().all()
    assert len(events) == 1


async def test_only_a_player_at_an_outside_club_can_be_asked_about(client: AsyncClient, db):
    from app.players.models import Player, PlayerStatus

    buyer = await _register(client, "bi_b2@test.com", club_name="Buyer Two")
    owner = await _register(client, "bi_owner@test.com", club_name="Owner FC")
    ours = await _create_player(client, _auth_headers(owner), name="On TransferEx")
    r = await client.post(f"/players/{ours['id']}/bring-in", headers=_auth_headers(buyer))
    assert r.status_code == 400 and "on TransferEx already" in r.json()["detail"]

    nowhere = Player(name="Unknown Club", position="MID", status=PlayerStatus.EXTERNAL, team_name="Somewhere")
    db.add(nowhere)
    await db.commit()
    r = await client.post(f"/players/{nowhere.id}/bring-in", headers=_auth_headers(buyer))
    assert r.status_code == 400 and "don't know which club" in r.json()["detail"]


async def test_a_club_not_taking_part_this_season_cant_ask(client: AsyncClient, db):
    from app.clubs.models import Club

    down = await _register(client, "bi_down@test.com", club_name="Down FC")
    club = (await db.execute(select(Club).where(Club.name == "Down FC"))).scalar_one()
    club.playable = False
    await db.commit()
    player = await _outside(db, "Wanted Man")
    assert (await client.post(f"/players/{player.id}/bring-in", headers=_auth_headers(down))).status_code == 403


async def test_staff_see_the_demand_for_each_outside_club(client: AsyncClient, db):
    a = await _register(client, "bi_a@test.com", club_name="Alpha FC")
    b = await _register(client, "bi_b@test.com", club_name="Bravo FC")
    one, two = await _outside(db, "Winger One"), await _outside(db, "Striker Two")
    other = await _outside(db, "Keeper Three", team_name="Notts County")
    for tokens, player in ((a, one), (a, two), (b, one), (b, other)):
        assert (await client.post(f"/players/{player.id}/bring-in", headers=_auth_headers(tokens))).status_code == 201

    admin = await _admin(client, db)
    rows = (await client.get("/admin/bring-in-requests", headers=_auth_headers(admin))).json()
    assert [(r["name"], r["clubs"], r["requests"]) for r in rows] == [
        ("Wigan Athletic", ["Alpha FC", "Bravo FC"], 3),
        ("Notts County", ["Bravo FC"], 1),
    ]
    assert rows[0]["players"] == ["Striker Two", "Winger One"] and rows[0]["on_transferx"] is False
    assert (await client.get("/admin/bring-in-requests", headers=_auth_headers(a))).status_code == 403
