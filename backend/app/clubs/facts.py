"""What's going on at another club, from data we already hold
(docs/feature_spec/club-facts.md): contracts ending, regulars by position, who
hardly plays, and who has joined and left.

Facts, not conclusions, and every number is the length of the list behind it.
Everything read here is something a club can already see about another. Never
read its open deals, offers, enquiries, listings, wages or budgets: a fact
that moved when they did would give them away.
"""
import re
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.dates import add_months
from app.players.models import Contract, Player, PlayerTransfer, PlayerVisibility

ENDING_MONTHS = 18
LITTLE_PLAYED = 0.25     # of the league minutes he was available for
JOINED_LATE = (9, 1)     # joined since this day of the season: too soon to judge his minutes
MOVES_MONTHS = 12

POSITIONS = (("GK", "goalkeeper"), ("DEF", "defender"), ("MID", "midfielder"), ("FWD", "forward"))
# API-Football's labels for a row that isn't a permanent move.
_NOT_A_MOVE = re.compile(r"loan|raise", re.I)
_YOUTH = re.compile(r"\s+(U\d{2}|II|B)$", re.I)


class FactPlayer(BaseModel):
    id: uuid.UUID
    name: str
    position: str | None
    detail: str


class ClubFact(BaseModel):
    key: str
    text: str
    note: str | None = None
    players: list[FactPlayer]


class ClubFacts(BaseModel):
    facts: list[ClubFact]


class PlayerClubFacts(BaseModel):
    club_name: str
    lines: list[str]


@dataclass
class _Move:
    player: Player
    day: date
    other: str | None    # the club he came from, or went to


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _month(day: date) -> str:
    return f"{day:%b} {day.year}"


def _by_position(player: Player) -> tuple:
    order = [p for p, _ in POSITIONS]
    position = player.position.value if player.position else None
    return (order.index(position) if position in order else len(order), player.name, str(player.id))


def _row(player: Player, detail: str) -> FactPlayer:
    return FactPlayer(id=player.id, name=player.name, position=player.position.value if player.position else None, detail=detail)


async def for_club(db: AsyncSession, club, *, own: bool = False, today: date | None = None) -> list[ClubFact]:
    """The facts about `club`, leaving out any with nothing to say. `own`: the
    viewer is that club, and sees its private players too."""
    from app.feasibility import constants as fc
    from app.feasibility.service import Season
    from app.players.real_world import club_teams

    today = today or date.today()
    squad = await _squad(db, club.id, own)
    team = (await club_teams(db)).get(club.id)
    joined, left = await _moves(db, club.id, team, own, today)
    season = Season(today)
    ids = [p.id for p in squad]
    await season.load(db, ids, ids, None, {team} if team else set())

    facts = []
    known, ending = await _ending(db, club.id, squad, today)
    if ending:
        in_a_year = sum(end <= add_months(today, 12) for _, end in ending)
        if in_a_year == len(ending):
            text = f"{_ends(in_a_year)} within a year"
        else:
            text = f"{_ends(len(ending))} within {ENDING_MONTHS} months" + (f", {in_a_year} of them within a year" if in_a_year else "")
        facts.append(ClubFact(key="contracts", text=text, note=f"We know the end date for {known} of {_count(len(squad), 'player')}.",
                              players=[_row(p, f"Ends {end.day} {_month(end)}") for p, end in ending]))

    seasons = season.regular_seasons(team)
    regulars = [p for p in sorted(squad, key=_by_position) if p.position and season.is_regular(p.id, seasons)]
    if regulars:
        n = Counter(p.position.value for p in regulars)
        parts = [_count(n[key], word) if n[key] else f"no {word}s" for key, word in POSITIONS]
        when = "this season" if len(seasons) == 1 else "this season or last"
        facts.append(ClubFact(
            key="regulars", text=f"{_count(len(regulars), 'regular')}: {', '.join(parts[:-1])} and {parts[-1]}",
            note=f"A regular has played {fc.REGULAR_MINUTES} league minutes or more {when}, here or at another club.",
            players=[_row(p, f"{max(season.league_minutes(p.id, s) for s in seasons):,} league minutes") for p in regulars]))

    late = date(int(season.now), *JOINED_LATE)
    new = {m.player.id for m in joined if m.day >= late}
    shares = [(p, share) for p in squad if p.id not in new and (share := season.share_here(p.id, team)) is not None]
    little = sorted(((p, s) for p, s in shares if s < LITTLE_PLAYED), key=lambda x: (x[1], x[0].name))
    if little:
        facts.append(ClubFact(
            key="little_played",
            text=f"{_count(len(little), 'player')} {'has' if len(little) == 1 else 'have'} played under {LITTLE_PLAYED:.0%} of league minutes this season",
            note="Matches missed injured or suspended don't count against a player. Anyone who joined since 1 September is left out.",
            players=[_row(p, f"{int(s * 100)}% of league minutes") for p, s in little]))

    note = "Permanent moves we know of. Loans aren't included."
    for key, moves, word in (("joined", joined, "From"), ("left", left, "To")):
        if moves:
            facts.append(ClubFact(
                key=key, text=f"{_count(len(moves), 'player')} {key} in the last {MOVES_MONTHS} months", note=note,
                players=[_row(m.player, f"{word} {m.other}, {_month(m.day)}" if m.other else _month(m.day)) for m in moves]))
    return facts


