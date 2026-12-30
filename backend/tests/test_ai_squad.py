"""The scout report, the players to look at first and the shortlist review
(app/ai/squad.py). The model is faked: these check that TransferEx counts,
picks the candidates and holds the answer to what it was given."""
import json
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio

from app.ai import squad
from app.ai.squad import Member, by_position
from app.config import settings
from tests.conftest import _auth_headers, _register

TODAY = date(2026, 12, 26)


def _group(position, n, *, form=50.0, age=25, ends=None):
    return [Member(uuid.uuid4(), f"{position} {i}", age, position, form, ends) for i in range(n)]


def _status(members, position):
    return next(r for r in by_position(members, {}, TODAY) if r["position"] == position)["status"]


def test_what_each_position_adds_up_to():
    soon = TODAY + timedelta(days=100)
    others = _group("MID", 5)
    assert _status(others, "GK") == "SHORT"
    assert _status(others, "MID") == "COVERED"
    assert _status(_group("FWD", 2) + _group("FWD", 3, ends=soon), "FWD") == "SHORT_SOON"
    assert _status(_group("DEF", 2) + _group("DEF", 6, form=None), "DEF") == "FEW_PLAYING"
    assert _status(_group("DEF", 4) + _group("DEF", 2, age=33), "DEF") == "AGEING"
    # One older goalkeeper of three is no trend.
    assert _status(_group("GK", 2) + _group("GK", 1, age=33), "GK") == "COVERED"


def test_with_no_form_for_anyone_everyone_counts():
    row = next(r for r in by_position(_group("DEF", 5, form=None), {}, TODAY) if r["position"] == "DEF")
    assert (row["status"], row["played_recently"], row["average_form"]) == ("COVERED", None, None)


def test_form_is_compared_with_the_same_position():
    rows = by_position(_group("GK", 3, form=36.0) + _group("FWD", 4, form=42.0), {"GK": 28.0, "FWD": 51.0}, TODAY)
    key = "form_against_the_same_position_at_other_clubs"
    assert {r["position"]: r[key] for r in rows} == {"GK": "better", "DEF": None, "MID": None, "FWD": "worse"}


def test_the_note_doesnt_repeat_the_comparison():
    assert squad._without_form("19 with 1,009 minutes, but seven defenders are in better form") == "19 with 1,009 minutes"


# ── Over HTTP ──────────────────────────────────────────────────────────────────


@pytest.fixture
def model(monkeypatch):
    from app.ai import assist

    class Fake:
        answer: dict | Exception = {}
        facts: list[str] = []

    async def chat(messages, **_):
        Fake.facts.append(messages[-1]["content"])
        if isinstance(Fake.answer, Exception):
            raise Fake.answer
        return json.dumps(Fake.answer)

    Fake.facts = []
    monkeypatch.setattr(assist, "chat", chat)
    monkeypatch.setattr(settings, "deepseek_api_key", "test-key")
    squad._cache.clear()
    return Fake


@pytest_asyncio.fixture
async def club(client, db):
    """A club with four midfielders in form 40 and £20m to spend."""
    from app.clubs.models import ClubFinance
    from tests.test_deals import _get_club_id

    tokens = await _register(client, "squad_ai@test.com", club_name="Squad FC")
    club_id = uuid.UUID(str(await _get_club_id(client, _auth_headers(tokens))))
    from sqlalchemy import select
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club_id))).scalar_one_or_none()
    if finance is None:
        finance = ClubFinance(club_id=club_id)
        db.add(finance)
    finance.transfer_budget_total = Decimal(20_000_000)
    for i in range(4):
        await _add(db, f"Own {i}", 40, club_id=club_id)
    await db.commit()
    return tokens


async def _add(db, name, form, *, club_id=None, **over):
    from app.players.models import Player, PlayerPosition, PlayerStatus
    from app.stats.models import PlayerForm

    fields = {"age": 24, "position": PlayerPosition.MID,
              "status": PlayerStatus.CONTRACTED if club_id else PlayerStatus.FREE_AGENT, **over}
    p = Player(name=name, current_club_id=club_id, **fields)
    db.add(p)
    await db.flush()
    if form is not None:
        db.add(PlayerForm(player_id=p.id, form_score=Decimal(form)))
    return p


async def test_the_report_is_counted_here_and_only_worded_by_the_model(client, club, model):
    model.answer = {"summary": "You are short in defence. That will cost £80m.", "needs": [
        {"position": "DEF", "priority": "high", "reason": "You have no defenders."},
        {"position": "LB", "priority": "high", "reason": "You need a left-back."}]}
    r = await client.post("/ai/squad-analysis", headers=_auth_headers(club))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["summary"] == "You are short in defence."  # £80m isn't ours
    assert [n["position"] for n in body["needs"]] == ["DEF"]
    assert {p["position"]: (p["players"], p["status"]) for p in body["positions"]} == {
        "GK": (0, "SHORT"), "DEF": (0, "SHORT"), "MID": (4, "COVERED"), "FWD": (0, "SHORT")}
    assert (await client.post("/ai/squad-analysis", headers=_auth_headers(club))).json()["cached"] is True
    assert len(model.facts) == 1


