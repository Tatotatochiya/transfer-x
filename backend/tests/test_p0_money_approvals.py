"""Regression tests for P0.4: approval bypass closures, instalment & clause
reconciliation (CR #11/#12), loan conversion budget checks, sell-on scoping
(CR #13), cancelled commissions on collapse (CR #18), and counter-reply notifications."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.agents.models import AgentCommission, CommissionStatus
from app.clubs.models import ClubFinance
from app.notifications.models import Notification, NotificationType
from tests.conftest import _auth_headers, _register
from tests.test_agent_negotiation import _setup_invited_deal
from tests.test_capabilities import _create_staff
from tests.test_deals import _create_deal_via_offer, _create_player_for_seller, _get_club_id, _give_budget, _make_superuser, _staff_complete

pytestmark = pytest.mark.asyncio


async def _set_threshold(client: AsyncClient, owner_tokens: dict, amount: int):
    r = await client.patch(
        "/clubs/me/approval-policy",
        json={"approval_threshold": amount},
        headers=_auth_headers(owner_tokens),
    )
    assert r.status_code == 200, r.text


async def test_manager_cannot_bypass_approval_threshold_via_improve_counter_or_release_clause(client: AsyncClient, db):
    seller = await _register(client, "p04_app_s@clubs-example.com", club_name="Threshold Seller FC")
    buyer = await _register(client, "p04_app_b@clubs-example.com", club_name="Threshold Buyer FC")
    await _give_budget(db)
    await _set_threshold(client, buyer, 5_000_000)
    manager = await _create_staff(client, db, _auth_headers(buyer), "p04_mgr@clubs-example.com", "MANAGER")

    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    await client.post(
        f"/players/{player['id']}/contracts",
        json={
            "club_id": seller_club_id,
            "start_date": "2024-07-01",
            "end_date": "2028-06-30",
            "wage_weekly": 40_000,
            "release_clause": 20_000_000,
        },
        headers=_auth_headers(seller),
    )

    # 1. Manager starts under threshold (£1m) -> executes directly
    o1 = await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 1_000_000},
        headers=_auth_headers(manager),
    )
    assert o1.status_code == 201, o1.text
    offer_id = o1.json()["id"]

    # 2. Manager tries to improve to £12m -> captured as PENDING_APPROVAL (202)
    imp = await client.post(
        f"/offers/{offer_id}/improve",
        json={"fee_amount": 12_000_000},
        headers=_auth_headers(manager),
    )
    assert imp.status_code == 202, imp.text
    assert imp.json()["status"] == "PENDING_APPROVAL"
    imp_approval_id = imp.json()["approval_id"]

    # Owner approves -> offer fee updates to £12m
    app_resp = await client.post(f"/clubs/me/approvals/{imp_approval_id}/approve", headers=_auth_headers(buyer))
    assert app_resp.status_code == 200 and app_resp.json()["status"] == "APPROVED_EXECUTED", app_resp.text
    refreshed = (await client.get(f"/offers/{offer_id}", headers=_auth_headers(buyer))).json()
    assert Decimal(str(refreshed["fee_amount"])) == Decimal("12000000")

    # 3. Seller counters at £15m; manager counters back at £14m -> captured as PENDING_APPROVAL (202)
    assert (await client.post(
        f"/offers/{offer_id}/counter", json={"fee_amount": 15_000_000}, headers=_auth_headers(seller),
    )).status_code == 200
    ctr = await client.post(
        f"/offers/{offer_id}/counter", json={"fee_amount": 14_000_000}, headers=_auth_headers(manager),
    )
    assert ctr.status_code == 202, ctr.text
    assert ctr.json()["status"] == "PENDING_APPROVAL"

    # 4. Manager tries to trigger £20m release clause on another player -> captured as PENDING_APPROVAL (202)
    p2 = await _create_player_for_seller(client, _auth_headers(seller))
    await client.post(
        f"/players/{p2['id']}/contracts",
        json={
            "club_id": seller_club_id,
            "start_date": "2024-07-01",
            "end_date": "2028-06-30",
            "wage_weekly": 40_000,
            "release_clause": 20_000_000,
        },
        headers=_auth_headers(seller),
    )
    rc = await client.post(f"/players/{p2['id']}/trigger-release-clause", headers=_auth_headers(manager))
    assert rc.status_code == 202, rc.text
    assert rc.json()["status"] == "PENDING_APPROVAL"
    rc_approval_id = rc.json()["approval_id"]

    rc_app = await client.post(f"/clubs/me/approvals/{rc_approval_id}/approve", headers=_auth_headers(buyer))
    assert rc_app.status_code == 200 and rc_app.json()["status"] == "APPROVED_EXECUTED", rc_app.text


async def test_instalments_stay_committed_until_paid_and_require_completed_deal(client: AsyncClient, db):
    seller = await _register(client, "p04_inst_s@clubs-example.com", club_name="Inst Seller FC")
    buyer = await _register(client, "p04_inst_b@clubs-example.com", club_name="Inst Buyer FC")
    await _give_budget(db)

    deal = await _create_deal_via_offer(
        client, buyer, seller, db, fee=5_000_000,
        instalments=[
            {"due_date": "2027-08-01", "amount": 2_000_000},
            {"due_date": "2027-12-01", "amount": 3_000_000},
        ],
        clauses=[{"clause_type": "APPEARANCES", "trigger_description": "20 apps", "amount": 500_000}],
    )
    buy_h = _auth_headers(buyer)
    instalments = (await client.get(f"/deals/{deal['id']}/instalments", headers=buy_h)).json()
    clauses = (await client.get(f"/deals/{deal['id']}/clauses", headers=buy_h)).json()

    # CR #12: Cannot mark instalment paid or update clause before COMPLETED
    assert (await client.patch(f"/deals/{deal['id']}/instalments/{instalments[0]['id']}/paid", headers=buy_h)).status_code == 400
    assert (await client.patch(
        f"/deals/{deal['id']}/clauses/{clauses[0]['id']}/status", json={"status": "TRIGGERED"}, headers=buy_h,
    )).status_code == 400

    # Complete the deal
    await _make_superuser(db)
    await _staff_complete(client, deal["id"], buy_h)

    # CR #11: Full £5m remains in transfer_committed (not released!), transfer_spent is £0
    fin_after = (await client.get("/clubs/me", headers=buy_h)).json()["finance"]
    assert Decimal(str(fin_after["transfer_committed"])) == Decimal("5000000")
    assert Decimal(str(fin_after["transfer_spent"])) == Decimal("0")

    # Pay first instalment (£2m) -> committed drops to £3m, spent rises to £2m
    assert (await client.patch(f"/deals/{deal['id']}/instalments/{instalments[0]['id']}/paid", headers=buy_h)).status_code == 200
    fin_paid1 = (await client.get("/clubs/me", headers=buy_h)).json()["finance"]
    assert Decimal(str(fin_paid1["transfer_committed"])) == Decimal("3000000")
    assert Decimal(str(fin_paid1["transfer_spent"])) == Decimal("2000000")

    # Clauses move forward only: PENDING -> TRIGGERED -> PAID, never back to PENDING
    cid = clauses[0]["id"]
    assert (await client.patch(f"/deals/{deal['id']}/clauses/{cid}/status", json={"status": "TRIGGERED"}, headers=buy_h)).status_code == 200
    assert (await client.patch(f"/deals/{deal['id']}/clauses/{cid}/status", json={"status": "PAID"}, headers=buy_h)).status_code == 200
    assert (await client.patch(f"/deals/{deal['id']}/clauses/{cid}/status", json={"status": "PENDING"}, headers=buy_h)).status_code == 400


async def test_improve_offer_rejects_fee_change_when_instalments_exist(client: AsyncClient, db):
    seller = await _register(client, "p04_impr_s@clubs-example.com", club_name="Impr Seller FC")
    buyer = await _register(client, "p04_impr_b@clubs-example.com", club_name="Impr Buyer FC")
    await _give_budget(db)

    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    offer = (await client.post(
        "/offers",
        json={
            "player_id": player["id"],
            "to_club_id": seller_club_id,
            "fee_amount": 10_000_000,
            "instalments": [
                {"due_date": "2027-07-01", "amount": 5_000_000},
                {"due_date": "2028-07-01", "amount": 5_000_000},
            ],
        },
        headers=_auth_headers(buyer),
    )).json()

    resp = await client.post(
        f"/offers/{offer['id']}/improve",
        json={"fee_amount": 12_000_000},
        headers=_auth_headers(buyer),
    )
    assert resp.status_code == 400
    assert "instalment" in resp.json()["detail"].lower()


async def test_loan_conversion_checks_affordability_and_preserves_other_reservations(client: AsyncClient, db):
    from app.deals.models import Deal, DealStage, DealStatus, DealType
    from app.loans.models import LoanStatus, PlayerLoan
    from app.loans.service import _start_conversion
    from app.players.models import Player

    parent = await _register(client, "p04_loan_p@clubs-example.com", club_name="Loan Parent FC")
    loanee = await _register(client, "p04_loan_l@clubs-example.com", club_name="Loanee FC")
    loanee_club_id = uuid.UUID(await _get_club_id(client, _auth_headers(loanee)))
    parent_club_id = uuid.UUID(await _get_club_id(client, _auth_headers(parent)))

    # Give loanee £10m budget and reserve £8m on an unrelated offer (only £2m free)
    fin = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == loanee_club_id))).scalar_one()
    fin.transfer_budget_total = Decimal("10000000")
    fin.transfer_reserved = Decimal("8000000")
    await db.commit()

    player = await _create_player_for_seller(client, _auth_headers(parent))
    player_id = uuid.UUID(player["id"])
    player_obj = (await db.execute(select(Player).where(Player.id == player_id))).scalar_one()

    loan_deal = Deal(
        buyer_club_id=loanee_club_id,
        seller_club_id=parent_club_id,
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
        parent_club_id=parent_club_id,
        loanee_club_id=loanee_club_id,
        start_date=date.today() - timedelta(days=90),
        end_date=date.today() + timedelta(days=30),
        option_to_buy=Decimal("5000000"),
        obligation_to_buy=False,
        status=LoanStatus.ACTIVE,
    )
    db.add(loan)
    await db.commit()

    # £5m option exceeds £2m remaining -> must raise ValueError and leave £8m reserved intact
    with pytest.raises(ValueError, match="Insufficient transfer budget"):
        await _start_conversion(db, loan, player=player_obj)
    await db.rollback()

    fin = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == loanee_club_id))).scalar_one()
    assert fin.transfer_reserved == Decimal("8000000")


async def test_collapsed_deal_cancels_commission(client: AsyncClient, db):
    # Collapsed deal cancels PENDING agent commission (CR #18)
    ctx = await _setup_invited_deal(client, db)
    await client.patch(
        f"/deals/{ctx['deal_id']}/agent-negotiation/terms",
        json={"commission_pct": 0.05, "commission_payer": "BUYER"},
        headers=_auth_headers(ctx["invited_agent"]),
    )
    await client.post(
        f"/deals/{ctx['deal_id']}/agent-negotiation/club-respond",
        json={"agreement": "AGREED"},
        headers=_auth_headers(ctx["buyer"]),
    )
    await client.post(f"/deals/{ctx['deal_id']}/advance", headers=_auth_headers(ctx["invited_agent"]))

    # Commission created as PENDING
    comm = (await db.execute(select(AgentCommission).where(AgentCommission.deal_id == uuid.UUID(ctx["deal_id"])))).scalar_one()
    assert comm.status == CommissionStatus.PENDING

    # Collapse deal -> commission becomes CANCELLED and drops out of pipeline
    col = await client.post(f"/deals/{ctx['deal_id']}/collapse", json={"reason": "Medical issue"}, headers=_auth_headers(ctx["buyer"]))
    assert col.status_code == 200, col.text
    await db.refresh(comm)
    assert comm.status == CommissionStatus.CANCELLED

    summary = (await client.get("/agents/me/commissions", headers=_auth_headers(ctx["invited_agent"]))).json()["summary"]
    assert Decimal(str(summary["pipeline"])) == Decimal("0")


async def test_sell_on_only_triggers_for_direct_resale(client: AsyncClient, db):
    """CR #13: A sells to B with 20% sell-on -> B sells to C (A gets sell-on) ->
    C sells to D (A must NOT get paid a second time)."""
    from app.deals.models import Deal, DealStage, DealStatus, DealType

    club_a = await _register(client, "p04_so_a@clubs-example.com", club_name="SellOn Club A")
    club_b = await _register(client, "p04_so_b@clubs-example.com", club_name="SellOn Club B")
    club_c = await _register(client, "p04_so_c@clubs-example.com", club_name="SellOn Club C")
    club_d = await _register(client, "p04_so_d@clubs-example.com", club_name="SellOn Club D")
    await _give_budget(db)
    await _make_superuser(db)

    a_id = uuid.UUID(await _get_club_id(client, _auth_headers(club_a)))
    b_id = uuid.UUID(await _get_club_id(client, _auth_headers(club_b)))
    c_id = uuid.UUID(await _get_club_id(client, _auth_headers(club_c)))

    player = await _create_player_for_seller(client, _auth_headers(club_a))
    player_id = uuid.UUID(player["id"])

    # Historical completed deal A -> B with 20% sell-on (stored as fraction 0.20 in NUMERIC(5, 4))
    db.add(Deal(
        buyer_club_id=b_id,
        seller_club_id=a_id,
        player_id=player_id,
        agreed_fee=Decimal("5000000"),
        sell_on_pct=Decimal("0.20"),
        deal_type=DealType.PERMANENT,
        status=DealStatus.COMPLETED,
        stage=DealStage.COMPLETED,
    ))
    await db.commit()

    # Now C owns the player and sells to D for £10m (not B selling!)
    await client.post(
        f"/players/{player['id']}/contracts",
        json={"club_id": str(c_id), "start_date": "2025-07-01", "end_date": "2029-06-30", "wage_weekly": 30_000},
        headers=_auth_headers(club_a),
    )
    offer = (await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": str(c_id), "fee_amount": 10_000_000},
        headers=_auth_headers(club_d),
    )).json()
    await client.post(f"/offers/{offer['id']}/accept", headers=_auth_headers(club_c))
    deals = (await client.get("/deals", headers=_auth_headers(club_d))).json()
    deal_cd_id = deals["items"][0]["id"]

    fin_a_before = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == a_id))).scalar_one()
    budget_a_before = fin_a_before.transfer_budget_total

    await _staff_complete(client, deal_cd_id, _auth_headers(club_d))

    await db.refresh(fin_a_before)
    assert fin_a_before.transfer_budget_total == budget_a_before


async def test_buyer_accepting_seller_counter_notifies_seller_not_buyer(client: AsyncClient, db):
    seller = await _register(client, "p04_not_s@clubs-example.com", club_name="Counter Seller FC")
    buyer = await _register(client, "p04_not_b@clubs-example.com", club_name="Counter Buyer FC")
    await _give_budget(db)

    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club_id = await _get_club_id(client, _auth_headers(seller))
    seller_user_id = (await client.get("/auth/me", headers=_auth_headers(seller))).json()["id"]
    buyer_user_id = (await client.get("/auth/me", headers=_auth_headers(buyer))).json()["id"]

    offer_id = (await client.post(
        "/offers",
        json={"player_id": player["id"], "to_club_id": seller_club_id, "fee_amount": 5_000_000},
        headers=_auth_headers(buyer),
    )).json()["id"]
    await client.post(f"/offers/{offer_id}/counter", json={"fee_amount": 6_000_000}, headers=_auth_headers(seller))

    # Clear prior notifications
    for n in (await db.execute(select(Notification))).scalars().all():
        await db.delete(n)
    await db.commit()

    # Buyer accepts seller's counter
    acc = await client.post(f"/offers/{offer_id}/accept", headers=_auth_headers(buyer))
    assert acc.status_code == 200, acc.text

    notifs = (await db.execute(select(Notification).where(Notification.type == NotificationType.OFFER_ACCEPTED))).scalars().all()
    recipient_ids = {str(n.recipient_user_id) for n in notifs}
    assert seller_user_id in recipient_ids
    assert buyer_user_id not in recipient_ids
