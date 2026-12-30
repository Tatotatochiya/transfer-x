"""The nightly run's seed (docs/feature_spec/daily-qa-agent): it fills an empty
database with something for every page, and refuses any other database."""

from collections import Counter

import pytest
from sqlalchemy import func, select

from app.approvals.models import ApprovalStatus, PendingApproval
from app.auth.models import User
from app.clubs.models import ClubFinance, ClubStaff
from app.deals.models import Deal, DealStage, DealStatus
from app.enquiries.models import Enquiry
from app.loans.models import PlayerLoan
from app.notifications.models import Notification
from app.offers.models import Offer, OfferStatus
from app.sales.models import Sale
from app.scouting.models import ShortlistItem
from scripts import seed_nightly


@pytest.mark.parametrize("name", ["transferx", "railway", "transferx_browser_test_2", ""])
def test_it_refuses_any_other_database(name):
    assert "Refusing" in seed_nightly.refusal(name, has_players=False)


def test_it_refuses_a_database_already_filled():
    assert "Already seeded" in seed_nightly.refusal("transferx_browser_test", has_players=True)
    assert seed_nightly.refusal("transferx_browser_test", has_players=False) is None


async def test_it_fills_an_empty_database(client, db):
    await seed_nightly.fill(db, client)

    async def all_of(model):
        return (await db.execute(select(model))).scalars().all()

    # Every count is per screen size: the two never share a club or a player.
    sizes = len(seed_nightly.CLUB_WORD)
    deals = Counter((d.status, d.stage) for d in await all_of(Deal))
    for state in (
        (DealStatus.IN_PROGRESS, DealStage.AGENT_NEGOTIATION), (DealStatus.IN_PROGRESS, DealStage.PERSONAL_TERMS),
        (DealStatus.IN_PROGRESS, DealStage.PAPERWORK), (DealStatus.PENDING_COMPLETION, DealStage.CONFIRMED),
    ):
        assert deals[state] == sizes, (state, deals)
    assert sum(n for (status, _), n in deals.items() if status == DealStatus.COMPLETED) == 2 * sizes, "a transfer and a loan"
    assert sum(n for (status, _), n in deals.items() if status == DealStatus.COLLAPSED) == sizes

    assert len(await all_of(Sale)) == 2 * sizes
    assert len(await all_of(PlayerLoan)) == sizes
    assert len(await all_of(Enquiry)) == sizes
    assert len(await all_of(ShortlistItem)) == 2 * sizes
    assert len(await all_of(ClubStaff)) == 7 * sizes
    assert [a.status for a in await all_of(PendingApproval)] == [ApprovalStatus.PENDING] * sizes
    open_offers = [o for o in await all_of(Offer) if o.status == OfferStatus.SENT]
    assert len(open_offers) == 2 * sizes, "one sent, one received"
    assert (await db.execute(select(func.count(Notification.id)))).scalar_one() > 0
    for f in await all_of(ClubFinance):
        assert f.transfer_remaining >= 0 and f.wage_remaining_weekly >= 0

    # The run signs in with these.
    emails = {u.email for u in await all_of(User)}
    for size in seed_nightly.CLUB_WORD:
        for who in ("crawl.owner", "crawl.director", "crawl.manager", "crawl.finance", "crawl.scout", "crawl.readonly",
                    "crawl.seller", "crawl.agent", "crawl.player", "crawl.admin", "approval.manager", "approval.finance",
                    "approval.seller", "loan.buyer", "loan.seller", "player.buyer", "player.seller", "player.player"):
            assert f"{who}.{size}@nightly.test" in emails
    r = await client.post("/auth/login", json={"email": "crawl.owner.phone@nightly.test", "password": seed_nightly.PASSWORD})
    assert r.status_code == 200, r.text
