"""Squad fit (app/ai/fit.py): short, checked against our own figures, and on
the analysis model. No test calls a real model."""

import json
import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from app.ai import client as ai_client, fit
from app.config import settings
from tests.conftest import _auth_headers, _register

TODAY = date(2026, 12, 25)


def _player(**over) -> dict:
    return {"name": "J. Manzambi", "age": 20, "position": "MID", "current_club": "Aston Villa", "form_score": 59.73,
            "wage_weekly_estimate": 40000.0, "release_clause": None,
            "stats": {"appearances": 8, "minutes": 527, "goals": 2, "assists": 3, "yellow_cards": 1}, **over}


def _rival(name, age, form, ends=None) -> dict:
    return {"name": name, "age": age, "form": form, "contract_end": ends}


# The figures from the answer that prompted this (2026-12-25): the old one said
# several had "comparable or better form", naming two who were far below.
RIVALS = [_rival("Essugo", 21, 61.75), _rival("Lavia", 22, 41.68, TODAY + timedelta(days=200)),
          _rival("Palestra", 21, 37.96), _rival("Palmer", 24, 64.48), _rival("Rogers", 24, 62.43),
          _rival("Walsh", 19, None)]


def _compare(rivals=RIVALS, **over) -> fit.Comparison:
    return fit.compare(_player(**over), "Chelsea", rivals, TODAY)


def test_transferex_counts_the_squad_and_ranks_form():
    c = _compare()
    assert (c.count, c.ranked, c.better, c.average_age, c.ending) == (6, 5, 3, 22, 1)
    assert c.reason() == "Chelsea have 6 midfielders, 3 in better form."


def test_the_reason_in_every_shape():
    assert _compare([]).reason() == "Chelsea have no midfielders."
    assert _compare([_rival("Lavia", 22, 41.68)]).reason() == "Chelsea have 1 midfielder, none in better form."
    assert _compare(form_score=None).reason() == "Chelsea have 6 midfielders."
    ending = [_rival(str(i), 30, 80, TODAY + timedelta(days=100 if i < 2 else 900)) for i in range(5)]
    assert _compare(ending).reason() == "Chelsea have 5 midfielders, 5 in better form. 2 of their contracts end within a year."
    assert _compare(ending[1:]).reason().endswith("1 of their contracts ends within a year.")


def test_the_verdict_comes_from_the_figures():
    V, season = fit.FitVerdict, {"minutes": 1800}
    many = [_rival(str(i), 25, 40 + i) for i in range(8)]
    assert _compare(many, stats=season).verdict() == V.UPGRADE                   # better than all 8
    assert _compare(many).verdict() == V.COVER                                   # the same, but in 527 minutes
    assert _compare(many, form_score=43, stats=season).verdict() == V.COVER      # better than some
    assert _compare(many, form_score=30, stats=season).verdict() == V.NOT_NEEDED  # worse than all 8
    assert _compare(many, form_score=None).verdict() == V.COVER                  # nothing to rank
    assert _compare(many[:3], form_score=30).verdict() == V.FILLS_A_GAP          # one short of 4
    assert _compare([]).verdict() == V.FILLS_A_GAP


def test_no_recent_match_isnt_bad_form():
    c = _compare([*RIVALS, _rival("Injured", 25, 0)])
    assert (c.count, c.ranked, c.better) == (7, 5, 3)
    assert _compare(form_score=0).ranked == 0


def test_his_age_is_only_a_point_when_it_differs():
    assert "average_age_of_your_players_there" not in fit.build_facts(_player(age=20), _compare())  # they average 22
    assert fit.build_facts(_player(age=30), _compare())["average_age_of_your_players_there"] == 22


def test_the_model_gets_no_wages_budgets_or_names_of_the_squad():
    text = json.dumps(fit.build_facts(_player(), _compare()))
    for word in ("wage", "budget", "40000", "Palmer", "Lavia"):
        assert word not in text


def _check(c=None, **over):
    c = c or _compare()
    return fit.check_answer({"verdict": "COVER", "for": [], "against": [], **over}, fit.build_facts(_player(), c), c)


