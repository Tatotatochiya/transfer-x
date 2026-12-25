"""Fixes from the 2026-12-25 review: contracts end when they run out (B-01),
unagreed pre-contract talks don't block paid offers (B-02), an expired
approval can't be approved (B-05), two-factor codes are limited (S-01), and
old sign-in attempts are deleted (S-03)."""
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from app.approvals.models import ApprovalStatus, PendingApproval
from app.approvals import service as approvals_service
from app.audit.models import AuditEvent
from app.auth import two_factor
from app.clubs.models import ClubFinance
from app.common.rate_limit import RateLimitHit
from app.deals.models import Deal, DealStage, DealStatus, DealType
from app.loans.models import LoanStatus, PlayerLoan
from app.offers.models import Offer, OfferStatus
from app.players.contract_expiry import expire_contracts
from app.players.models import Contract, Player, PlayerStatus
from app.players.service import get_owning_club_id
from app.sales.models import Sale, SaleStatus
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff
from tests.test_deals import _get_club_id, _give_budget, _give_wage_budget
from tests.test_stage4_production_basics import _turn_on_two_factor

pytestmark = pytest.mark.asyncio

TODAY = datetime.now(timezone.utc).date()


async def _contracted(client: AsyncClient, db, seller: dict, *, ends: date, wage: str = "40000") -> tuple[str, str]:
    """A player at the seller's club whose contract ends on `ends`, with his
    wage on the club's bill: (player_id, club_id)."""
    headers = _auth_headers(seller)
    club_id = await _get_club_id(client, headers)
    player = (await client.post("/players", json={"name": "Running Down", "position": "MID"}, headers=headers)).json()
    db.add(Contract(player_id=uuid.UUID(player["id"]), club_id=uuid.UUID(club_id), is_active=True,
                    start_date=ends - timedelta(days=700), end_date=ends, wage_weekly=Decimal(wage)))
    row = await db.get(Player, uuid.UUID(player["id"]))
    row.status, row.current_club_id, row.team_name = PlayerStatus.CONTRACTED, uuid.UUID(club_id), "The Club"
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == uuid.UUID(club_id)))).scalar_one()
    finance.wage_reserved_weekly = Decimal(wage)
    await db.commit()
    return player["id"], club_id


async def _wages_held(db, club_id: str) -> Decimal:
    return (await db.execute(
        select(ClubFinance.wage_reserved_weekly).where(ClubFinance.club_id == uuid.UUID(club_id))
    )).scalar_one()


async def _messages(client: AsyncClient, tokens: dict) -> list[str]:
    return [n["message"] for n in (await client.get("/notifications", headers=_auth_headers(tokens))).json()["items"]]


async def _setup(client: AsyncClient, db, tag: str) -> tuple[dict, dict]:
    buyer = await _register(client, f"{tag}_b@test.com", club_name=f"{tag} Buyer")
    seller = await _register(client, f"{tag}_s@test.com", club_name=f"{tag} Seller")
    await _give_budget(db)
    await _give_wage_budget(db)
    return buyer, seller


# ── B-01 ──────────────────────────────────────────────────────────────────────


async def test_a_contract_that_has_run_out_ends_and_he_can_be_signed_free(client: AsyncClient, db):
    buyer, seller = await _setup(client, db, "b01")
    player_id, club_id = await _contracted(client, db, seller, ends=TODAY + timedelta(days=5))
    listed = await client.post("/sales", json={"player_id": player_id, "sale_type": "OPEN_TO_OFFERS"},
                               headers=_auth_headers(seller))
    assert listed.status_code == 201, listed.text
    offer = await client.post("/offers", json={"player_id": player_id, "to_club_id": club_id, "fee_amount": 5_000_000},
                              headers=_auth_headers(buyer))
    assert offer.status_code == 201, offer.text

    assert await expire_contracts(db, TODAY + timedelta(days=5)) == 0  # his last day
    assert await expire_contracts(db, TODAY + timedelta(days=6)) == 1
    await db.commit()

    player = await db.get(Player, uuid.UUID(player_id), populate_existing=True)
    assert (player.status, player.current_club_id, player.team_name) == (PlayerStatus.FREE_AGENT, None, None)
    # The seller's user created him, which no longer makes him theirs.
    assert await get_owning_club_id(db, player) is None
    assert await _wages_held(db, club_id) == Decimal("0")

    # Nothing is left open, and what the offer held is back.
    assert (await db.execute(select(Offer.status))).scalars().all() == [OfferStatus.EXPIRED]
    assert (await db.execute(select(Sale.status))).scalars().all() == [SaleStatus.WITHDRAWN]
    held = (await db.execute(select(func.sum(ClubFinance.transfer_reserved)))).scalar_one()
    assert held == Decimal("0")
    assert any("left your squad as a free agent" in m for m in await _messages(client, seller))
    assert any("your offer is closed" in m for m in await _messages(client, buyer))
    assert (await db.execute(select(func.count()).where(AuditEvent.action == "CONTRACT_EXPIRED"))).scalar_one() == 1

    signing = await client.post(f"/players/{player_id}/sign-free-agent", headers=_auth_headers(buyer))
    assert signing.status_code == 200, signing.text
    # Running it again finds nothing to do.
    assert await expire_contracts(db, TODAY + timedelta(days=7)) == 0


