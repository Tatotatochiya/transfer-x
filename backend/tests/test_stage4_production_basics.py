"""Stage 4 of the 2026-12-21 review: production basics.

- TX-05: sign-in throttle, a username answer that doesn't confirm accounts,
  and two-factor sign-in (optional, then required for approvers).
- TX-06: deal documents kept in Postgres, not on the container's disk.
- TX-13: one deal per player past personal terms.
- TX-17: both clubs can cancel a confirmed transfer together.
- TX-24: jobs take a lock; the reset limit and entrypoint hold up in production.
"""

import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.auth import two_factor
from app.auth.models import User
from app.common.rate_limit import RateLimitHit
from app.common.stored_files import StoredFile
from app.deals.models import Deal, DealStage, DealStatus
from app.notifications.models import Notification, NotificationType
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff
from tests.test_deals import (
    _advance_through_personal_terms,
    _create_deal_via_offer,
    _create_player_for_seller,
    _get_club_id,
    _give_budget,
    _set_deal,
)

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _two_factor_required(monkeypatch):
    # Off by default (production isn't asking yet); these tests cover it on.
    from app.config import settings

    monkeypatch.setattr(settings, "two_factor_required_for_approvers", True)


async def _login(client, email, password="password123"):
    return await client.post("/auth/login", json={"email": email, "password": password})


async def _user(db, email) -> User:
    u = (await db.execute(select(User).where(User.email == email))).scalar_one()
    await db.refresh(u)
    return u


