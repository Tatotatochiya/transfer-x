"""Canonical WorldTeam -> Club resolution, squad hygiene, and bring-in guard."""

import uuid

import pytest
from httpx import AsyncClient

from app.clubs.models import Club
from app.players.models import Player, PlayerStatus, PlayerVisibility
from app.vendor.client import VENDOR
from app.world.models import WorldTeam
from tests.conftest import _auth_headers, _register
from tests.test_deals import _get_club_id


pytestmark = pytest.mark.asyncio


async def _make_club(client: AsyncClient, db, email: str, name: str, *, playable: bool = True) -> uuid.UUID:
    tokens = await _register(client, email, club_name=name)
    cid = uuid.UUID(await _get_club_id(client, _auth_headers(tokens)))
    club = await db.get(Club, cid)
    club.playable = playable
    await db.commit()
    return cid


async def test_world_team_endpoints_resolve_playable_club_id(client: AsyncClient, db):
    chelsea_id = await _make_club(client, db, "chelsea_cc@test.com", "Chelsea", playable=True)
    relegated_id = await _make_club(client, db, "burnley_cc@test.com", "Burnley", playable=False)

    wt_chelsea = WorldTeam(vendor=VENDOR, vendor_id="49", name="Chelsea FC")
    wt_burnley = WorldTeam(vendor=VENDOR, vendor_id="44", name="Burnley")
    wt_barca = WorldTeam(vendor=VENDOR, vendor_id="529", name="Barcelona")
    db.add_all([wt_chelsea, wt_burnley, wt_barca])
    await db.flush()

    # Link a contracted player so Chelsea resolves via squad majority vote even
    # though the vendor name ("Chelsea FC") differs from Club.name ("Chelsea").
    db.add(Player(
        name="C. Palmer", position="MID", status=PlayerStatus.CONTRACTED,
        visibility=PlayerVisibility.PUBLIC, current_club_id=chelsea_id, world_team_id=wt_chelsea.id,
    ))
    db.add(Player(
        name="B. Player", position="DEF", status=PlayerStatus.CONTRACTED,
        visibility=PlayerVisibility.PUBLIC, current_club_id=relegated_id, world_team_id=wt_burnley.id,
    ))
    await db.commit()

    r1 = await client.get(f"/world/teams/by-vendor/49")
    assert r1.status_code == 200
    assert r1.json()["club_id"] == str(chelsea_id)

    r2 = await client.get(f"/world/teams/{wt_chelsea.id}")
    assert r2.status_code == 200
    assert r2.json()["club_id"] == str(chelsea_id)

    # Non-playable club (Burnley) and outside club (Barcelona) must return None.
    r3 = await client.get(f"/world/teams/{wt_burnley.id}")
    assert r3.status_code == 200
    assert r3.json()["club_id"] is None

    r4 = await client.get(f"/world/teams/{wt_barca.id}")
    assert r4.status_code == 200
    assert r4.json()["club_id"] is None

    listed = {row["id"]: row["club_id"] for row in (await client.get("/world/teams")).json()["items"]}
    assert listed[str(wt_chelsea.id)] == str(chelsea_id)
    assert listed[str(wt_burnley.id)] is None
    assert listed[str(wt_barca.id)] is None


async def test_world_team_squad_excludes_contracted_players(client: AsyncClient, db):
    chelsea_id = await _make_club(client, db, "chelsea_sq@test.com", "Chelsea", playable=True)
    wt_barca = WorldTeam(vendor=VENDOR, vendor_id="529", name="Barcelona")
    db.add(wt_barca)
    await db.flush()

    external = Player(
        name="Outside Kid", position="FWD", status=PlayerStatus.EXTERNAL,
        visibility=PlayerVisibility.PUBLIC, current_club_id=None, world_team_id=wt_barca.id,
    )
    transferred = Player(
        name="Bought On TransferEx", position="MID", status=PlayerStatus.CONTRACTED,
        visibility=PlayerVisibility.PUBLIC, current_club_id=chelsea_id, world_team_id=wt_barca.id,
    )
    db.add_all([external, transferred])
    await db.commit()

    resp = await client.get(f"/world/teams/{wt_barca.id}/players")
    assert resp.status_code == 200
    names = [p["name"] for p in resp.json()["items"]]
    assert names == ["Outside Kid"]


