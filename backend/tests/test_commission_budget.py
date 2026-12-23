"""Review R-04: the agent's commission, when the buying club pays it, comes out
of its transfer budget. It's checked when the club answers, held when the deal
moves on to personal terms, then spent on completion or released if the deal
is called off, like the signing bonus."""
import importlib.util
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from app.agents.models import CommissionPayer
from app.clubs.models import ClubFinance
from app.deals.models import Deal, DealStage, DealStatus, DealType
from app.players.models import Player
from tests.test_agent_negotiation import _headers, _setup_invited_deal
from tests.test_deals import _make_superuser

pytestmark = pytest.mark.asyncio

M = Decimal("1000000")


async def _finance(db, ctx) -> ClubFinance:
    db.expire_all()
    deal = await db.get(Deal, uuid.UUID(ctx["deal_id"]))
    return (await db.execute(select(ClubFinance).where(ClubFinance.club_id == deal.buyer_club_id))).scalar_one()


async def _propose(client, ctx, pct=0.05, payer="BUYER") -> None:
    r = await client.patch(f"/deals/{ctx['deal_id']}/agent-negotiation/terms",
                           json={"commission_pct": pct, "commission_payer": payer}, headers=_headers(ctx["invited_agent"]))
    assert r.status_code == 200, r.text


async def _agree(client, ctx):
    return await client.post(f"/deals/{ctx['deal_id']}/agent-negotiation/club-respond",
                             json={"agreement": "AGREED"}, headers=_headers(ctx["buyer"]))


async def _advance(client, ctx, who="buyer"):
    return await client.post(f"/deals/{ctx['deal_id']}/advance", headers=_headers(ctx[who]))


async def test_the_agreed_commission_is_held_and_listed(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)  # £8m fee committed, £50m budget
    await _propose(client, ctx)  # 5% = £400k
    assert (await _agree(client, ctx)).status_code == 200
    assert (await _advance(client, ctx, "invited_agent")).status_code == 200
    f = await _finance(db, ctx)
    assert f.transfer_committed == 8 * M + 400_000
    assert f.transfer_reserved == 0
    # The finance page's rows still add up to the total.
    r = (await client.get("/clubs/me/commitments", headers=_headers(ctx["buyer"]))).json()
    assert sum(Decimal(str(i["transfer_amount"])) for i in r["items"]) == f.transfer_committed


async def test_a_collapse_releases_it(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    await _propose(client, ctx)
    await _agree(client, ctx)
    await _advance(client, ctx)
    r = await client.post(f"/deals/{ctx['deal_id']}/collapse", json={"reason": "Changed plans"}, headers=_headers(ctx["buyer"]))
    assert r.status_code == 200, r.text
    f = await _finance(db, ctx)
    assert (f.transfer_committed, f.transfer_spent) == (0, 0)


@pytest.mark.parametrize("deal_type", [DealType.PERMANENT, DealType.LOAN])
async def test_completion_spends_it(client: AsyncClient, db, deal_type):
    ctx = await _setup_invited_deal(client, db)
    if deal_type == DealType.LOAN:
        deal = await db.get(Deal, uuid.UUID(ctx["deal_id"]))
        deal.deal_type, deal.loan_fee = DealType.LOAN, deal.agreed_fee
        deal.loan_start, deal.loan_end = date.today(), date.today() + timedelta(days=150)
        await db.commit()
    await _propose(client, ctx)
    await _agree(client, ctx)
    await _advance(client, ctx)
    await _make_superuser(db)
    r = await client.post(f"/deals/{ctx['deal_id']}/staff/complete", headers=_headers(ctx["buyer"]))
    assert r.status_code == 200, r.text
    f = await _finance(db, ctx)
    assert (f.transfer_committed, f.transfer_spent) == (0, 8 * M + 400_000)


async def test_a_commission_the_player_pays_costs_the_club_nothing(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    f = await _finance(db, ctx)
    f.transfer_budget_total = 8 * M  # nothing free
    await db.commit()
    await _propose(client, ctx, payer="PLAYER")
    assert (await _agree(client, ctx)).status_code == 200
    assert (await _advance(client, ctx)).status_code == 200
    assert (await _finance(db, ctx)).transfer_committed == 8 * M


async def test_a_club_cannot_agree_or_offer_what_it_cannot_pay(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    f = await _finance(db, ctx)
    f.transfer_budget_total = 8 * M + 300_000
    await db.commit()
    await _propose(client, ctx)
    r = await _agree(client, ctx)
    assert r.status_code == 400 and "more than your free transfer budget" in r.json()["detail"]
    url = f"/deals/{ctx['deal_id']}/agent-negotiation/club-counter"
    r = await client.post(url, json={"commission_pct": 0.045, "commission_payer": "BUYER"}, headers=_headers(ctx["buyer"]))
    assert r.status_code == 400
    r = await client.post(url, json={"commission_pct": 0.03, "commission_payer": "BUYER"}, headers=_headers(ctx["buyer"]))
    assert r.status_code == 200, r.text


async def test_moving_on_without_the_budget_says_so_without_figures(client: AsyncClient, db):
    """The budget went elsewhere after the club agreed; the agent presses the
    button and mustn't learn what the club has left."""
    ctx = await _setup_invited_deal(client, db)
    await _propose(client, ctx)
    await _agree(client, ctx)
    f = await _finance(db, ctx)
    f.transfer_budget_total = 8 * M + 1
    await db.commit()
    r = await _advance(client, ctx, "invited_agent")
    assert r.status_code == 400
    assert "commission" in r.json()["detail"] and not any(c.isdigit() for c in r.json()["detail"])
    f = await _finance(db, ctx)
    assert (f.transfer_reserved, f.transfer_committed) == (0, 8 * M)


async def test_the_migration_holds_it_for_transfers_under_way(client: AsyncClient, db):
    path = Path(__file__).parents[1] / "migrations/versions/0133_hold_agent_commission.py"
    spec = importlib.util.spec_from_file_location("m0133", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    ctx = await _setup_invited_deal(client, db)
    deal = await db.get(Deal, uuid.UUID(ctx["deal_id"]))
    deal.stage, deal.agent_commission_amount, deal.commission_payer = DealStage.PAPERWORK, Decimal("400000"), CommissionPayer.BUYER
    for status, payer in ((DealStatus.PENDING_COMPLETION, None), (DealStatus.IN_PROGRESS, CommissionPayer.PLAYER),
                          (DealStatus.COMPLETED, CommissionPayer.BUYER), (DealStatus.COLLAPSED, CommissionPayer.BUYER)):
        other = Player(name=f"Other {status.value}{payer}", position="MID")
        db.add(other)
        await db.flush()
        db.add(Deal(buyer_club_id=deal.buyer_club_id, seller_club_id=deal.seller_club_id, player_id=other.id,
                    agreed_fee=Decimal(0), status=status, stage=DealStage.CONFIRMED,
                    agent_commission_amount=Decimal("100000"), commission_payer=payer))
    await db.commit()

    ran: list[str] = []
    m.op = type("Op", (), {"execute": staticmethod(ran.append)})
    m.upgrade()
    await db.execute(text(ran[0]))
    await db.commit()
    assert (await _finance(db, ctx)).transfer_committed == 8 * M + 500_000
