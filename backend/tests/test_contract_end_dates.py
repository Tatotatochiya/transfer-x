"""Review R-07: personal terms agree the day the contract ends, a 30 June,
rather than a number of years that ran from whenever the deal completed."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.deals import service
from app.deals.models import Deal, DealStage, DealType, PersonalTerms
from app.players.models import Contract
from app.transfer_window.service import create_window
from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_deal_via_offer, _make_superuser

pytestmark = pytest.mark.asyncio


class _Clock(datetime):
    today_is = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.today_is


@pytest.fixture
def on(monkeypatch):
    def set_day(y, m, d):
        _Clock.today_is = datetime(y, m, d, 12, tzinfo=timezone.utc)
        monkeypatch.setattr(service, "datetime", _Clock)
    return set_day


def _june(*years):
    return [date(y, 6, 30) for y in years]


async def test_the_choices_are_the_next_five_season_ends(db, on):
    deal = Deal(deal_type=DealType.FREE_TRANSFER)
    on(2026, 12, 23)
    assert await service.contract_end_dates(db, deal) == _june(2027, 2028, 2029, 2030, 2031)
    on(2026, 7, 1)  # a full five years, to the day
    assert await service.contract_end_dates(db, deal) == _june(2027, 2028, 2029, 2030, 2031)
    on(2027, 6, 10)  # not one that ends in days
    assert await service.contract_end_dates(db, deal) == _june(2028, 2029, 2030, 2031)


async def test_years_become_the_season_end_that_covers_them(db, on):
    on(2026, 12, 23)
    deal = Deal(deal_type=DealType.FREE_TRANSFER)
    assert [await service.contract_end_for_years(db, deal, n) for n in (1, 4, 5)] == _june(2028, 2031, 2031)


async def test_a_pre_contract_counts_from_the_old_contracts_end(db, on):
    on(2027, 1, 10)
    deal = Deal(deal_type=DealType.PRE_CONTRACT, effective_date=date(2027, 6, 30))
    assert await service.contract_end_dates(db, deal) == _june(2028, 2029, 2030, 2031, 2032)


async def test_a_loan_ends_with_the_loan(db):
    assert await service.contract_end_dates(db, Deal(deal_type=DealType.LOAN)) == []


@pytest.fixture
async def talks(client: AsyncClient, db):
    buyer = await _register(client, "end_buyer@test.com", club_name="End Buyer FC")
    seller = await _register(client, "end_seller@test.com", club_name="End Seller FC")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    return deal["id"], _auth_headers(buyer), _auth_headers(seller)


async def _put(client, deal_id, h, **terms):
    return await client.put(f"/deals/{deal_id}/personal-terms", headers=h, json={"wage_weekly": 50000, **terms})


async def test_the_agreed_date_is_the_contracts_and_stays_from_the_seller(client: AsyncClient, db, talks):
    deal_id, buy, sell = talks
    ends = (await client.get(f"/deals/{deal_id}/contract-end-dates", headers=buy)).json()
    r = await _put(client, deal_id, buy, contract_end_date=ends[2])
    assert r.status_code == 200, r.text
    assert (r.json()["contract_end_date"], r.json()["length_years"]) == (ends[2], None)
    rounds = (await client.get(f"/deals/{deal_id}/term-proposals", headers=buy)).json()
    assert rounds[-1]["terms"]["contract_end_date"] == ends[2]

    pt = (await db.execute(select(PersonalTerms).where(PersonalTerms.deal_id == uuid.UUID(deal_id)))).scalar_one()
    pt.player_consent = "AGREED"
    await db.commit()
    assert (await client.post(f"/deals/{deal_id}/advance", headers=buy)).json()["contract_end_date"] == ends[2]
    theirs = (await client.get(f"/deals/{deal_id}", headers=sell)).json()
    assert theirs["contract_end_date"] is None and theirs["personal_terms"]["contract_end_date"] is None

    await _make_superuser(db)
    assert (await client.post(f"/deals/{deal_id}/staff/complete", headers=buy)).status_code == 200
    contract = (await db.execute(select(Contract).where(Contract.is_active.is_(True)))).scalar_one()
    assert contract.end_date == date.fromisoformat(ends[2])


@pytest.mark.parametrize("days", [5, 366 * 6])
async def test_a_date_out_of_range_is_refused(client: AsyncClient, talks, days):
    deal_id, buy, _ = talks
    r = await _put(client, deal_id, buy, contract_end_date=(date.today() + timedelta(days=days)).isoformat())
    assert r.status_code == 400 and "must end between" in r.json()["detail"]


async def test_outsiders_cannot_ask_for_the_dates(client: AsyncClient, talks):
    other = await _register(client, "end_other@test.com", club_name="End Other FC")
    r = await client.get(f"/deals/{talks[0]}/contract-end-dates", headers=_auth_headers(other))
    assert r.status_code == 403


async def test_a_deal_held_for_the_window_counts_from_its_opening(db, client: AsyncClient, talks):
    deal = await db.get(Deal, uuid.UUID(talks[0]))
    opens = datetime.now(timezone.utc) + timedelta(days=400)
    await create_window(db, "Later", opens, opens + timedelta(days=30))
    ends = await service.contract_end_dates(db, deal)
    assert ends[0] >= opens.date() + timedelta(days=30)


async def test_terms_agreed_as_years_still_run_that_long(client: AsyncClient, db, talks):
    """Consented to before end dates: the player agreed four years."""
    deal_id, buy, _ = talks
    deal = await db.get(Deal, uuid.UUID(deal_id))
    deal.stage, deal.contract_length_years = DealStage.PAPERWORK, 4
    await db.commit()
    await _make_superuser(db)
    assert (await client.post(f"/deals/{deal_id}/staff/complete", headers=buy)).status_code == 200
    contract = (await db.execute(select(Contract).where(Contract.is_active.is_(True)))).scalar_one()
    assert contract.end_date == service._add_years(datetime.now(timezone.utc).date(), 4)


async def test_a_deal_that_outlasts_its_contract_does_not_complete(client: AsyncClient, db, talks):
    deal_id, buy, _ = talks
    deal = await db.get(Deal, uuid.UUID(deal_id))
    deal.stage, deal.contract_end_date = DealStage.CONFIRMED, date.today() - timedelta(days=1)
    await db.commit()
    r = await client.post(f"/deals/{deal_id}/advance", headers=buy)
    assert r.status_code == 400 and "agree new terms" in r.json()["detail"]