def test_at_most_two_points_each_way():
    r = _check(**{"for": ["2 goals and 3 assists in 527 minutes.", "Aged 20", "Young"], "against": ["a", "b", "c"]})
    assert r.points_for == ["2 goals and 3 assists in 527 minutes", "Aged 20"]
    assert r.points_against == ["a", "b"]


def test_points_that_are_too_long_not_text_or_about_form_are_dropped():
    r = _check(**{"for": ["word " * 17, None, {"x": 1}, "In better form than most", "Aged 20"], "against": "not a list"})
    assert r.points_for == ["Aged 20"] and r.points_against == []


def test_a_figure_we_did_not_give_is_dropped():
    assert _check(against=["83% pass accuracy", "Only 8 appearances to judge from"]).points_against == [
        "Only 8 appearances to judge from"]


def test_a_thousands_comma_is_the_same_figure():
    c = _compare()
    facts = fit.build_facts(_player(stats={"minutes": 1255}), c)
    assert fit.check_answer({"verdict": "COVER", "for": ["1,255 minutes played"]}, facts, c).points_for == ["1,255 minutes played"]


def test_the_model_cant_change_the_verdict():
    assert _check(verdict="FILLS_A_GAP").verdict == "COVER"


@pytest.mark.parametrize("data", [[], None, "text"])
def test_an_answer_that_isnt_an_object_is_an_error(data):
    with pytest.raises(ValueError):
        fit.check_answer(data, {}, _compare())


def test_one_model_does_everything_unless_another_is_named_and_has_a_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_model", "deepseek/deepseek-chat")
    monkeypatch.setattr(settings, "analysis_llm_model", None)
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    assert ai_client.analysis_model() == "deepseek/deepseek-chat"
    monkeypatch.setattr(settings, "analysis_llm_model", "claude-opus-5-5")
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    assert ai_client.analysis_model() == "deepseek/deepseek-chat"
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    assert ai_client.analysis_model() == "claude-opus-5-5"


async def test_deepseek_is_told_not_to_think(monkeypatch):
    """Its V4 models would spend a short answer's whole allowance on thinking."""
    from types import SimpleNamespace as N
    calls = []

    async def completion(**kwargs):
        calls.append(kwargs)
        return N(usage=None, choices=[N(message=N(content="{}"))])

    monkeypatch.setattr(ai_client.litellm, "acompletion", completion)
    monkeypatch.setattr(settings, "llm_model", "deepseek/deepseek-v4-pro")
    await ai_client.chat([])
    await ai_client.chat_with_tools([], [])
    await ai_client.chat([], model="claude-opus-5-5")
    off = {"thinking": {"type": "disabled"}}
    assert [c.get("extra_body") for c in calls] == [off, off, None]
    # Claude's current models refuse a temperature.
    assert [c.get("temperature") for c in calls] == [0.2, 0.2, None]


def test_a_point_on_the_wrong_side_is_moved():
    facts = {"goals": 0, "contract": 12}
    fit_ = fit.check_answer({"verdict": "COVER", "for": ["Zero goals this season"],
                             "against": ["Contracts ending for two of your midfielders"]}, facts, _compare())
    assert fit_.points_against == ["Zero goals this season"]
    assert fit_.points_for == ["Contracts ending for two of your midfielders"]
    older = "Aged 20, older than your midfielders"
    both = fit.check_answer({"for": [older], "against": [older]}, fit.build_facts(_player(), _compare()), _compare())
    assert (both.points_for, both.points_against) == ([], [older])


# ── The endpoint ───────────────────────────────────────────────────────────────


@pytest.fixture
def model(monkeypatch):
    """Answers with `model.answer`, and keeps the request LiteLLM was given."""
    class Fake:
        answer = json.dumps({"verdict": "FILLS_A_GAP", "for": [], "against": []})
        calls: list[dict] = []

    async def completion(**kwargs):
        from types import SimpleNamespace as N
        Fake.calls.append(kwargs)
        return N(usage=N(prompt_tokens=1_000_000, completion_tokens=0),
                 choices=[N(message=N(content=Fake.answer))])

    Fake.calls = []
    monkeypatch.setattr(ai_client.litellm, "acompletion", completion)
    monkeypatch.setattr(settings, "llm_model", "deepseek/deepseek-chat")
    monkeypatch.setattr(settings, "deepseek_api_key", "deepseek-key")
    monkeypatch.setattr(settings, "anthropic_api_key", "anthropic-key")
    fit._cache.clear()
    return Fake


