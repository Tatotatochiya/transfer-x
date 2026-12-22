"""Product decisions of 2026-12-22.

- TX-34: a bid must be half the asking price (was a quarter) to see where it
  stands against rival bids.
- TX-23: staff can enter the wage a club pays a player on loan from an outside
  club; it's held against that club's wage budget until the loan ends.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.auth.models import User
from app.clubs.models import ClubFinance
from app.players.models import Contract, Player, PlayerStatus
from tests.conftest import _auth_headers, _register
from tests.test_deals import _get_club_id
from tests.test_stage5_performance_and_small_fixes import _club_player, _world_team

pytestmark = pytest.mark.asyncio


async def test_a_bid_needs_half_the_asking_price_to_see_where_it_stands():
    from app.offers.service import is_serious_permanent_bid

    asking = Decimal("20000000")
    assert not is_serious_permanent_bid(Decimal("6000000"), asking)   # 30%: was enough before
    assert not is_serious_permanent_bid(Decimal("9999999"), asking)
    assert is_serious_permanent_bid(Decimal("10000000"), asking)      # half
    assert is_serious_permanent_bid(Decimal("1000000"), None)         # nothing to compare with
    assert not is_serious_permanent_bid(Decimal("0"), None)


def _arrival(to_club):
    async def check(db, players, today=None):
        return {players[0].id: {"kind": "loan", "case": "arrival", "open_deal": False, "moved_on": None,
                                "real_team_vendor_id": "x", "real_club": "S6 Borrowers",
                                "real_club_on_transferx_id": to_club}}
    return check


async def test_an_inbound_loans_wage_is_held_until_it_ends(client: AsyncClient, db, monkeypatch):
    from app.loans import service as loans_service
    from app.loans.models import LoanEndReason
    from app.players import real_world

    borrower = await _register(client, "pd_loan_b@test.com", club_name="PD Borrowers")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(borrower)))
    staff = (await db.execute(select(User).where(User.email == "pd_loan_b@test.com"))).scalar_one()
    home = await _world_team(db, "PD Home Club")
    p = Player(name="PD Loanee", position="FWD", status=PlayerStatus.EXTERNAL, world_team_id=home.id,
               team_name="PD Home Club")
    db.add(p)
    await db.commit()
    fin = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club_id))).scalar_one()
    before = fin.wage_reserved_weekly

    monkeypatch.setattr(real_world, "check", _arrival(str(club_id)))
    await real_world.record_loan(db, staff, p.id, reason="Season-long loan", end_date=date.today() + timedelta(days=120),
                                 loanee_wage_weekly=Decimal("40000"))
    await db.commit()
    await db.refresh(fin)
    assert fin.wage_reserved_weekly - before == Decimal("40000")
    contract = (await db.execute(select(Contract).where(Contract.player_id == p.id, Contract.is_active.is_(True)))).scalar_one()
    assert contract.wage_weekly == Decimal("40000") and contract.club_id == club_id

    loan = await loans_service.get_active_loan(db, p.id)
    await loans_service.end_loan(db, loan, reason=LoanEndReason.EXPIRED)
    await db.commit()
    await db.refresh(fin)
    assert fin.wage_reserved_weekly == before


async def test_a_wage_is_only_for_a_loan_in_from_outside(client: AsyncClient, db, monkeypatch):
    from app.players import real_world

    owner = await _register(client, "pd_loan_o@test.com", club_name="PD Lenders")
    other = await _register(client, "pd_loan_x@test.com", club_name="PD Others")
    owner_club = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))
    other_club = await _get_club_id(client, _auth_headers(other))
    staff = (await db.execute(select(User).where(User.email == "pd_loan_o@test.com"))).scalar_one()
    mine = await _club_player(db, owner_club, "PD Mine")

    async def departure(db, players, today=None):
        return {players[0].id: {"kind": "loan", "case": "departure", "open_deal": False, "moved_on": None,
                                "real_team_vendor_id": "x", "real_club": "PD Others",
                                "real_club_on_transferx_id": other_club}}

    monkeypatch.setattr(real_world, "check", departure)
    with pytest.raises(ValueError, match="only for a loan in from an outside club"):
        await real_world.record_loan(db, staff, mine.id, reason="test", end_date=date(2028, 6, 30),
                                     loanee_wage_weekly=Decimal("10000"))