async def test_bring_in_rejects_external_player_at_playable_club(client: AsyncClient, db):
    buyer_tokens = await _register(client, "buyer_bi@test.com", club_name="Arsenal")
    chelsea_id = await _make_club(client, db, "chelsea_bi@test.com", "Chelsea", playable=True)

    wt_chelsea = WorldTeam(vendor=VENDOR, vendor_id="49", name="Chelsea FC")
    wt_barca = WorldTeam(vendor=VENDOR, vendor_id="529", name="Barcelona")
    db.add_all([wt_chelsea, wt_barca])
    await db.flush()

    db.add(Player(
        name="C. Palmer", position="MID", status=PlayerStatus.CONTRACTED,
        visibility=PlayerVisibility.PUBLIC, current_club_id=chelsea_id, world_team_id=wt_chelsea.id,
    ))
    emegha = Player(
        name="E. Emegha", position="FWD", status=PlayerStatus.EXTERNAL,
        visibility=PlayerVisibility.PUBLIC, current_club_id=None, world_team_id=wt_chelsea.id, team_name="Chelsea FC",
    )
    yamal = Player(
        name="L. Yamal", position="FWD", status=PlayerStatus.EXTERNAL,
        visibility=PlayerVisibility.PUBLIC, current_club_id=None, world_team_id=wt_barca.id, team_name="Barcelona",
    )
    db.add_all([emegha, yamal])
    await db.commit()

    # Playable club: blocked server-side.
    bad = await client.post(f"/players/{emegha.id}/bring-in", headers=_auth_headers(buyer_tokens))
    assert bad.status_code in (400, 409)
    assert "on TransferEx already" in bad.json()["detail"]

    # Outside club: still allowed.
    ok = await client.post(f"/players/{yamal.id}/bring-in", headers=_auth_headers(buyer_tokens))
    assert ok.status_code in (200, 201)
    assert ok.json()["team_name"] == "Barcelona"


async def test_market_detail_uses_shared_on_platform_club_resolver(client: AsyncClient, db):
    chelsea_id = await _make_club(client, db, "chelsea_md@test.com", "Chelsea", playable=True)
    relegated_id = await _make_club(client, db, "burnley_md@test.com", "Burnley", playable=False)

    wt_chelsea = WorldTeam(vendor=VENDOR, vendor_id="49", name="Chelsea FC")
    wt_burnley = WorldTeam(vendor=VENDOR, vendor_id="44", name="Burnley")
    db.add_all([wt_chelsea, wt_burnley])
    await db.flush()

    db.add(Player(
        name="C. Palmer", position="MID", status=PlayerStatus.CONTRACTED,
        visibility=PlayerVisibility.PUBLIC, current_club_id=chelsea_id, world_team_id=wt_chelsea.id,
    ))
    by_vendor = Player(
        name="E. Emegha", position="FWD", status=PlayerStatus.EXTERNAL,
        visibility=PlayerVisibility.PUBLIC, current_club_id=None, world_team_id=wt_chelsea.id, team_name="Chelsea FC",
    )
    by_name = Player(
        name="Name Only", position="DEF", status=PlayerStatus.EXTERNAL,
        visibility=PlayerVisibility.PUBLIC, current_club_id=None, world_team_id=None, team_name="chelsea",
    )
    non_playable = Player(
        name="Burnley Kid", position="MID", status=PlayerStatus.EXTERNAL,
        visibility=PlayerVisibility.PUBLIC, current_club_id=None, world_team_id=wt_burnley.id, team_name="Burnley",
    )
    db.add_all([by_vendor, by_name, non_playable])
    await db.commit()

    r1 = await client.get(f"/players/market/{by_vendor.id}")
    assert r1.status_code == 200
    assert r1.json()["on_platform_club_id"] == str(chelsea_id)

    r2 = await client.get(f"/players/market/{by_name.id}")
    assert r2.status_code == 200
    assert r2.json()["on_platform_club_id"] == str(chelsea_id)

    r3 = await client.get(f"/players/market/{non_playable.id}")
    assert r3.status_code == 200
    assert r3.json()["on_platform_club_id"] is None
    assert relegated_id is not None
