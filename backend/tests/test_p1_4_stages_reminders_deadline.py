"""Regression tests for P1.4:
- D3: unilateral club collapse blocked at CONFIRMED (PENDING_COMPLETION) with 403;
  staff override still collapses cleanly
- D4: non-mandated accepted offers land directly in PERSONAL_TERMS (mandated in AGENT_NEGOTIATION)
- Silent-agent reminders include invited agents via AgentDealInvitation
- Collapsing a loan-conversion deal clears PlayerLoan.conversion_deal_id
- Deadline Day evaluates outgoing (SELLING) transfers against the buying club's country window
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.clubs.models import Club
from app.deals.models import Deal, DealStage, DealStatus, DealType
from app.deadline import service as deadline_service
from app.loans.models import LoanStatus, PlayerLoan
from app.reminders import service as reminders_service
from app.transfer_window.models import TransferWindow
from tests.conftest import _auth_headers, _register
from tests.test_agent_negotiation import _setup_invited_deal
from tests.test_deals import _create_deal_via_offer, _create_player_for_seller, _get_club_id, _give_budget, _make_superuser

pytestmark = pytest.mark.asyncio


async def test_d3_blocks_club_collapse_at_confirmed_and_clears_loan_conversion_on_collapse(client: AsyncClient, db):
    seller = await _register(client, "p14_d3_s@test.com", club_name="D3 Seller FC")
    buyer = await _register(client, "p14_d3_b@test.com", club_name="D3 Buyer FC")
    await _give_budget(db)

    deal = await _create_deal_via_offer(client, buyer, seller, db, fee=5_000_000)
    # D4: non-mandated accepted offer lands directly in PERSONAL_TERMS
    assert deal["stage"] == "PERSONAL_TERMS"

    deal_row = (await db.execute(select(Deal).where(Deal.id == uuid.UUID(deal["id"])))).scalar_one()
    deal_uuid = deal_row.id
    buyer_id = deal_row.buyer_club_id
    seller_id = deal_row.seller_club_id
    player_id = deal_row.player_id
    deal_row.stage = DealStage.CONFIRMED
    deal_row.status = DealStatus.PENDING_COMPLETION
    await db.commit()

    # Neither buyer nor seller may unilaterally collapse at CONFIRMED (403)
    assert (await client.post(f"/deals/{deal['id']}/collapse", json={"reason": "Cold feet"}, headers=_auth_headers(buyer))).status_code == 403
    assert (await client.post(f"/deals/{deal['id']}/collapse", json={"reason": "Changed mind"}, headers=_auth_headers(seller))).status_code == 403

    # Link a loan conversion_deal_id and collapse via staff override -> conversion_deal_id cleared
    loan_deal = Deal(
        buyer_club_id=buyer_id,
        seller_club_id=seller_id,
        player_id=player_id,
        agreed_fee=Decimal("0"),
        deal_type=DealType.LOAN,
        status=DealStatus.COMPLETED,
        stage=DealStage.COMPLETED,
    )
    db.add(loan_deal)
    await db.flush()
    loan = PlayerLoan(
        player_id=player_id,
        deal_id=loan_deal.id,
        parent_club_id=seller_id,
        loanee_club_id=buyer_id,
        start_date=date.today() - timedelta(days=30),
        end_date=date.today() + timedelta(days=30),
        option_to_buy=Decimal("5000000"),
        status=LoanStatus.ACTIVE,
        conversion_deal_id=deal_uuid,
    )
    db.add(loan)
    await db.commit()

    await _make_superuser(db)
    staff_col = await client.post(
        f"/deals/{deal['id']}/staff/collapse",
        headers=_auth_headers(buyer),
    )
    assert staff_col.status_code == 200, staff_col.text
    await db.refresh(loan)
    assert loan.conversion_deal_id is None


async def test_silent_invited_agent_is_holder_for_reminders(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    deal_id = uuid.UUID(ctx["deal_id"])

    subject = await reminders_service.load_subject(db, "deal", deal_id)
    assert subject is not None
    assert len(subject.agent_ids) == 1

    holders = await reminders_service.holders(db, subject)
    assert len(holders) == 1
    assert holders[0].kind == "agent"
    assert holders[0].move_key == "deal:AGENT_NEGOTIATION:propose-commission"


async def test_deadline_day_evaluates_outgoing_sale_against_buying_clubs_window(client: AsyncClient, db):
    seller = await _register(client, "p14_dl_s@test.com", club_name="England Seller DL")
    buyer = await _register(client, "p14_dl_b@test.com", club_name="Turkey Buyer DL")
    await _give_budget(db)

    seller_id = uuid.UUID(await _get_club_id(client, _auth_headers(seller)))
    buyer_id = uuid.UUID(await _get_club_id(client, _auth_headers(buyer)))

    s_club = (await db.execute(select(Club).where(Club.id == seller_id))).scalar_one()
    b_club = (await db.execute(select(Club).where(Club.id == buyer_id))).scalar_one()
    s_club.country = "England"
    b_club.country = "Turkey"

    now = datetime.now(timezone.utc)
    # England window closes in 2 hours (would mark at_risk if wrongly used!),
    # while Turkey's window stays open for 120 hours (plenty of time).
    db.add(TransferWindow(
        name="England Summer",
        country="England",
        opens_at=now - timedelta(days=10),
        closes_at=now + timedelta(hours=2),
    ))
    db.add(TransferWindow(
        name="Turkey Summer",
        country="Turkey",
        opens_at=now - timedelta(days=10),
        closes_at=now + timedelta(hours=120),
    ))
    await db.commit()

    await _create_deal_via_offer(client, buyer, seller, db, fee=4_000_000)

    board = await deadline_service.board(db, seller_id, now=now)
    assert len(board["items"]) == 1
    item = board["items"][0]
    assert item["side"] == "SELLING"
    assert item["at_risk"] is False
    assert item["window_hours_left"] is not None and item["window_hours_left"] > 100