async def for_player(db: AsyncSession, club, player: Player, *, today: date | None = None) -> list[str]:
    """At most two lines about `club` that bear on this player: who else plays
    where he does. How many regulars they have is already among the reasons in
    "Can we sign him?"."""
    from app.players.real_world import club_teams

    word = dict(POSITIONS).get(player.position.value) if player.position else None
    if word is None:
        return []
    today = today or date.today()
    joined, left = await _moves(db, club.id, (await club_teams(db)).get(club.id), False, today)
    came, went = (sum(m.player.position == player.position and m.player.id != player.id for m in moves) for moves in (joined, left))
    lines = []
    period = f"in the last {MOVES_MONTHS} months"
    if came and went:
        lines.append(f"{_count(came, word)} joined {period} and {went} left")
    elif came or went:
        lines.append(f"{_count(came or went, word)} {'joined' if came else 'left'} {period}")
    mates = [p for p in await _squad(db, club.id, False) if p.position == player.position and p.id != player.id]
    _, ending = await _ending(db, club.id, mates, today)
    soon = sum(end <= add_months(today, 12) for _, end in ending)
    if soon:
        lines.append(f"{soon} other {word}{'' if soon == 1 else 's'} {'has a contract' if soon == 1 else 'have contracts'} ending within a year")
    return lines


def _ends(n: int) -> str:
    return "1 contract ends" if n == 1 else f"{n} contracts end"


async def _squad(db: AsyncSession, club_id: uuid.UUID, own: bool) -> list[Player]:
    q = select(Player).where(Player.current_club_id == club_id)
    if not own:
        q = q.where(Player.visibility != PlayerVisibility.PRIVATE)
    return list((await db.execute(q)).scalars())


async def _ending(db: AsyncSession, club_id: uuid.UUID, players: list[Player], today: date) -> tuple[int, list[tuple[Player, date]]]:
    """(contracts with a known end, those ending soon, soonest first). The
    contract here comes before the imported date, as on the player page. A
    player on loan here isn't counted: his contract here ends when the loan does."""
    from app.loans.service import get_active_loans_for_players
    from app.players.service import imported_contract_end

    by_id = {p.id: p for p in players}
    if not by_id:
        return 0, []
    loans = await get_active_loans_for_players(db, list(by_id))
    ends = {p.id: end for p in players if p.id not in loans and (end := imported_contract_end(p, today))}
    ends |= {pid: end for pid, end in (await db.execute(
        select(Contract.player_id, Contract.end_date)
        .where(Contract.player_id.in_(list(by_id)), Contract.club_id == club_id, Contract.is_active.is_(True),
               Contract.end_date.is_not(None))
        .order_by(Contract.created_at)
    )).all() if pid not in loans}
    limit = add_months(today, ENDING_MONTHS)
    soon = [(by_id[pid], end) for pid, end in ends.items() if today <= end <= limit]
    return len(ends), sorted(soon, key=lambda x: (x[1], x[0].name))