async def _target(db, position="MID") -> uuid.UUID:
    from app.players.models import Player, PlayerPosition
    p = Player(name="J. Manzambi", age=20, position=PlayerPosition(position) if position else None)
    db.add(p)
    await db.commit()
    return p.id


async def test_the_endpoint_uses_the_app_model_and_caches(client: AsyncClient, db, model):
    from app.ai import usage

    headers = _auth_headers(await _register(client, "fit_buyer@test.com", club_name="Fit Buyers"))
    pid = await _target(db)
    before = usage.get_stats()["total_cost_usd"]
    r = await client.get(f"/ai/player-fit/{pid}", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"verdict": "FILLS_A_GAP", "reason": "Fit Buyers have no midfielders.",
                        "points_for": [], "points_against": [], "cached": False}
    call = model.calls[0]
    assert (call["model"], call["api_key"]) == ("deepseek/deepseek-chat", "deepseek-key")
    prompt = call["messages"][1]["content"]
    assert "fills a gap" in prompt  # told, not asked
    assert call["temperature"] == 0.2 and call["response_format"] == {"type": "json_object"}
    assert usage.get_stats()["total_cost_usd"] > before
    assert (await client.get(f"/ai/player-fit/{pid}", headers=headers)).json()["cached"] is True
    assert len(model.calls) == 1


async def test_a_fenced_answer_is_read(client: AsyncClient, db, model):
    headers = _auth_headers(await _register(client, "fit_fence@test.com", club_name="Fit Fence"))
    model.answer = 'Here it is:\n```json\n{"verdict": "COVER"}\n```'
    r = await client.get(f"/ai/player-fit/{await _target(db)}", headers=headers)
    assert r.json()["verdict"] == "FILLS_A_GAP"


@pytest.mark.parametrize("answer", [None, "Sorry, no.", "[]"])
async def test_an_unusable_answer_says_so_plainly_and_is_not_kept(client: AsyncClient, db, model, answer):
    headers = _auth_headers(await _register(client, "fit_bad@test.com", club_name="Fit Bad"))
    model.answer = answer
    r = await client.get(f"/ai/player-fit/{await _target(db)}", headers=headers)
    assert r.status_code == 502
    assert r.json()["detail"] == "We couldn't check the fit just now. Try again in a minute."
    assert not fit._cache


async def test_no_position_and_no_player(client: AsyncClient, db, model):
    headers = _auth_headers(await _register(client, "fit_none@test.com", club_name="Fit None"))
    assert (await client.get(f"/ai/player-fit/{await _target(db, None)}", headers=headers)).status_code == 422
    assert (await client.get(f"/ai/player-fit/{uuid.uuid4()}", headers=headers)).status_code == 404
    assert model.calls == []


async def test_the_stats_are_the_whole_season_not_one_competition(client: AsyncClient, db, model):
    from app.stats.models import PlayerStats

    headers = _auth_headers(await _register(client, "fit_stats@test.com", club_name="Fit Stats"))
    pid = await _target(db)
    for league, season, apps, minutes, goals in (("Premier League", "2026", 8, 527, 2), ("Champions League", "2026", 3, 209, 1),
                                                 ("Friendlies Clubs", "2026", 4, 300, 5), ("Bundesliga", "2025", 30, 2500, 4)):
        db.add(PlayerStats(player_id=pid, vendor="api_football", season=season, team_name="Aston Villa", league_id=league, league_name=league,
                           appearances=apps, minutes=minutes, goals=goals, assists=0))
    await db.commit()
    assert (await client.get(f"/ai/player-fit/{pid}", headers=headers)).status_code == 200
    prompt = model.calls[0]["messages"][1]["content"]
    for line in ('"season": "2026/27"', '"appearances": 11', '"minutes": 736', '"goals": 3'):
        assert line in prompt