@pytest.mark.parametrize(("deal_type", "status", "stage", "ends"), [
    (DealType.PERMANENT, DealStatus.IN_PROGRESS, DealStage.PERSONAL_TERMS, 0),
    (DealType.PRE_CONTRACT, DealStatus.PENDING_COMPLETION, DealStage.CONFIRMED, 0),
    (DealType.PRE_CONTRACT, DealStatus.IN_PROGRESS, DealStage.PERSONAL_TERMS, 1),
])
async def test_an_agreed_transfer_finishes_before_his_contract_ends(client: AsyncClient, db, deal_type, status, stage, ends):
    buyer, seller = await _setup(client, db, "b01w")
    player_id, club_id = await _contracted(client, db, seller, ends=TODAY - timedelta(days=1))
    db.add(Deal(player_id=uuid.UUID(player_id), seller_club_id=uuid.UUID(club_id),
                buyer_club_id=uuid.UUID(await _get_club_id(client, _auth_headers(buyer))),
                agreed_fee=Decimal("0"), deal_type=deal_type, status=status, stage=stage))
    await db.commit()
    assert await expire_contracts(db, TODAY) == ends


async def test_a_player_out_on_loan_waits_for_the_loan_to_end(client: AsyncClient, db):
    _, seller = await _setup(client, db, "b01l")
    player_id, club_id = await _contracted(client, db, seller, ends=TODAY - timedelta(days=1))
    loan = PlayerLoan(player_id=uuid.UUID(player_id), parent_club_id=uuid.UUID(club_id),
                      start_date=TODAY - timedelta(days=90), end_date=TODAY + timedelta(days=5),
                      loanee_wage_share=Decimal("0"), status=LoanStatus.ACTIVE)
    db.add(loan)
    await db.commit()
    assert await expire_contracts(db, TODAY) == 0
    loan.status = LoanStatus.COMPLETED
    await db.commit()
    assert await expire_contracts(db, TODAY) == 1


async def test_the_data_refresh_does_not_put_a_free_agent_back_at_his_old_club(client: AsyncClient, db):
    from app.vendor.sync import _upsert_player_from_api_data

    _, seller = await _setup(client, db, "b01v")
    player_id, _ = await _contracted(client, db, seller, ends=TODAY - timedelta(days=1))
    player = await db.get(Player, uuid.UUID(player_id))
    player.vendor_id = "9001"
    await db.commit()
    await expire_contracts(db, TODAY)

    def item(*teams: str) -> dict:
        return {"player": {"id": 9001, "name": player.name}, "statistics": [
            {"team": {"id": n, "name": t}, "league": {"id": n, "season": 2026}, "games": {}} for n, t in enumerate(teams, 1)
        ]}

    await _upsert_player_from_api_data(db, item("b01v Seller"), 2026)
    assert player.team_name is None
    # A club he has really joined still counts.
    await _upsert_player_from_api_data(db, item("b01v Seller", "Hamburger SV"), 2026)
    assert player.team_name == "Hamburger SV"


# ── B-02 ──────────────────────────────────────────────────────────────────────


