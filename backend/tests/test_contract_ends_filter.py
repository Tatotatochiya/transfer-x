"""Browse players' "Contract ends within": the same date the player page shows,
in calendar months."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.common.dates import add_months
from app.players.models import Contract, Player, PlayerPosition, PlayerStatus
from tests.conftest import _auth_headers, _register

TODAY = date.today()


@pytest.fixture
async def club(client):
    import uuid

    headers = _auth_headers(await _register(client, "cef@test.com", club_name="Meridian"))
    return headers, uuid.UUID((await client.get("/clubs/me", headers=headers)).json()["id"])


async def _player(db, club, name, *, ends=None, imported=None):
    p = Player(name=name, position=PlayerPosition.DEF, status=PlayerStatus.CONTRACTED, current_club_id=club[1], contract_expiry=imported)
    db.add(p)
    await db.flush()
    db.add(Contract(player_id=p.id, club_id=club[1], is_active=True, end_date=ends, wage_weekly=Decimal(1000)))
    await db.commit()
    return p


async def _found(client, months, headers=None) -> list[str]:
    r = await client.get("/players/market", params={"contract_expiry_within_months": months}, headers=headers or {})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == len(r.json()["items"])
    return [p["name"] for p in r.json()["items"]]


async def test_months_are_calendar_months(client, db, club):
    end = add_months(TODAY, 6)
    await _player(db, club, "Last day", ends=end)
    await _player(db, club, "A day late", ends=end + timedelta(days=1))
    await _player(db, club, "Already ended", ends=TODAY - timedelta(days=1))
    await _player(db, club, "Not known")
    assert await _found(client, 6, club[0]) == ["Last day"]


async def test_the_contract_here_comes_before_the_imported_date(client, db, club):
    soon, later = TODAY + timedelta(days=60), TODAY + timedelta(days=900)
    await _player(db, club, "Both, here soon", ends=soon, imported=later)
    await _player(db, club, "Both, here later", ends=later, imported=soon)
    await _player(db, club, "Imported only", imported=soon)
    assert await _found(client, 6, club[0]) == ["Both, here soon", "Imported only"]


async def test_a_visitor_filters_only_by_what_they_can_see(client, db, club):
    soon = TODAY + timedelta(days=60)
    await _player(db, club, "Contract here", ends=soon)
    await _player(db, club, "Imported", imported=soon)
    assert await _found(client, 6) == ["Imported"]


async def test_a_loan_ending_isnt_his_contract_ending(client, db, club):
    from app.loans.models import LoanStatus, PlayerLoan

    p = await _player(db, club, "Borrowed", ends=TODAY + timedelta(days=60))
    db.add(PlayerLoan(player_id=p.id, loanee_club_id=club[1], status=LoanStatus.ACTIVE, start_date=TODAY, end_date=TODAY + timedelta(days=60)))
    await db.commit()
    assert await _found(client, 6, club[0]) == []
