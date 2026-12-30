"""Stage 5 of the 2026-12-21 review: performance and small fixes.

- TX-20: the squad page looks the viewer's club up once, not per player.
- TX-21: market paging has a total order.
- TX-22: /sales pages before loading listings.
- TX-23: an inbound real-world loan ends with him going home, not free.
- TX-28: email previews and existing users' pushes don't show amounts.
- TX-30: the ledger uses the shared private-player rule.
- TX-31: the stats batch endpoints are capped and visibility-filtered.
- TX-32: the role helper says nothing for someone with no club.
- TX-33: commitments aren't cut off at 200 rows.
- TX-04 follow-up: reading medical notes is audited.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select

from app.auth.models import User
from app.players.models import Contract, Player, PlayerStatus, PlayerVisibility
from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _create_staff
from tests.test_deals import _create_deal_via_offer, _get_club_id, _give_budget

pytestmark = pytest.mark.asyncio


async def _club_player(db, club_id, name, **fields) -> Player:
    p = Player(name=name, position="MID", status=PlayerStatus.CONTRACTED, current_club_id=club_id, **fields)
    db.add(p)
    await db.flush()
    db.add(Contract(player_id=p.id, club_id=club_id, is_active=True, start_date=date(2025, 7, 1),
                    end_date=date(2029, 6, 30), wage_weekly=Decimal("20000")))
    await db.commit()
    return p


class _QueryCounter:
    def __init__(self, engine):
        self.n = 0
        self.statements: list[str] = []
        self.engine = engine.sync_engine

    def _count(self, conn, cursor, statement, *args):
        self.n += 1
        self.statements.append(statement)

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self._count)
        return self

    def __exit__(self, *exc):
        event.remove(self.engine, "before_cursor_execute", self._count)


# ── TX-20 ─────────────────────────────────────────────────────────────────────


async def test_the_squad_page_doesnt_look_the_viewer_up_for_every_player(client: AsyncClient, db, db_engine):
    seller = await _register(client, "s5_sq_s@test.com", club_name="S5 Squad Sellers")
    viewer = await _register(client, "s5_sq_v@test.com", club_name="S5 Squad Viewers")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(seller)))
    for i in range(3):
        await _club_player(db, club_id, f"S5 Squad {i}")

    async def count():
        with _QueryCounter(db_engine) as qc:
            r = await client.get(f"/clubs/{club_id}/players", headers=_auth_headers(viewer))
        assert r.status_code == 200, r.text
        return qc.n, r.json()

    small, _ = await count()
    for i in range(3, 9):
        await _club_player(db, club_id, f"S5 Squad {i}")
    large, body = await count()
    assert body["total"] == 9
    # A rival sees no wage, as before.
    assert all(p["active_contract"]["wage_weekly"] is None for p in body["items"])
    # Six more players cost no more lookups (it was two or three each).
    assert large - small < 6, (small, large)


# ── TX-21 ─────────────────────────────────────────────────────────────────────


async def test_market_paging_breaks_ties_by_id(client: AsyncClient, db, db_engine):
    tokens = await _register(client, "s5_mk@test.com", club_name="S5 Market FC")
    with _QueryCounter(db_engine) as qc:
        r = await client.get("/players/market", params={"sort_by": "price", "page_size": 5},
                             headers=_auth_headers(tokens))
    assert r.status_code == 200, r.text
    market = [s for s in qc.statements if "ORDER BY" in s and "LIMIT" in s and "FROM players" in s]
    # The outer ORDER BY (just before the last LIMIT) ends with the id.
    assert market and all(s.rsplit("LIMIT", 1)[0].rstrip().endswith("players.id") for s in market), market


# ── TX-22 ─────────────────────────────────────────────────────────────────────


async def test_sales_hide_excluded_listings_and_page_what_is_left(client: AsyncClient, db):
    seller = await _register(client, "s5_sl_s@test.com", club_name="S5 Sales Sellers")
    buyer = await _register(client, "s5_sl_b@test.com", club_name="S5 Sales Buyers")
    seller_club = uuid.UUID(await _get_club_id(client, _auth_headers(seller)))
    buyer_club = await _get_club_id(client, _auth_headers(buyer))
    ids = []
    for i in range(3):
        p = await _club_player(db, seller_club, f"S5 Listed {i}")
        body = {"player_id": str(p.id), "sale_type": "OPEN_TO_OFFERS", "asking_price": 1000000}
        if i == 1:
            body["excluded_club_ids"] = [buyer_club]
        r = await client.post("/sales", json=body, headers=_auth_headers(seller))
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])

    seen = []
    for page in (1, 2, 3):
        r = await client.get("/sales", params={"page": page, "page_size": 1, "seller_club_id": str(seller_club)},
                             headers=_auth_headers(buyer))
        assert r.status_code == 200, r.text
        assert r.json()["total"] == 2
        seen += [s["id"] for s in r.json()["items"]]
    assert sorted(seen) == sorted([ids[0], ids[2]])
    # The seller still sees its own excluded listing.
    r = await client.get("/sales", params={"seller_club_id": str(seller_club)}, headers=_auth_headers(seller))
    assert r.json()["total"] == 3


# ── TX-23 ─────────────────────────────────────────────────────────────────────


async def _world_team(db, name):
    from app.world.models import WorldTeam

    t = WorldTeam(vendor="api_football", vendor_id=f"s5-{uuid.uuid4().hex[:8]}", name=name)
    db.add(t)
    await db.flush()
    return t


async def test_an_inbound_loan_ends_with_him_going_home_not_free(client: AsyncClient, db):
    from app.loans import service as loans_service
    from app.loans.models import LoanEndReason

    loanee = await _register(client, "s5_ln_l@test.com", club_name="S5 Loanees")
    loanee_club = uuid.UUID(await _get_club_id(client, _auth_headers(loanee)))
    home = await _world_team(db, "S5 Home Club")
    p = Player(name="S5 Loanee", position="FWD", status=PlayerStatus.EXTERNAL, world_team_id=home.id,
               team_name="S5 Home Club")
    db.add(p)
    await db.flush()
    loan = await loans_service.start_real_world_loan(
        db, player=p, start_date=date.today() - timedelta(days=30), end_date=date.today() + timedelta(days=60),
        wage_split_pct=Decimal("0"), parent_club_id=None, loanee_club_id=loanee_club,
        parent_world_team_id=home.id, loanee_world_team_id=None,
    )
    # Meanwhile the data feed moved him to the loanee's real-world team.
    p.world_team_id, p.team_name = None, None
    await db.commit()

    await loans_service.end_loan(db, loan, reason=LoanEndReason.EXPIRED)
    await db.commit()
    await db.refresh(p)
    assert p.status == PlayerStatus.EXTERNAL
    assert p.current_club_id is None
    assert p.world_team_id == home.id and p.team_name == "S5 Home Club"


async def test_recording_a_loan_checks_the_parent_club_and_contract(client: AsyncClient, db, monkeypatch):
    from app.players import real_world

    owner = await _register(client, "s5_rl_o@test.com", club_name="S5 Record Owners")
    other = await _register(client, "s5_rl_x@test.com", club_name="S5 Record Others")
    owner_club = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))
    other_club = await _get_club_id(client, _auth_headers(other))
    admin = (await db.execute(select(User).where(User.email == "s5_rl_o@test.com"))).scalar_one()

    def fake_move(case, to_club=None):
        async def check(db, players, today=None):
            return {players[0].id: {"kind": "loan", "case": case, "open_deal": False, "moved_on": None,
                                    "real_team_vendor_id": "x", "real_club": "Somewhere",
                                    "real_club_on_transferx_id": to_club}}
        return check

    # Arriving from an outside club nobody has on record: nowhere to go back to.
    stray = Player(name="S5 Stray", position="DEF", status=PlayerStatus.FREE_AGENT)
    db.add(stray)
    await db.commit()
    monkeypatch.setattr(real_world, "check", fake_move("arrival", other_club))
    with pytest.raises(ValueError, match="which club he's on loan from"):
        await real_world.record_loan(db, admin, stray.id, reason="test", end_date=date.today() + timedelta(days=90))

    # Out of a TransferEx club: not past his contract there.
    mine = await _club_player(db, owner_club, "S5 Mine")
    monkeypatch.setattr(real_world, "check", fake_move("departure", other_club))
    with pytest.raises(ValueError, match="can't end after his contract"):
        await real_world.record_loan(db, admin, mine.id, reason="test", end_date=date(2030, 6, 30))


# ── TX-28 ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("text", [
    "Offer of £15m received", "Offer of £15 million received", "Offer of GBP 15m received",
    "Offer of €20.5M received", "Wage £50,000/wk proposed", "Wage £50k per week proposed",
    "Offer of 12m EUR received", "Offer of $3bn received",
])
async def test_email_subjects_lose_every_kind_of_amount(text):
    from app.notifications.email import _scrub_subject_amounts

    out = _scrub_subject_amounts(text)
    assert "an updated figure" in out and not any(ch.isdigit() for ch in out), out


async def test_emails_open_with_a_neutral_preview_and_pushes_hide_amounts_for_everyone():
    from app.notifications.email import PREVIEW_LINE, _render_html

    body = _render_html("Leeds offered £15m for Sam", "https://example.com/offers/1")
    assert body.index(PREVIEW_LINE) < body.index("Leeds offered")
    assert body.count("View in TransferEx") == 1
    migration = (Path(__file__).parents[1] / "migrations/versions/0131_backfill_push_hide_amounts.py").read_text()
    assert "SET push_hide_amounts = true" in migration


# ── TX-30 ─────────────────────────────────────────────────────────────────────


async def test_the_owning_clubs_staff_see_its_private_players_ledger(client: AsyncClient, db):
    owner = await _register(client, "s5_lg_o@test.com", club_name="S5 Ledger FC")
    rival = await _register(client, "s5_lg_r@test.com", club_name="S5 Ledger Rivals")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))
    scout = await _create_staff(client, db, _auth_headers(owner), "s5_lg_scout@test.com", "SCOUT")
    p = await _club_player(db, club_id, "S5 Private", visibility=PlayerVisibility.PRIVATE)
    r = await client.get(f"/players/market/{p.id}/ledger", headers=_auth_headers(scout))
    assert r.status_code == 200, r.text
    assert (await client.get(f"/players/market/{p.id}/ledger", headers=_auth_headers(rival))).status_code == 404


# ── TX-31 ─────────────────────────────────────────────────────────────────────


async def test_stats_batches_are_capped_and_filtered_by_visibility(client: AsyncClient, db):
    from app.stats.router import _visible_batch_ids

    owner = await _register(client, "s5_bt@test.com", club_name="S5 Batch FC")
    club_id = uuid.UUID(await _get_club_id(client, _auth_headers(owner)))
    public = await _club_player(db, club_id, "S5 Public")
    members = await _club_player(db, club_id, "S5 Members", visibility=PlayerVisibility.CLUBS_ONLY)
    private = await _club_player(db, club_id, "S5 Hidden", visibility=PlayerVisibility.PRIVATE)
    ids = ",".join(str(x.id) for x in (public, members, private))
    user = (await db.execute(select(User).where(User.email == "s5_bt@test.com"))).scalar_one()

    assert set(await _visible_batch_ids(db, ids, None)) == {public.id}
    assert set(await _visible_batch_ids(db, ids, user)) == {public.id, members.id, private.id}

    too_many = ",".join(str(uuid.uuid4()) for _ in range(201))
    for path in ("/players/stats/batch", "/players/form/batch"):
        r = await client.get(path, params={"player_ids": too_many})
        assert r.status_code == 400 and "At most 200" in r.json()["detail"]


# ── TX-32 ─────────────────────────────────────────────────────────────────────


async def test_someone_with_no_club_has_no_role(client: AsyncClient, db):
    from app.ai.assist import resolve_proposal
    from app.clubs.service import get_club_and_role_for_user

    await _register(client, "s5_nc@test.com", club_name="S5 Has A Club")
    nobody = User(email="s5_nobody@test.com", hashed_password="x", user_type="AGENT", is_active=True)
    db.add(nobody)
    await db.commit()
    assert await get_club_and_role_for_user(db, nobody.id) == (None, None)
    # The assistant used to read that as "OWNER" and prepare an offer.
    proposal, _, reason = await resolve_proposal(
        db, {"kind": "bid", "player": "Anyone", "amount": 1_000_000}, facts={}, club=None, user=nobody)
    assert proposal is None and "not part of one" in reason


# ── TX-33 ─────────────────────────────────────────────────────────────────────


async def test_commitments_read_the_money_directly(client: AsyncClient, db, monkeypatch):
    from app.clubs.service import get_commitments
    from app.deals import service as deals_service
    from app.offers import service as offers_service

    buyer = await _register(client, "s5_cm_b@test.com", club_name="S5 Commit Buyers")
    seller = await _register(client, "s5_cm_s@test.com", club_name="S5 Commit Sellers")
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    buyer_club = uuid.UUID(await _get_club_id(client, _auth_headers(buyer)))

    def capped(*a, **k):
        raise AssertionError("commitments must not read a 200-row page")

    monkeypatch.setattr(offers_service, "list_offers", capped)
    monkeypatch.setattr(deals_service, "list_deals", capped)
    items = await get_commitments(db, buyer_club)
    assert [str(i.id) for i in items if i.kind == "deal"] == [deal["id"]]


# ── TX-04 follow-up ───────────────────────────────────────────────────────────


async def test_reading_medical_notes_is_audited_once_an_hour(client: AsyncClient, db):
    from app.audit.models import AuditEvent
    from app.deals.models import MedicalCheck, MedicalStatus

    buyer = await _register(client, "s5_md_b@test.com", club_name="S5 Medical Buyers")
    seller = await _register(client, "s5_md_s@test.com", club_name="S5 Medical Sellers")
    await _give_budget(db)
    deal = await _create_deal_via_offer(client, buyer, seller, db)
    db.add(MedicalCheck(deal_id=uuid.UUID(deal["id"]), status=list(MedicalStatus)[0], notes="Knee scan clear"))
    await db.commit()

    for _ in range(3):
        r = await client.get(f"/deals/{deal['id']}", headers=_auth_headers(buyer))
        assert r.status_code == 200 and r.json()["medical_check"]["notes"] == "Knee scan clear"
    r = await client.get(f"/deals/{deal['id']}/medical-check", headers=_auth_headers(buyer))
    assert r.json()["notes"] == "Knee scan clear"
    # The seller sees the status only, so nothing is recorded for it.
    r = await client.get(f"/deals/{deal['id']}", headers=_auth_headers(seller))
    assert r.json()["medical_check"]["notes"] is None

    views = (await db.execute(select(AuditEvent).where(
        AuditEvent.action == "MEDICAL_NOTES_VIEWED", AuditEvent.entity_id == uuid.UUID(deal["id"])))).scalars().all()
    assert len(views) == 1