async def test_pre_contract_talks_do_not_stop_paid_offers_until_he_agrees(client: AsyncClient, db):
    talking, seller = await _setup(client, db, "b02")
    rival = await _register(client, "b02_r@test.com", club_name="b02 Rival")
    await _give_budget(db)
    player_id, club_id = await _contracted(client, db, seller, ends=TODAY + timedelta(days=20))
    opened = await client.post(f"/players/{player_id}/pre-contract", headers=_auth_headers(talking))
    assert opened.status_code == 200, opened.text

    async def seen(tokens: dict):
        return (await client.get(f"/players/market/{player_id}", headers=_auth_headers(tokens))).json()["active_deal"]

    # The two clubs in it see the talks; a rival isn't told about them.
    assert (await seen(talking))["blocks_offers"] is False
    assert (await seen(seller))["blocks_offers"] is False
    assert await seen(rival) is None

    # A second club can open talks too, and is shown its own deal.
    second = await _register(client, "b02_2@test.com", club_name="b02 Second")
    own = await client.post(f"/players/{player_id}/pre-contract", headers=_auth_headers(second))
    assert own.status_code == 200, own.text
    assert (await seen(second))["id"] == own.json()["id"]
    await db.execute(update(Deal).where(Deal.id == uuid.UUID(own.json()["id"])).values(status=DealStatus.COLLAPSED))
    await db.commit()

    listed = await client.post("/sales", json={"player_id": player_id, "sale_type": "OPEN_TO_OFFERS"},
                               headers=_auth_headers(seller))
    assert listed.status_code == 201, listed.text
    body = {"player_id": player_id, "to_club_id": club_id, "fee_amount": 5_000_000}
    offer = await client.post("/offers", json=body, headers=_auth_headers(rival))
    assert offer.status_code == 201, offer.text
    await client.post(f"/offers/{offer.json()['id']}/withdraw", headers=_auth_headers(rival))

    # Once he has agreed terms, everything stops, as before.
    await db.execute(update(Deal).values(stage=DealStage.PAPERWORK))
    await db.commit()
    refused = await client.post("/offers", json=body, headers=_auth_headers(rival))
    assert refused.status_code == 409
    rivals_view = await seen(rival)
    assert rivals_view["blocks_offers"] is True and rivals_view["buyer_club"] is None


async def test_a_paid_transfer_still_blocks_beside_pre_contract_talks(client: AsyncClient, db):
    """Both can be open at once; whichever was started first, the paid one counts."""
    from app.deals.service import get_active_deal_for_player, get_active_deals_for_players

    buyer, seller = await _setup(client, db, "b02p")
    player_id, club_id = await _contracted(client, db, seller, ends=TODAY + timedelta(days=20))
    pid, buyer_id = uuid.UUID(player_id), uuid.UUID(await _get_club_id(client, _auth_headers(buyer)))
    for deal_type in (DealType.PRE_CONTRACT, DealType.PERMANENT, DealType.PRE_CONTRACT):
        db.add(Deal(player_id=pid, seller_club_id=uuid.UUID(club_id), buyer_club_id=buyer_id, agreed_fee=Decimal("0"),
                    deal_type=deal_type, status=DealStatus.IN_PROGRESS, stage=DealStage.PERSONAL_TERMS))
        await db.commit()
    assert (await get_active_deal_for_player(db, pid)).deal_type == DealType.PERMANENT
    assert (await get_active_deals_for_players(db, [pid]))[pid].deal_type == DealType.PERMANENT


# ── B-05 ──────────────────────────────────────────────────────────────────────


async def _captured(client: AsyncClient, db, tag: str) -> tuple[dict, dict, str]:
    buyer, seller = await _setup(client, db, tag)
    await client.patch("/clubs/me/approval-policy", json={"approval_threshold": 5_000_000}, headers=_auth_headers(buyer))
    manager = await _create_staff(client, db, _auth_headers(buyer), f"{tag}_m@test.com", "MANAGER")
    player = (await client.post("/players", json={"name": "Target", "position": "FWD"}, headers=_auth_headers(seller))).json()
    asked = await client.post("/offers", json={
        "player_id": player["id"], "to_club_id": await _get_club_id(client, _auth_headers(seller)), "fee_amount": 6_000_000,
    }, headers=_auth_headers(manager))
    assert asked.status_code == 202, asked.text
    return buyer, manager, asked.json()["approval_id"]