async def _moves(db: AsyncSession, club_id: uuid.UUID, team: str | None, own: bool, today: date) -> tuple[list[_Move], list[_Move]]:
    """(joined, left) in the last year, newest first, one entry a player.

    From API-Football's transfer histories, which often repeat a move a day or
    so apart or name the other club differently. A completed TransferEx deal
    counts only where deals are real ones (fee_evidence_deals), as it does for
    a player's last transfer. Someone who joined and has gone again is in
    `left`; someone still here isn't, whatever the feed says."""
    from app.clubs.models import Club
    from app.deals.models import Deal, DealStatus, DealType
    from app.demo.service import fee_evidence_deals

    since = add_months(today, -MOVES_MONTHS)
    found: dict[tuple[str, uuid.UUID], list[tuple[date, str | None]]] = defaultdict(list)
    if team:
        t = PlayerTransfer
        for pid, day, label, in_id, out_id, in_name, out_name in (await db.execute(
            select(t.player_id, t.transfer_date, t.fee_display, t.team_in_vendor_id, t.team_out_vendor_id, t.team_in_name, t.team_out_name)
            .where(or_(t.team_in_vendor_id == team, t.team_out_vendor_id == team), t.transfer_type == "Transfer",
                   t.transfer_date >= since, t.transfer_date <= today)
        )).all():
            same_club = in_id == out_id or _YOUTH.sub("", in_name or "") == _YOUTH.sub("", out_name or "")
            if same_club or _NOT_A_MOVE.search(label or ""):
                continue
            side, other = ("joined", out_name) if in_id == team else ("left", in_name)
            found[side, pid].append((day, other))
    seller_name, buyer_name = (select(Club.name).where(Club.id == col).scalar_subquery() for col in (Deal.seller_club_id, Deal.buyer_club_id))
    for pid, buyer, at, bought_from, sold_to in (await db.execute(
        select(Deal.player_id, Deal.buyer_club_id, Deal.completed_at, seller_name, buyer_name)
        .where(await fee_evidence_deals(db), Deal.status == DealStatus.COMPLETED, Deal.deal_type != DealType.LOAN,
               or_(Deal.buyer_club_id == club_id, Deal.seller_club_id == club_id), Deal.completed_at.is_not(None))
    )).all():
        if since <= at.date() <= today:
            side, other = ("joined", bought_from) if buyer == club_id else ("left", sold_to)
            found[side, pid].append((at.date(), other))
    if not found:
        return [], []

    q = select(Player, Club.name).outerjoin(Club, Club.id == Player.current_club_id).where(Player.id.in_({pid for _, pid in found}))
    if not own:
        q = q.where(Player.visibility != PlayerVisibility.PRIVATE)
    players = {p.id: (p, club_now) for p, club_now in (await db.execute(q)).all()}
    out: dict[str, list[_Move]] = {"joined": [], "left": []}
    for (side, pid), rows in found.items():
        if pid not in players:
            continue
        player, club_now = players[pid]
        if (player.current_club_id == club_id) != (side == "joined"):
            continue
        rows.sort(key=lambda r: r[0], reverse=True)
        names = [name for _, name in rows if name]
        # The feed sometimes names the wrong buyer beside the right one.
        other = club_now if side == "left" and club_now in names else Counter(names).most_common(1)[0][0] if names else None
        out[side].append(_Move(player, rows[0][0], other))
    for moves in out.values():
        moves.sort(key=lambda m: (-m.day.toordinal(), m.player.name))
    return out["joined"], out["left"]
