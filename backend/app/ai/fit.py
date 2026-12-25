"""Squad fit: would this player help this club? One verdict, the comparison
behind it, and at most four short points.

TransferEx counts the squad, ranks form and writes the comparison. The model
picks a verdict from those the figures allow, and words the points. (Left to
compare form itself, it got it wrong.) A point that is too long, talks about
form, or has a figure that isn't in the facts never reaches the page.
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import analysis_model, chat
from app.ai.context import build_player_context
from app.ai.prompts import get_prompt
from app.ai.schemas import FitVerdict, PlayerFitResponse

logger = logging.getLogger(__name__)

POINTS = 2             # for, and against
POINT_WORDS = 16       # the prompt asks for 12
SMALL_SAMPLE_MINUTES = 900

# What a squad should carry, as on My Club (squadSummary.ts).
MINIMUM = {"GK": 2, "DEF": 4, "MID": 4, "FWD": 3}

_PLURAL = {"GK": "goalkeepers", "DEF": "defenders", "MID": "midfielders", "FWD": "forwards"}
_SINGULAR = {"GK": "goalkeeper", "DEF": "defender", "MID": "midfielder", "FWD": "forward"}

_MEANING = {
    FitVerdict.FILLS_A_GAP: "they are short in that position, or about to be",
    FitVerdict.UPGRADE: "they have enough players there, but this one is better than most of them",
    FitVerdict.COVER: "one more option, not clearly better",
    FitVerdict.NOT_NEEDED: "they have enough, and signing this player wouldn't improve them",
}

_CACHE_TTL = 3600
_cache: dict[str, tuple[float, PlayerFitResponse]] = {}


class NoPosition(Exception):
    """There's nobody to compare a player with when we don't know where they play."""


def _round(v) -> int | None:
    return None if v is None else round(float(v))


@dataclass
class Comparison:
    """The player against the club's own, in the same position."""
    club: str
    position: str
    count: int        # the club's players there
    ranked: int       # of those, how many have a form score; 0 when the player has none
    better: int       # of those, how many are in better form
    average_age: int | None
    ending: int       # contracts ending within 12 months

    def allowed(self) -> list[FitVerdict]:
        """The verdicts these figures don't contradict."""
        verdicts = [FitVerdict.COVER]
        if self.count - self.ending < MINIMUM[self.position]:
            verdicts.append(FitVerdict.FILLS_A_GAP)
        if self.ranked and self.better * 2 < self.ranked:
            verdicts.append(FitVerdict.UPGRADE)
        else:
            verdicts.append(FitVerdict.NOT_NEEDED)
        return verdicts

    def reason(self) -> str:
        if not self.count:
            return f"{self.club} have no {_PLURAL[self.position]}."
        text = f"{self.club} have {self.count} {(_SINGULAR if self.count == 1 else _PLURAL)[self.position]}"
        if self.ranked:
            text += f", {self.better or 'none'} in better form"
        if self.ending and self.count - self.ending < MINIMUM[self.position]:
            text += f". {self.ending} of their contracts end{'s' if self.ending == 1 else ''} within a year"
        return f"{text}."


def compare(player: dict, club_name: str, rivals: list[dict], today: date | None = None) -> Comparison:
    """`rivals`: name, age, form (0-100) and contract_end (a date); each but the name may be None."""
    soon = (today or date.today()) + timedelta(days=365)
    form = _round(player.get("form_score"))
    ages = [r["age"] for r in rivals if r["age"] is not None]
    scores = [_round(r["form"]) for r in rivals if r["form"] is not None] if form is not None else []
    return Comparison(
        club=club_name, position=player["position"], count=len(rivals),
        ranked=len(scores), better=sum(f > form for f in scores),
        average_age=round(sum(ages) / len(ages)) if ages else None,
        ending=sum(r["contract_end"] is not None and r["contract_end"] <= soon for r in rivals),
    )


def build_facts(player: dict, c: Comparison) -> dict:
    """What the model is given: no wages, budgets or names of the club's players."""
    stats = player.get("stats") or {}
    minutes = stats.get("minutes")
    return {
        "player": {
            "name": player["name"], "age": player.get("age"), "position": _SINGULAR[c.position],
            "club": player.get("current_club"),
            **{k: stats[k] for k in ("season", "appearances", "minutes", "goals", "assists") if stats.get(k) is not None},
            "few_minutes_to_judge_from": minutes is not None and minutes < SMALL_SAMPLE_MINUTES,
        },
        "comparison_already_on_the_page": c.reason(),
        f"{_PLURAL[c.position]}_your_club_should_have_at_least": MINIMUM[c.position],
        "average_age_of_your_players_there": c.average_age,
        # Left out at nought: the model made a point of it.
        **({"your_contracts_there_ending_within_12_months": c.ending} if c.ending else {}),
    }


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text.replace(", ", " "))}