async def test_an_expired_approval_cannot_be_approved(client: AsyncClient, db):
    buyer, manager, approval_id = await _captured(client, db, "b05")
    await db.execute(update(PendingApproval).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    await db.commit()

    late = await client.post(f"/clubs/me/approvals/{approval_id}/approve", headers=_auth_headers(buyer))
    assert late.status_code == 409 and "expired" in late.json()["detail"]
    approval = await db.get(PendingApproval, uuid.UUID(approval_id), populate_existing=True)
    assert approval.status == ApprovalStatus.EXPIRED and approval.decided_by_user_id is None
    assert (await db.execute(select(func.count()).select_from(Offer))).scalar_one() == 0
    assert any("expired without a decision" in m for m in await _messages(client, manager))


async def test_an_approval_the_app_refuses_is_recorded_as_failed(client: AsyncClient, db, monkeypatch):
    """A PermissionError while carrying it out used to leave the request open."""
    buyer, _, approval_id = await _captured(client, db, "b05p")

    async def refuse(db, approval):
        raise PermissionError("Not allowed any more")

    monkeypatch.setattr(approvals_service, "_execute", refuse)
    done = await client.post(f"/clubs/me/approvals/{approval_id}/approve", headers=_auth_headers(buyer))
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "APPROVED_FAILED" and done.json()["failure_reason"] == "Not allowed any more"


# ── S-01, S-03 ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("path", "body"), [
    ("/auth/2fa/recovery-codes", {}),
    ("/auth/2fa/disable", {"password": "password123"}),
])
async def test_five_wrong_two_factor_codes_and_no_more_tries(client: AsyncClient, db, path, body):
    tokens = await _register(client, "s01@test.com", club_name="S01 FC")
    secret, _ = await _turn_on_two_factor(client, tokens)
    for _ in range(5):
        wrong = await client.post(path, json={**body, "code": "000000"}, headers=_auth_headers(tokens))
        assert wrong.status_code == 400
    # The right code is refused too, until the 15 minutes are up.
    right = two_factor.code_at(secret, int(time.time() // 30) + 1)
    refused = await client.post(path, json={**body, "code": right}, headers=_auth_headers(tokens))
    assert refused.status_code == 429 and "15 minutes" in refused.json()["detail"]
    await db.execute(update(RateLimitHit).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=16)))
    await db.commit()
    right = two_factor.code_at(secret, int(time.time() // 30) + 1)
    assert (await client.post(path, json={**body, "code": right}, headers=_auth_headers(tokens))).status_code in (200, 204)


async def test_wrong_codes_while_setting_up_are_limited_too(client: AsyncClient, db):
    tokens = await _register(client, "s01e@test.com", club_name="S01 Enable FC")
    await client.post("/auth/2fa/setup", headers=_auth_headers(tokens))
    statuses = [(await client.post("/auth/2fa/enable", json={"code": "000000"}, headers=_auth_headers(tokens))).status_code
                for _ in range(6)]
    assert statuses == [400] * 5 + [429]


async def test_checking_a_recovery_code_leaves_the_app_free(monkeypatch):
    """bcrypt runs off the event loop, and only for something shaped like a recovery code."""
    import asyncio
    from types import SimpleNamespace

    checked = []

    def slow(code, hashed):
        checked.append(code)
        time.sleep(0.05)
        return False

    monkeypatch.setattr(two_factor.bcrypt, "checkpw", slow)
    user = SimpleNamespace(totp_recovery_hashes=["x"] * 10)
    assert await two_factor.use_recovery_code(user, "123456") is False
    assert checked == []

    ticks = 0

    async def others():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    task = asyncio.create_task(others())
    assert await two_factor.use_recovery_code(user, "dead-beef") is False
    task.cancel()
    assert len(checked) == 10 and ticks > 10


async def test_old_sign_in_attempts_are_deleted_daily(client: AsyncClient, db):
    from app.monitoring import retention

    now = datetime.now(timezone.utc)
    db.add_all([RateLimitHit(key="login:acct:nobody", created_at=now - timedelta(days=2)),
                RateLimitHit(key="login:acct:recent", created_at=now - timedelta(minutes=5))])
    await db.commit()
    assert (await retention.purge())["rate_limit_hits"] == 1
    assert (await db.execute(select(RateLimitHit.key))).scalars().all() == ["login:acct:recent"]