async def test_recommendations_are_players_the_club_could_sign_who_are_better(client, club, model, db):
    from app.players.models import PlayerStatus, PlayerVisibility

    good = await _add(db, "Good Free Agent", 70)
    await _add(db, "Worse Free Agent", 30)
    await _add(db, "Hidden Player", 90, visibility=PlayerVisibility.PRIVATE)
    await _add(db, "Foreign Star", 95, status=PlayerStatus.EXTERNAL)
    await db.commit()
    model.answer = {"picks": [{"player_id": str(uuid.uuid4()), "reason": "Made up."},
                              {"player_id": str(good.id), "reason": "In better form than your midfielders."},
                              {"player_id": str(good.id), "reason": "Again."}]}
    r = await client.get("/ai/recommendations", headers=_auth_headers(club))
    assert r.status_code == 200, r.text
    assert [(p["name"], p["price"], p["form"]) for p in r.json()["recommendations"]] == [("Good Free Agent", 0, 70)]
    for name in ("Worse Free Agent", "Hidden Player", "Foreign Star", "Own 0"):
        assert name not in model.facts[0]


async def test_a_shortlist_and_a_player_page_give_the_same_verdict(client, club, model, db, monkeypatch):
    from app.ai import fit

    better, worse = await _add(db, "Better Mid", 70), await _add(db, "Worse Mid", 10)
    await db.commit()
    h = _auth_headers(club)
    sl = (await client.post("/scouting/shortlists", json={"name": "Midfield"}, headers=h)).json()
    for p in (better, worse):
        r = await client.post(f"/scouting/shortlists/{sl['id']}/items", json={"player_id": str(p.id), "priority": 1}, headers=h)
        assert r.status_code in (200, 201), r.text
    model.answer = {"summary": "Better Mid first.", "players": [
        {"player_id": str(better.id), "verdict": "NOT_NEEDED", "note": ""},
        {"player_id": str(worse.id), "verdict": "FILLS_A_GAP", "note": "Scored 99 goals"}]}
    r = await client.get(f"/ai/shortlist-review/{sl['id']}", headers=h)
    assert r.status_code == 200, r.text
    players = {p["name"]: p for p in r.json()["players"]}
    assert set(r.json()["missing_positions"]) == {"GK", "DEF", "FWD"}
    assert players["Better Mid"]["verdict"] == "UPGRADE"
    assert players["Worse Mid"]["verdict"] == "NOT_NEEDED" and players["Worse Mid"]["note"] == ""

    async def no_points(*_, **__):
        return "{}"

    fit._cache.clear()
    monkeypatch.setattr(fit, "chat", no_points)
    for p in (better, worse):
        r = await client.get(f"/ai/player-fit/{p.id}", headers=h)
        assert r.json()["verdict"] == players[p.name]["verdict"], r.text


async def test_digits_in_a_players_id_arent_figures_for_his_note(client, club, model, db):
    """The note's figures are checked against what the model was told, which includes his id."""
    p = await _add(db, "Worse Mid", 10, id=uuid.UUID("0b99c3e2-99aa-4a99-8b99-99aa123456ff"))
    await db.commit()
    h = _auth_headers(club)
    sl = (await client.post("/scouting/shortlists", json={"name": "Midfield"}, headers=h)).json()
    r = await client.post(f"/scouting/shortlists/{sl['id']}/items", json={"player_id": str(p.id), "priority": 1}, headers=h)
    assert r.status_code in (200, 201), r.text
    model.answer = {"summary": "One player.", "players": [{"player_id": str(p.id), "note": "Scored 99 goals"}]}
    r = await client.get(f"/ai/shortlist-review/{sl['id']}", headers=h)
    assert r.status_code == 200, r.text
    assert [x["note"] for x in r.json()["players"]] == [""]


async def test_a_failure_never_shows_what_went_wrong_inside(client, club, model):
    model.answer = RuntimeError("password=hunter2 at db:5432")
    r = await client.post("/ai/squad-analysis", headers=_auth_headers(club))
    assert (r.status_code, r.json()["detail"]) == (502, "We couldn't write the report just now. Try again in a minute.")


def test_names_are_found_without_their_accents():
    # Tests run on SQLite, which only lower-cases: check what Postgres is asked.
    from sqlalchemy.dialects import postgresql

    from app.players.service import player_name_search_clause

    asked = player_name_search_clause("Konaté").compile(dialect=postgresql.dialect())
    assert "translate(lower(players.name)" in str(asked)
    assert "%konate%" in asked.params.values()
