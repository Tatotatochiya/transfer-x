"""A club's squad, read by position: the scout report, the players to look at
first, and the shortlist review.

TransferEx counts, compares, prices and picks the candidates. The model says
what it means in a few short sentences, and chooses from what it is given:
left to read a raw squad list it named left-backs and holding midfielders from
memory (we only hold four positions) and made up scores.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import fit
from app.ai.assist import _contract_ends, _dumps, _llm_json, _short_money
from app.ai.context import latest_season
from app.ai.text import clean, figure

POSITIONS = tuple(fit.MINIMUM)
OLD = 31
NEEDS, PICKS, CANDIDATES = 3, 5, 12
_CACHE_TTL = 1800
_cache: dict[str, tuple[float, dict]] = {}


def _cached(key: str, refresh: bool) -> dict | None:
    hit = _cache.get(key)
    return {**hit[1], "cached": True} if hit and not refresh and time.monotonic() - hit[0] < _CACHE_TTL else None


def _keep(key: str, result: dict) -> dict:
    _cache[key] = (time.monotonic(), result)
    return {**result, "cached": False}


@dataclass
class Member:
    id: uuid.UUID
    name: str
    age: int | None
    position: str | None
    form: float | None      # None when there's no form, or no recent match
    contract_end: date | None


async def members(db: AsyncSession, club_id: uuid.UUID) -> list[Member]:
    from app.players.models import Player
    from app.stats.models import PlayerForm

    rows = (await db.execute(
        select(Player, PlayerForm.form_score).outerjoin(PlayerForm, PlayerForm.player_id == Player.id)
        .where(Player.current_club_id == club_id).order_by(Player.name)
    )).all()
    ends = await _contract_ends(db, [p for p, _ in rows])
    return [Member(p.id, p.name, p.age, p.position.value if p.position else None,
                   float(form) if form else None, ends.get(p.id)) for p, form in rows]


def _average(values) -> float | None:
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def by_position(squad: list[Member], usual_form: dict[str, float], today: date | None = None) -> list[dict]:
    """One row a position: how many, how old, how long left, how they're
    playing against the same position at other clubs, and what that adds up to."""
    soon = (today or date.today()) + timedelta(days=365)
    known_form = any(m.form for m in squad)
    out = []
    for pos in POSITIONS:
        group = [m for m in squad if m.position == pos]
        playing = [m for m in group if m.form]
        # Without form for anyone at the club, everyone counts.
        active = playing if known_form else group
        ending = sum(m.contract_end is not None and m.contract_end <= soon for m in group)
        old = sum((m.age or 0) >= OLD for m in active)
        form, usual, least = _average(m.form for m in playing), usual_form.get(pos), fit.MINIMUM[pos]
        gap = form - usual if form is not None and usual is not None else None
        age = _average(m.age for m in active)
        if len(group) < least:
            status = "SHORT"
        elif len(group) - ending < least:
            status = "SHORT_SOON"
        elif len(active) < least:
            status = "FEW_PLAYING"
        elif old >= 2 and old * 3 >= len(active):  # one older player is no trend
            status = "AGEING"
        else:
            status = "COVERED"
        out.append({
            "position": pos, "players": len(group), "should_have_at_least": least,
            "played_recently": len(playing) if known_form else None,
            "average_age": round(age) if age is not None else None, "aged_31_or_over": old,
            "contracts_ending_within_12_months": ending,
            "average_form": round(form) if form is not None else None,
            "form_against_the_same_position_at_other_clubs":
                None if gap is None else "better" if gap > 3 else "worse" if gap < -3 else "about the same",
            "status": status,
        })
    return out


async def usual_form(db: AsyncSession) -> dict[str, float]:
    """The average form of players at TransferEx clubs, by position. It
    differs a lot (goalkeepers about 28, forwards 51), so a position is only
    ever compared with itself."""
    from app.players.models import Player
    from app.stats.models import PlayerForm

    rows = (await db.execute(
        select(Player.position, func.avg(PlayerForm.form_score)).join(PlayerForm, PlayerForm.player_id == Player.id)
        .where(Player.current_club_id.is_not(None), Player.position.is_not(None), PlayerForm.form_score > 0)
        .group_by(Player.position)
    )).all()
    return {p.value: float(v) for p, v in rows}


STATUS_WORDS = {
    "SHORT": "fewer players than a squad should have",
    "SHORT_SOON": "short once this year's contracts end",
    "FEW_PLAYING": "enough players, but too few have played lately",
    "AGEING": "a third or more of those playing are 31 or over",
    "COVERED": "enough players",
}


def _need(row: dict) -> tuple[int, int]:
    """Lower is more pressing: too few players, then worse form than other clubs'."""
    form = {"worse": 0, "about the same": 1, "better": 3}.get(row["form_against_the_same_position_at_other_clubs"], 2)
    return ("SHORT", "SHORT_SOON", "FEW_PLAYING", "AGEING", "COVERED").index(row["status"]), form