def _usable(point, allowed: set[str]) -> str | None:
    point = point.strip().rstrip(".") if isinstance(point, str) else ""
    if not point:
        return None
    if (len(point.split()) > POINT_WORDS or re.search(r"\bform\b", point, re.I) or not _numbers(point) <= allowed):
        logger.info("Squad fit: dropped a point: %r", point)
        return None
    return point


def check_answer(data, facts: dict, c: Comparison) -> PlayerFitResponse:
    """The model's answer, held to the limits. Raises ValueError without a known verdict."""
    if not isinstance(data, dict):
        raise ValueError("Squad fit: the answer isn't an object")
    verdict = FitVerdict(data.get("verdict"))
    if verdict not in c.allowed():
        logger.info("Squad fit: %s contradicts %s", verdict.value, c)
        verdict = FitVerdict.COVER
    allowed = _numbers(json.dumps(facts))

    def points(key: str) -> list[str]:
        items = data.get(key)
        return [p for p in (_usable(i, allowed) for i in items) if p][:POINTS] if isinstance(items, list) else []

    return PlayerFitResponse(verdict=verdict, reason=c.reason(), points_for=points("for"), points_against=points("against"))


async def _rivals(db: AsyncSession, club_id: uuid.UUID, player_id: uuid.UUID, position: str) -> list[dict]:
    from app.players.models import Contract, Player, PlayerPosition
    from app.stats.models import PlayerForm

    rows = (await db.execute(
        select(Player.id, Player.name, Player.age, PlayerForm.form_score)
        .outerjoin(PlayerForm, PlayerForm.player_id == Player.id)
        .where(Player.current_club_id == club_id, Player.position == PlayerPosition(position), Player.id != player_id)
        .order_by(Player.name)
    )).all()
    ends = dict((await db.execute(
        select(Contract.player_id, Contract.end_date)
        .where(Contract.player_id.in_([r.id for r in rows]), Contract.is_active == True)  # noqa: E712
    )).tuples().all())
    return [{"name": r.name, "age": r.age, "form": r.form_score, "contract_end": ends.get(r.id)} for r in rows]


async def assess_player_fit(
    db: AsyncSession,
    player_id: uuid.UUID,
    club_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
    force_refresh: bool = False,
) -> PlayerFitResponse:
    """Cached for an hour per player and club. ValueError when the player isn't
    there for this club; NoPosition when we don't know where they play."""
    from app.clubs.models import Club

    key = f"{player_id}:{club_id}"
    hit = _cache.get(key)
    if hit and not force_refresh and time.monotonic() - hit[0] < _CACHE_TTL:
        return hit[1].model_copy(update={"cached": True})

    player = await build_player_context(db, player_id, viewer_club_id=club_id)
    club = await db.get(Club, club_id)
    if not player or not club:
        raise ValueError("Player not found")
    position = player["position"]
    if position not in _PLURAL:
        raise NoPosition

    comparison = compare(player, club.name, await _rivals(db, club_id, player_id, position))
    facts = build_facts(player, comparison)
    verdicts = "\n".join(f'    "{v.value}": {_MEANING[v]}' for v in comparison.allowed())
    raw = await chat(
        [
            {"role": "system", "content": get_prompt("SYSTEM_ADVISOR")},
            {"role": "user", "content": get_prompt("PLAYER_FIT_USER").format(
                facts_json=json.dumps(facts, indent=1), verdicts=verdicts)},
        ],
        user_id=user_id, endpoint="player-fit", model=analysis_model(), max_tokens=16000, timeout=90,
    )
    # The object itself, whatever is around it (some models add a code fence).
    text = raw or ""
    try:
        data = json.loads(text[text.index("{"):text.rindex("}") + 1])
        result = check_answer(data, facts, comparison)
    except ValueError as exc:
        raise RuntimeError("Squad fit: no usable answer") from exc
    _cache[key] = (time.monotonic(), result)
    return result