async def _turn_on_two_factor(client, tokens) -> str:
    setup = (await client.post("/auth/2fa/setup", headers=_auth_headers(tokens))).json()
    secret = setup["secret"]
    assert setup["otpauth_uri"].startswith("otpauth://totp/TransferEx")
    code = two_factor.code_at(secret, int(time.time() // 30))
    r = await client.post("/auth/2fa/enable", json={"code": code}, headers=_auth_headers(tokens))
    assert r.status_code == 200, r.text
    assert len(r.json()["recovery_codes"]) == 10
    return secret, r.json()["recovery_codes"]


# ── TX-05 ─────────────────────────────────────────────────────────────────────


async def test_five_wrong_passwords_lock_that_account_for_a_while(client: AsyncClient, db):
    await _register(client, "s4_lock@test.com", club_name="S4 Lock FC")
    await _register(client, "s4_other@test.com", club_name="S4 Other FC")
    for _ in range(5):
        assert (await _login(client, "s4_lock@test.com", "wrong-password")).status_code == 401
    # Even the right password is refused now, and the answer says why.
    r = await _login(client, "s4_lock@test.com")
    assert r.status_code == 429 and "Too many" in r.json()["detail"]
    # Another account isn't affected, and the counts are kept in Postgres.
    assert (await _login(client, "s4_other@test.com")).status_code == 200
    assert (await db.execute(select(func.count()).select_from(RateLimitHit))).scalar_one() >= 5


async def test_an_ambiguous_username_answers_like_a_wrong_password(client: AsyncClient, db):
    await _register(client, "s4same@example.com", club_name="S4 Same One")
    await _register(client, "s4same@example.org", club_name="S4 Same Two")
    r = await _login(client, "s4same")
    assert r.status_code == 401
    assert r.json()["detail"] == "Incorrect email, username or password"


async def test_two_factor_sign_in_codes_and_recovery_codes(client: AsyncClient, db):
    tokens = await _register(client, "s4_2fa@test.com", club_name="S4 Two Factor FC")
    secret, recovery = await _turn_on_two_factor(client, tokens)

    r = await _login(client, "s4_2fa@test.com")
    assert r.status_code == 200 and "access_token" not in r.json()
    challenge = r.json()["two_factor_challenge"]

    bad = await client.post("/auth/login/2fa", json={"challenge": challenge, "code": "000000"})
    assert bad.status_code == 401
    code = two_factor.code_at(secret, int(time.time() // 30) + 1)
    ok = await client.post("/auth/login/2fa", json={"challenge": challenge, "code": code})
    assert ok.status_code == 200 and ok.json()["access_token"]
    # The same code can't be used again.
    again = await client.post("/auth/login/2fa", json={"challenge": challenge, "code": code})
    assert again.status_code == 401

    # A recovery code works once.
    r1 = await client.post("/auth/login/2fa", json={"challenge": challenge, "code": recovery[0]})
    assert r1.status_code == 200
    r2 = await client.post("/auth/login/2fa", json={"challenge": challenge, "code": recovery[0]})
    assert r2.status_code == 401

    # The owner's role needs it, so it can't be turned off.
    off = await client.post("/auth/2fa/disable", json={"password": "password123", "code": "123456"},
                            headers=_auth_headers(ok.json()))
    assert off.status_code == 403


async def test_owners_get_fourteen_days_then_two_factor_is_required(client: AsyncClient, db):
    owner = await _register(client, "s4_owner@test.com", club_name="S4 Grace FC")
    scout = await _create_staff(client, db, _auth_headers(owner), "s4_scout@test.com", "SCOUT")
    tokens = (await _login(client, "s4_owner@test.com")).json()  # sign-in starts the clock

    me = (await client.get("/auth/me", headers=_auth_headers(tokens))).json()
    assert me["two_factor_needed"] and not me["two_factor_enabled"] and not me["two_factor_required"]
    assert me["two_factor_required_from"] is not None
    scout_me = (await client.get("/auth/me", headers=_auth_headers(scout))).json()
    assert not scout_me["two_factor_needed"]
    assert (await client.get("/clubs/me", headers=_auth_headers(tokens))).status_code == 200

    # Fifteen days on, without it: only sign-in and set-up are reachable.
    user = await _user(db, "s4_owner@test.com")
    user.two_factor_prompted_at = datetime.now(timezone.utc) - timedelta(days=15)
    await db.commit()
    blocked = await client.get("/clubs/me", headers=_auth_headers(tokens))
    assert blocked.status_code == 403 and blocked.headers.get("x-two-factor") == "required"
    me = (await client.get("/auth/me", headers=_auth_headers(tokens))).json()
    assert me["two_factor_required"]
    # The scout isn't held up.
    assert (await client.get("/clubs/me", headers=_auth_headers(scout))).status_code == 200

    await _turn_on_two_factor(client, tokens)
    assert (await client.get("/clubs/me", headers=_auth_headers(tokens))).status_code == 200


async def test_password_reset_limit_is_kept_in_postgres(client: AsyncClient, db):
    for _ in range(6):
        r = await client.post("/auth/password-reset/request", json={"email": "s4_nobody@test.com"})
        assert r.status_code == 202
    keys = (await db.execute(select(RateLimitHit.key))).scalars().all()
    assert keys.count("reset:email:s4_nobody@test.com") == 5  # the sixth was refused, not counted


# ── TX-06 ─────────────────────────────────────────────────────────────────────


async def test_deal_documents_are_kept_in_postgres_not_on_disk(client: AsyncClient, db, monkeypatch, tmp_path):
    from app.deals import room_service

    monkeypatch.setattr(room_service, "_UPLOAD_ROOT", tmp_path)
    buyer = await _register(client, "s4_doc_b@test.com", club_name="S4 Doc Buyers")
    seller = await _register(client, "s4_doc_s@test.com", club_name="S4 Doc Sellers")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    body = b"%PDF-1.4 signed terms"
    up = await client.post(f"/deals/{deal['id']}/attachments",
                           files={"file": ("terms.pdf", body, "application/pdf")}, headers=_auth_headers(seller))
    assert up.status_code == 201, up.text
    assert not any(tmp_path.rglob("*"))  # nothing written to the container's disk
    assert (await db.execute(select(func.count()).select_from(StoredFile))).scalar_one() == 1
    down = await client.get(f"/deals/{deal['id']}/attachments/{up.json()['id']}/download", headers=_auth_headers(buyer))
    assert down.status_code == 200 and down.content == body


async def test_documents_still_on_disk_are_read_and_copied_in(db, tmp_path: Path):
    from app.common import stored_files

    (tmp_path / "deal-1").mkdir()
    (tmp_path / "deal-1" / "old.pdf").write_bytes(b"old file")
    assert await stored_files.read(db, "deal-1/old.pdf", disk_root=tmp_path) == b"old file"
    assert await stored_files.read(db, "../etc/passwd", disk_root=tmp_path) is None
    assert await stored_files.import_disk_files(db, tmp_path) == 1
    assert await stored_files.import_disk_files(db, tmp_path) == 0
    (tmp_path / "deal-1" / "old.pdf").unlink()
    assert await stored_files.read(db, "deal-1/old.pdf", disk_root=tmp_path) == b"old file"


# ── TX-13 ─────────────────────────────────────────────────────────────────────


async def test_no_new_deal_while_one_is_past_personal_terms(client: AsyncClient, db):
    """A January bid made earlier can't be accepted once he has agreed terms
    in another transfer (here a pre-contract at paperwork)."""
    seller = await _register(client, "s4_one_s@test.com", club_name="S4 One Sellers")
    rival = await _register(client, "s4_one_r@test.com", club_name="S4 One Rivals")
    pre = await _register(client, "s4_one_p@test.com", club_name="S4 One Pre")
    await _give_budget(db)
    player = await _create_player_for_seller(client, _auth_headers(seller))
    seller_club = await _get_club_id(client, _auth_headers(seller))
    offer = await client.post("/offers", json={"player_id": player["id"], "to_club_id": seller_club,
                                               "fee_amount": 9_000_000}, headers=_auth_headers(rival))
    assert offer.status_code == 201, offer.text
    db.add(Deal(buyer_club_id=uuid.UUID(await _get_club_id(client, _auth_headers(pre))),
                seller_club_id=uuid.UUID(seller_club), player_id=uuid.UUID(player["id"]),
                deal_type="PRE_CONTRACT", stage=DealStage.PAPERWORK, status=DealStatus.IN_PROGRESS,
                agreed_fee=Decimal("0")))
    await db.commit()

    r = await client.post(f"/offers/{offer.json()['id']}/accept", headers=_auth_headers(seller))
    assert r.status_code == 400 and "agreed terms in another transfer" in r.json()["detail"]
    assert (await db.execute(select(func.count()).select_from(Deal).where(
        Deal.player_id == uuid.UUID(player["id"])))).scalar_one() == 1


async def test_reaching_paperwork_calls_off_the_players_other_open_deals(client: AsyncClient, db):
    buyer = await _register(client, "s4_two_b@test.com", club_name="S4 Two Buyers")
    seller = await _register(client, "s4_two_s@test.com", club_name="S4 Two Sellers")
    other = await _register(client, "s4_two_o@test.com", club_name="S4 Two Others")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    # A pre-contract for the same player, still at personal terms (P1.2 lets these run in parallel).
    other_club = uuid.UUID(await _get_club_id(client, _auth_headers(other)))
    seller_club = uuid.UUID(await _get_club_id(client, _auth_headers(seller)))
    rival = Deal(buyer_club_id=other_club, seller_club_id=seller_club, player_id=uuid.UUID(deal["player_id"]),
                 deal_type="PRE_CONTRACT", stage=DealStage.PERSONAL_TERMS, status=DealStatus.IN_PROGRESS,
                 agreed_fee=Decimal("0"))
    db.add(rival)
    await db.commit()

    await _advance_through_personal_terms(client, deal["id"], buyer, db)
    await db.refresh(rival)
    assert rival.status == DealStatus.COLLAPSED

    # The database won't hold two committed deals for one player either.
    from sqlalchemy.exc import IntegrityError

    db.add(Deal(buyer_club_id=other_club, seller_club_id=seller_club, player_id=uuid.UUID(deal["player_id"]),
                deal_type="PERMANENT", stage=DealStage.PAPERWORK, status=DealStatus.IN_PROGRESS,
                agreed_fee=Decimal("1000000")))
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()


# ── TX-17 ─────────────────────────────────────────────────────────────────────


async def _confirmed_deal(client, db, tag):
    buyer = await _register(client, f"s4_c{tag}_b@test.com", club_name=f"S4 C{tag} Buyers")
    seller = await _register(client, f"s4_c{tag}_s@test.com", club_name=f"S4 C{tag} Sellers")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    await _set_deal(db, deal["id"], stage=DealStage.CONFIRMED, status=DealStatus.PENDING_COMPLETION)
    return buyer, seller, deal


async def test_both_clubs_cancel_a_confirmed_transfer_together(client: AsyncClient, db):
    from app.audit.models import AuditEvent
    from app.clubs.models import ClubFinance

    buyer, seller, deal = await _confirmed_deal(client, db, "1")
    did = deal["id"]
    buyer_club = uuid.UUID(await _get_club_id(client, _auth_headers(buyer)))
    fin = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == buyer_club))).scalar_one()
    await db.refresh(fin)
    committed = fin.transfer_committed
    assert committed > 0

    # Neither club can call it off alone; the message points to the way that works.
    r = await client.post(f"/deals/{did}/collapse", json={"reason": "changed our mind"}, headers=_auth_headers(buyer))
    assert r.status_code == 403 and "both clubs agree" in r.json()["detail"]

    r = await client.post(f"/deals/{did}/cancellation", json={"reason": "Failed work permit"}, headers=_auth_headers(buyer))
    assert r.status_code == 200, r.text
    assert r.json()["cancellation_reason"] == "Failed work permit"
    seller_user = await _user(db, "s4_c1_s@test.com")
    assert (await db.execute(select(Notification).where(
        Notification.recipient_user_id == seller_user.id,
        Notification.type == NotificationType.DEAL_CANCELLATION_REQUESTED))).first() is not None
    # The asking club can't answer its own request.
    r = await client.post(f"/deals/{did}/cancellation/answer", json={"agree": True}, headers=_auth_headers(buyer))
    assert r.status_code == 403

    # Declined: the transfer goes on.
    r = await client.post(f"/deals/{did}/cancellation/answer", json={"agree": False, "note": "We'll help"},
                          headers=_auth_headers(seller))
    assert r.status_code == 200 and r.json()["status"] == "PENDING_COMPLETION"
    assert r.json()["cancellation_requested_by_club_id"] is None

    # Asked again and agreed: it collapses, and the buyer's money is released.
    await client.post(f"/deals/{did}/cancellation", json={"reason": "Failed work permit"}, headers=_auth_headers(buyer))
    r = await client.post(f"/deals/{did}/cancellation/answer", json={"agree": True}, headers=_auth_headers(seller))
    assert r.status_code == 200 and r.json()["status"] == "COLLAPSED"
    assert "Cancelled by both clubs" in (r.json()["collapse_reason"] or "")
    await db.refresh(fin)
    assert fin.transfer_committed < committed

    actions = set((await db.execute(select(AuditEvent.action).where(AuditEvent.entity_id == uuid.UUID(did)))).scalars())
    assert {"DEAL_CANCELLATION_REQUESTED", "DEAL_CANCELLATION_DECLINED", "DEAL_CANCELLATION_AGREED"} <= actions


async def test_a_cancellation_request_can_be_taken_back_and_needs_deal_rights(client: AsyncClient, db):
    buyer, seller, deal = await _confirmed_deal(client, db, "2")
    did = deal["id"]
    scout = await _create_staff(client, db, _auth_headers(seller), "s4_c2_scout@test.com", "SCOUT")
    assert (await client.post(f"/deals/{did}/cancellation", json={"reason": "No thanks"},
                              headers=_auth_headers(scout))).status_code == 403
    assert (await client.post(f"/deals/{did}/cancellation", json={"reason": "Medical doubts"},
                              headers=_auth_headers(seller))).status_code == 200
    assert (await client.post(f"/deals/{did}/cancellation", json={"reason": "Again"},
                              headers=_auth_headers(buyer))).status_code == 400
    r = await client.delete(f"/deals/{did}/cancellation", headers=_auth_headers(seller))
    assert r.status_code == 200 and r.json()["cancellation_requested_by_club_id"] is None


async def test_cancellation_is_only_for_confirmed_transfers(client: AsyncClient, db):
    buyer = await _register(client, "s4_c3_b@test.com", club_name="S4 C3 Buyers")
    seller = await _register(client, "s4_c3_s@test.com", club_name="S4 C3 Sellers")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    r = await client.post(f"/deals/{deal['id']}/cancellation", json={"reason": "Too early"}, headers=_auth_headers(buyer))
    assert r.status_code == 400 and "either club can call it off" in r.json()["detail"]


# ── TX-24 ─────────────────────────────────────────────────────────────────────


async def test_every_scheduled_job_runs_on_one_instance_at_a_time(db_engine, monkeypatch):
    import app.database
    from app.common.jobs import SingleInstanceScheduler, _lock_key
    from app.main import _scheduler

    monkeypatch.setattr(app.database, "engine", db_engine)

    assert isinstance(_scheduler, SingleInstanceScheduler)

    async def job():
        return "ran"

    s = SingleInstanceScheduler()
    added = s.add_job(job, "interval", minutes=5, id="x")
    assert added.func.__wrapped__ is job
    assert await added.func() == "ran"  # SQLite: no lock to take, it just runs
    assert _lock_key("a") != _lock_key("b") and 0 < _lock_key("a") < 2**63


def test_the_entrypoint_stops_on_a_broken_import_and_logs_at_info():
    text = (Path(__file__).resolve().parent.parent / "entrypoint.sh").read_text()
    assert "IMPORT FAILED" not in text and "--log-level debug" not in text
    assert '--log-level "${LOG_LEVEL:-info}"' in text