def _table_facts(table: list[dict]) -> list[dict]:
    return [{k: v for k, v in {**row, "status": STATUS_WORDS[row["status"]]}.items() if v is not None} for row in table]


# ── Scout report ───────────────────────────────────────────────────────────────


async def squad_report(db: AsyncSession, club, user_id: uuid.UUID, refresh: bool = False) -> dict:
    key = f"report:{club.id}"
    if (hit := _cached(key, refresh)) is not None:
        return hit
    squad = await members(db, club.id)
    if not squad:
        raise ValueError("Your squad has no players on TransferEx yet.")
    table = by_position(squad, await usual_form(db))
    today = date.today()
    ending = sorted((m for m in squad if m.contract_end and m.contract_end <= today + timedelta(days=365)),
                    key=lambda m: (m.contract_end, m.name))
    old = sorted((m for m in squad if (m.age or 0) >= OLD and (m.form or not any(x.form for x in squad))),
                 key=lambda m: (-m.age, m.name))
    best = sorted((m for m in squad if m.form), key=lambda m: -m.form)[:3]
    facts = {
        "positions": _table_facts(table),
        "contracts_ending_within_12_months": [
            {"player": m.name, "position": m.position, "ends": m.contract_end.isoformat()} for m in ending[:8]],
        "aged_31_or_over_and_playing": [{"player": m.name, "position": m.position, "age": m.age} for m in old[:8]],
        "in_the_best_form": [{"player": m.name, "position": m.position} for m in best],
    }
    data = await _llm_json("SQUAD_REPORT_USER", user_id=user_id, endpoint="squad-analysis", max_tokens=600,
                           club_name=club.name, facts_json=_dumps(facts))
    needs: list[dict] = []
    for row in data.get("needs") or []:
        pos = row.get("position") if isinstance(row, dict) else None
        reason = clean(row.get("reason"), facts, 22) if pos in POSITIONS else ""
        if reason and pos not in {n["position"] for n in needs}:
            level = row.get("priority")
            needs.append({"position": pos, "priority": level if level in ("high", "medium", "low") else "medium", "reason": reason})
    age = _average(m.age for m in squad)
    return _keep(key, {
        "summary": clean(data.get("summary"), facts, 40),
        "figures": [figure("Players", len(squad)), *([figure("Average age", round(age))] if age else []),
                    figure("Contracts ending", len(ending), note="within a year"), figure("Aged 31 or over", len(old), note="of those playing")],
        "positions": table,
        "needs": needs[:NEEDS],
        "contracts": [{"player_id": str(m.id), "name": m.name, "position": m.position, "ends": m.contract_end.isoformat()}
                      for m in ending[:8]],
        "contracts_total": len(ending),
    })


# ── Players to look at first ───────────────────────────────────────────────────


async def _seasons(db: AsyncSession, players) -> dict:
    return {p.id: await latest_season(db, p) for p in players}


async def recommendations(db: AsyncSession, club, user_id: uuid.UUID, *, position: str | None = None,
                          max_budget: float | None = None, min_age: int | None = None, max_age: int | None = None,
                          refresh: bool = False) -> dict:
    """Players this club could sign, in better form than its average in that
    position and within its budget; the best few of each go to the model."""
    from app.clubs.models import Club, ClubFinance
    from app.lite.service import player_prices
    from app.players.models import Player, PlayerStatus, PlayerVisibility
    from app.stats.models import PlayerForm

    position = position if position in POSITIONS else None
    key = f"picks:{club.id}:{position}:{max_budget}:{min_age}:{max_age}"
    if (hit := _cached(key, refresh)) is not None:
        return hit
    table = by_position(await members(db, club.id), await usual_form(db))
    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club.id))).scalar_one_or_none()
    left = float(finance.transfer_remaining) if finance else None
    limits = [x for x in (left, max_budget) if x is not None]
    budget = min(limits) if limits else None

    q = (select(Player, PlayerForm.form_score, Club.name)
         .join(PlayerForm, PlayerForm.player_id == Player.id).outerjoin(Club, Club.id == Player.current_club_id)
         .where(Player.status.in_([PlayerStatus.CONTRACTED, PlayerStatus.FREE_AGENT]),
                Player.visibility != PlayerVisibility.PRIVATE, Player.position.is_not(None), PlayerForm.form_score > 0,
                or_(Player.current_club_id.is_(None), Player.current_club_id != club.id)))
    if min_age is not None:
        q = q.where(Player.age >= min_age)
    if max_age is not None:
        q = q.where(Player.age <= max_age)
    ours = {r["position"]: r["average_form"] or 0 for r in table}
    rows = [(p, float(form), at) for p, form, at in (await db.execute(q)).all()
            if p.position.value in ([position] if position else POSITIONS) and float(form) > ours[p.position.value]]
    prices = await player_prices(db, [p for p, *_ in rows])
    pool = []
    for p, form, at in rows:
        price, basis, sale = prices.get(p.id, (None, None, None))
        if price is None or (budget is not None and price > budget):
            continue
        for_sale = sale is not None or p.open_to_offers or basis == "free agent"
        # For sale counts for ten points of form: he can actually be had.
        pool.append((form - ours[p.position.value] + (10 if for_sale else 0), p, form, at, price, basis, sale, for_sale))
    pool.sort(key=lambda r: (-r[0], r[1].name))
    each = CANDIDATES if position else CANDIDATES // len(POSITIONS)
    shown = [r for pos in POSITIONS for r in [r for r in pool if r[1].position.value == pos][:each]]
    if not shown:
        return _keep(key, {"recommendations": [], "total_candidates": 0, "budget": budget})
    seasons = await _seasons(db, [r[1] for r in shown])
    options = {}
    for _, p, form, at, price, basis, sale, for_sale in shown:
        season = seasons[p.id]
        options[str(p.id)] = {
            "player_id": str(p.id), "sale_id": str(sale.id) if sale is not None else None, "name": p.name,
            "position": p.position.value, "age": p.age, "club": at, "price": price, "price_basis": basis,
            "form": round(form), "for_sale": for_sale, **{k: season.get(k) for k in ("appearances", "goals", "assists")},
        }
    facts = {
        # Without our averages: next to a player's form, the model mixed age and form up.
        "your_positions": [{k: v for k, v in r.items() if k not in ("average_form", "average_age", "should_have_at_least")}
                           for r in _table_facts(table) if position in (None, r["position"])],
        "players": [{**{k: v for k, v in o.items() if v is not None and k not in ("sale_id", "price", "price_basis")},
                     "price": _short_money(o["price"]) if o["price"] else "free"} for o in options.values()],
    }
    data = await _llm_json("MARKET_RECOMMENDATIONS_USER", user_id=user_id, endpoint="recommendations", max_tokens=700,
                           club_name=club.name, facts_json=_dumps(facts))
    picks: list[dict] = []
    for row in data.get("picks") or []:
        option = options.pop(str(row.get("player_id")), None) if isinstance(row, dict) else None
        if option is not None:
            picks.append({**option, "reason": clean(row.get("reason"), facts, 22)})
    # The position in most need first; the model's order within each.
    need = {r["position"]: _need(r) for r in table}
    picks = sorted(picks[:PICKS], key=lambda p: need[p["position"]])
    return _keep(key, {"recommendations": picks, "total_candidates": len(pool), "budget": budget})


def _without_form(note: str) -> str:
    """The comparison already says who is in better form: keep the rest."""
    return ", ".join(p for p in re.split(r"[,;] (?:but |and )?", note) if not re.search(r"\bform\b", p, re.I))


# ── Shortlist review ───────────────────────────────────────────────────────────


async def review_shortlist(db: AsyncSession, shortlist_id: uuid.UUID, club, user_id: uuid.UUID, refresh: bool = False) -> dict:
    """Squad fit for every player on a shortlist at once (app/ai/fit.py)."""
    from app.lite.service import player_prices
    from app.players.models import Player
    from app.scouting.models import Shortlist, ShortlistItem
    from app.stats.models import PlayerForm

    shortlist = await db.get(Shortlist, shortlist_id)
    if shortlist is None or shortlist.club_id != club.id:
        raise ValueError("Shortlist not found")
    rows = (await db.execute(
        select(Player, PlayerForm.form_score).join(ShortlistItem, ShortlistItem.player_id == Player.id)
        .outerjoin(PlayerForm, PlayerForm.player_id == Player.id)
        .where(ShortlistItem.shortlist_id == shortlist_id).order_by(ShortlistItem.priority, Player.name)
    )).all()
    if not rows:
        raise ValueError("This shortlist has no players yet.")
    key = f"shortlist:{club.id}:{shortlist_id}:{hash(tuple(str(p.id) for p, _ in rows))}"
    if (hit := _cached(key, refresh)) is not None:
        return hit
    squad = await members(db, club.id)
    prices = await player_prices(db, [p for p, _ in rows])
    seasons = await _seasons(db, [p for p, _ in rows])
    reviewed, told = [], []
    for p, form in rows:
        pid, pos = str(p.id), p.position.value if p.position else None
        out = {"player_id": pid, "name": p.name, "position": pos, "age": p.age, "price": prices.get(p.id, (None,))[0],
               "form": round(float(form)) if form else None, "verdict": None, "note": "",
               "comparison": "TransferEx doesn't know his position, so there's nobody to compare him with."}
        if pos:
            rivals = [{"name": m.name, "age": m.age, "form": m.form, "contract_end": m.contract_end}
                      for m in squad if m.position == pos and m.id != p.id]
            c = fit.compare(
                {"position": pos, "form_score": float(form) if form else None, "stats": seasons[p.id]}, club.name, rivals)
            out["comparison"], out["verdict"] = c.reason(), c.verdict().value
            told.append({"player_id": pid, "name": p.name, "age": p.age, "position": pos,
                         **seasons[p.id], **fit.average_age_worth_saying(p.age, c),
                         "comparison": c.reason(), "verdict": fit.VERDICT_WORDS[c.verdict()]})
        reviewed.append(out)
    covered = {r["position"] for r in reviewed}
    table = by_position(squad, await usual_form(db))
    missing = [r["position"] for r in table if r["status"] in ("SHORT", "SHORT_SOON", "FEW_PLAYING") and r["position"] not in covered]
    facts = {"players": told}
    data = await _llm_json(
        "SHORTLIST_REVIEW_USER", user_id=user_id, endpoint="shortlist-review", max_tokens=300 + 90 * len(told), club_name=club.name,
        facts_json=_dumps(facts)) if told else {}
    answers = {str(a.get("player_id")): a for a in data.get("players") or [] if isinstance(a, dict)}
    for out in reviewed:
        # Without his id: its digits aren't figures, and would let an invented one through.
        own = next(({k: v for k, v in t.items() if k != "player_id"} for t in told if t["player_id"] == out["player_id"]), None)
        if own:
            note = answers.get(out["player_id"], {}).get("note")
            out["note"] = fit.usable(_without_form(clean(note)), own) or ""
    return _keep(key, {
        "summary": clean(data.get("summary"), facts, 38),
        "players": reviewed,
        "missing_positions": missing,
        "figures": [figure("Players", len(reviewed)),
                    figure("Fill a gap", sum(r["verdict"] == "FILLS_A_GAP" for r in reviewed)),
                    figure("Upgrades", sum(r["verdict"] == "UPGRADE" for r in reviewed)),
                    figure("Not needed", sum(r["verdict"] == "NOT_NEEDED" for r in reviewed))],
    })
