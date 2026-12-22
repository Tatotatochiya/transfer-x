"""Where API-Football says a player is, against his TransferEx registration.

On TransferEx a player's club changes only through a deal. Real football
moves on regardless: a player can join another club or go out on loan while
his (demo) contract still has him where he was. This module notices that,
and lets TransferEx staff act on it: `apply_move` corrects the registration
(audited, with a reason), `dismiss_move` leaves it as it is and stops
reporting that move. Neither moves any money; a correction isn't a transfer.

Two kinds of evidence, both from stored API-Football data:
- **his latest transfer** (player_transfers), if it happened this season and
  after his TransferEx contract started;
- **who he has played for this season** (club rows in player_stats, dated by
  his latest game for that team in player_fixture_ratings).

The newest piece of evidence wins: a player who played for Arsenal in August
and joined Al-Hilal in September has moved, even though Al-Hilal's games
aren't tracked. When it names a team other than the one he's registered to,
that is a mismatch.

A TransferEx club is matched to its API-Football team by the team most of its
squad came from (the demo clubs were built from those squads), else by name.

TransferEx's own deals count too (2026-10-21):
- **TransferEx moved him first.** After a completed TransferEx deal into his
  club, games and transfers dated before it are API-Football catching up, not
  a move. A game for the club he was bought from *after* it is a
  contradiction (`case` "behind_transferx"): either the TransferEx deal isn't
  real or the data is wrong. Only staff see it; it can be confirmed, never
  applied, since applying would undo a paid transfer.
- **He's in an open TransferEx deal.** If he is at the buying club in real
  life, the deal is catching up and nothing is reported. Otherwise the deal
  can't complete until staff confirm his registration or collapse the deal
  (`completion_hold`), unless the move is a loan, which doesn't change who
  holds his registration.
"""
from __future__ import annotations

import re
import uuid
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

_YOUTH = re.compile(r"\s+(U\d{2}|II|B)$", re.I)


def _kind(t) -> str:
    """What a transfer row was: a loan, the end of one, or a transfer."""
    raw = f"{t.transfer_type or ''} {t.fee_display or ''}".lower()
    if "return from loan" in raw or "back from loan" in raw:
        return "loan_return"
    return "loan" if (t.transfer_type or "").lower() == "loan" else "transfer"


def _fee(raw: str | None) -> str | None:
    """API-Football's fee field also holds the transfer type ("Transfer",
    "Return from loan"); only an amount or a free transfer is a fee."""
    if not raw:
        return None
    if raw.lower().startswith("free"):
        return "Free"
    return raw if any(ch.isdigit() for ch in raw) else None


def current_season(today: date | None = None) -> str:
    from app.players.ledger import season_of

    return season_of(today or date.today())


def season_start(season: str) -> date:
    """The summer window opens in June, before the season's first game."""
    return date(int(season), 6, 1)


async def club_teams(db: AsyncSession, *, playable_only: bool = False) -> dict[uuid.UUID, str]:
    """{club_id: API-Football team id} for every TransferEx club we can match."""
    from app.clubs.models import Club
    from app.loans.models import LoanStatus, PlayerLoan
    from app.players.models import Player
    from app.world.models import WorldTeam

    # Each player votes for his real-world team. A player on loan at the club
    # doesn't: his real-world team is still his parent club's.
    on_loan_here = select(PlayerLoan.id).where(
        PlayerLoan.player_id == Player.id,
        PlayerLoan.loanee_club_id == Player.current_club_id,
        PlayerLoan.status == LoanStatus.ACTIVE,
    ).exists()
    vote_q = (
        select(Player.current_club_id, WorldTeam.vendor_id, WorldTeam.name)
        .join(WorldTeam, WorldTeam.id == Player.world_team_id)
        .where(Player.current_club_id.is_not(None), ~on_loan_here)
    )
    if playable_only:
        vote_q = vote_q.join(Club, Club.id == Player.current_club_id).where(Club.playable.is_(True))
    rows = (await db.execute(vote_q)).all()
    votes: dict[uuid.UUID, Counter] = defaultdict(Counter)
    team_names: dict[str, str] = {}
    for club_id, team, team_name in rows:
        votes[club_id][team] += 1
        team_names[team] = (team_name or "").lower()
    club_names = dict((await db.execute(
        select(Club.id, func.lower(Club.name)).where(Club.id.in_(list(votes)))
    )).all()) if votes else {}

    def winner(club_id: uuid.UUID, counts: Counter) -> str:
        # Most votes; a tie goes to the team named like the club, then the
        # lowest team id, so the answer doesn't depend on row order.
        return min(counts, key=lambda t: (-counts[t], team_names.get(t) != club_names.get(club_id), t))

    out = {club_id: winner(club_id, c) for club_id, c in votes.items()}

    clubs_q = select(Club.id)
    if playable_only:
        clubs_q = clubs_q.where(Club.playable.is_(True))
    unmatched = [cid for cid in (await db.execute(clubs_q)).scalars() if cid not in out]
    if unmatched:
        by_name = dict((await db.execute(
            select(func.lower(Club.name), Club.id).where(Club.id.in_(unmatched))
        )).all())
        for name, team in (await db.execute(
            select(func.lower(WorldTeam.name), WorldTeam.vendor_id).where(func.lower(WorldTeam.name).in_(list(by_name)))
        )).all():
            out.setdefault(by_name[name], team)
    return out


async def check(db: AsyncSession, players, *, today: date | None = None) -> dict[uuid.UUID, dict]:
    """{player_id: mismatch} for players whose real-world club disagrees with
    TransferEx:
      - CONTRACTED players who left for another club in real life (departures)
      - EXTERNAL players who joined a playable TransferEx club in real life (arrivals)
    Dismissed moves aren't reported again unless the evidence points at another team."""
    from app.players.models import PlayerStatus

    departing = [p for p in players if p.current_club_id is not None and p.status == PlayerStatus.CONTRACTED]
    external = [p for p in players if p.current_club_id is None and p.status == PlayerStatus.EXTERNAL]
    out: dict[uuid.UUID, dict] = {}
    if departing:
        out.update(await _check_departures(db, departing, today=today))
    if external:
        out.update(await _check_arrivals(db, external, today=today))
    return out


async def _check_departures(db: AsyncSession, players, *, today: date | None = None) -> dict[uuid.UUID, dict]:
    """{player_id: mismatch} for contracted players whose real-world club isn't
    the one TransferEx has them registered to."""
    from app.clubs.models import Club
    from app.players.ledger import _countries
    from app.players.models import Contract, PlayerTransfer, RealWorldDismissal
    from app.stats.models import PlayerFixtureRating, PlayerStats
    from app.world.models import WorldLeague, WorldTeam

    if not players:
        return {}
    teams = await club_teams(db)
    players = [p for p in players if p.current_club_id in teams]
    if not players:
        return {}
    # Only playable clubs count as TransferEx destinations (relegated clubs with
    # playable=False are treated as outside clubs for loan/move handling).
    playable_teams = await club_teams(db, playable_only=True)
    team_to_club = {team: club_id for club_id, team in playable_teams.items()}
    ids = [p.id for p in players]
    season = current_season(today)
    start = season_start(season)

    transfers: dict = {}
    for t in (await db.execute(
        select(PlayerTransfer).where(PlayerTransfer.player_id.in_(ids), PlayerTransfer.transfer_date.is_not(None))
        .order_by(PlayerTransfer.transfer_date.desc())
    )).scalars():
        transfers.setdefault(t.player_id, t)
    contract_start = dict((await db.execute(
        select(Contract.player_id, Contract.start_date).where(Contract.player_id.in_(ids), Contract.is_active.is_(True))
    )).all())
    moved_in, open_deals = await _transferx_deals(db, ids)
    # A player in an open demo's deal isn't checked until it's reset or kept:
    # the demo moved him, not real football (app/demo).
    from app.demo.service import active_demo_ids

    demo_deals = await active_demo_ids(db, "deals")
    if demo_deals:
        from app.deals.models import Deal

        in_demo = set((await db.execute(select(Deal.player_id).where(Deal.id.in_(demo_deals)))).scalars())
        players = [p for p in players if p.id not in in_demo]

    countries = await _countries(db)
    stats = (await db.execute(select(PlayerStats).where(
        PlayerStats.player_id.in_(ids), PlayerStats.season == season, PlayerStats.appearances > 0,
        PlayerStats.team_vendor_id.is_not(None),
    ))).scalars().all()
    # Rows the league sync stored before 2026-10-12 have no competition name.
    league_names = dict((await db.execute(select(WorldLeague.league_id, WorldLeague.name).where(
        WorldLeague.league_id.in_({r.league_id for r in stats if r.league_id and not r.league_name}))
    )).all())
    played: dict = defaultdict(dict)  # player -> team -> (name, logo)
    for r in stats:
        name = r.team_name or ""
        competition = r.league_name or league_names.get(r.league_id) or ""
        if _YOUTH.sub("", name).lower() in countries or competition.lower().startswith("friendlies"):
            continue
        played[r.player_id].setdefault(r.team_vendor_id, (name, r.team_logo))
    last_game = {(pid, team): day for pid, team, day in (await db.execute(
        select(PlayerFixtureRating.player_id, PlayerFixtureRating.team_vendor_id, func.max(PlayerFixtureRating.fixture_date))
        .where(PlayerFixtureRating.player_id.in_(ids), PlayerFixtureRating.fixture_date >= start)
        .group_by(PlayerFixtureRating.player_id, PlayerFixtureRating.team_vendor_id)
    )).all()}

    team_names = dict((await db.execute(
        select(WorldTeam.vendor_id, WorldTeam.name).where(WorldTeam.vendor_id.in_(set(teams.values())))
    )).all())
    seen = {team for by_team in played.values() for team in by_team} | {t.team_in_vendor_id for t in transfers.values()}
    crests = dict((await db.execute(
        select(WorldTeam.vendor_id, WorldTeam.crest_url).where(WorldTeam.vendor_id.in_({t for t in seen if t}))
    )).all())
    club_names = dict((await db.execute(select(Club.id, Club.name))).all())
    dismissed = set((await db.execute(
        select(RealWorldDismissal.player_id, RealWorldDismissal.real_team_vendor_id)
        .where(RealWorldDismissal.player_id.in_(ids))
    )).all())
    # Skip players who already have an active PlayerLoan pointing at the real-world club.
    from app.loans.models import LoanStatus, PlayerLoan

    active_loan_rows = (await db.execute(
        select(PlayerLoan.player_id, PlayerLoan.loanee_club_id, PlayerLoan.loanee_world_team_id)
        .where(PlayerLoan.player_id.in_(ids), PlayerLoan.status == LoanStatus.ACTIVE)
    )).all()
    loan_wt_ids = {r.loanee_world_team_id for r in active_loan_rows if r.loanee_world_team_id}
    loan_wt_vendor = dict((await db.execute(
        select(WorldTeam.id, WorldTeam.vendor_id).where(WorldTeam.id.in_(loan_wt_ids))
    )).all()) if loan_wt_ids else {}
    active_loan_vendors: set[tuple[uuid.UUID, str]] = set()
    for pid, lc_id, lwt_id in active_loan_rows:
        if lc_id is not None and lc_id in playable_teams:
            active_loan_vendors.add((pid, playable_teams[lc_id]))
        if lwt_id is not None and lwt_id in loan_wt_vendor:
            active_loan_vendors.add((pid, loan_wt_vendor[lwt_id]))

    out = {}
    for p in players:
        registered = teams[p.current_club_id]
        registered_name = (team_names.get(registered) or club_names.get(p.current_club_id) or "").lower()
        # His latest TransferEx deal, when it brought him to his current club:
        # evidence from before it is API-Football catching up.
        tx = moved_in.get(p.id)
        tx = tx if tx is not None and tx.buyer_club_id == p.current_club_id else None
        tx_day = _day(tx.completed_at) if tx is not None else None
        evidence = []  # (date, priority, kind, team, name, logo, fee)
        for team, (name, logo) in played[p.id].items():
            day = last_game.get((p.id, team))
            if tx_day is not None and (day is None or day <= tx_day):
                continue
            evidence.append((day or start, 0, "playing", team, name, logo, None, day))
        t = transfers.get(p.id)
        began = contract_start.get(p.id)
        if (t is not None and t.team_in_vendor_id and t.transfer_date >= start and (began is None or t.transfer_date > began)
                and (tx_day is None or t.transfer_date > tx_day)):
            kind = _kind(t)
            evidence.append((t.transfer_date, 1, kind, t.team_in_vendor_id, t.team_in_name, t.team_in_crest_url,
                             t.fee_display, None))
        if not evidence:
            continue
        day, _, kind, team, name, logo, fee, last = max(evidence, key=lambda e: (e[0], e[1]))
        # His own club's youth or B side is still his club.
        if team == registered or _YOUTH.sub("", name or "").lower() == registered_name:
            continue
        if (p.id, team) in dismissed:
            continue
        if (p.id, team) in active_loan_vendors:
            continue
        deal = open_deals.get(p.id)
        if deal is not None and teams.get(deal.buyer_club_id) == team:
            continue  # he's at the buying club in real life: the deal is catching up
        behind = tx is not None and tx.seller_club_id is not None and teams.get(tx.seller_club_id) == team
        moved = t if t is not None and t.team_in_vendor_id == team and t.transfer_date >= start else None
        if kind == "playing" and moved is not None:
            kind, fee = _kind(moved), moved.fee_display
        logo = logo or (moved.team_in_crest_url if moved is not None else None) or crests.get(team)
        moved_on = moved.transfer_date if moved is not None else None
        out[p.id] = {
            "kind": kind,  # transfer | loan | loan_return | playing (seen playing there; no transfer on record)
            "registered_club_id": str(p.current_club_id),
            "registered_club": club_names.get(p.current_club_id),
            "real_team_vendor_id": team,
            "real_club": name,
            "real_club_logo": logo,
            "real_club_on_transferx_id": str(team_to_club[team]) if team in team_to_club else None,
            "moved_on": moved_on.isoformat() if moved_on else None,
            "fee": _fee(fee) if kind == "transfer" else None,
            "last_played": max((d for (pid, tm), d in last_game.items() if pid == p.id and tm == team), default=None),
            "season": season,
            # "moved": real football is ahead of TransferEx. "behind_transferx":
            # he plays on for the club TransferEx moved him from (staff only).
            "case": "behind_transferx" if behind else "moved",
            "transferx_move": {
                "from_club": club_names.get(tx.seller_club_id), "on": tx_day.isoformat(),
                "fee": float(tx.agreed_fee) if tx.agreed_fee is not None else None, "deal_id": str(tx.id),
            } if behind else None,
            "open_deal": {
                "id": str(deal.id), "stage": deal.stage.value, "status": deal.status.value,
                "buyer_club_id": str(deal.buyer_club_id), "buyer_club": club_names.get(deal.buyer_club_id),
                "seller_club_id": str(deal.seller_club_id) if deal.seller_club_id else None,
            } if deal is not None else None,
        }
        if out[p.id]["last_played"] is not None:
            out[p.id]["last_played"] = out[p.id]["last_played"].isoformat()
    return out


async def _check_arrivals(db: AsyncSession, players, *, today: date | None = None) -> dict[uuid.UUID, dict]:
    """{player_id: mismatch} for EXTERNAL players whom API-Football places at a
    playable TransferEx club (by current-season transfer, appearances, or squad
    listing), with no TransferEx contract yet."""
    from app.clubs.models import Club
    from app.demo.service import active_demo_ids
    from app.players.ledger import _countries
    from app.players.models import PlayerTransfer, RealWorldDismissal
    from app.stats.models import PlayerFixtureRating, PlayerStats
    from app.world.models import WorldLeague, WorldTeam

    if not players:
        return {}
    playable_teams = await club_teams(db, playable_only=True)
    if not playable_teams:
        return {}
    team_to_club = {team: club_id for club_id, team in playable_teams.items()}

    demo_deals = await active_demo_ids(db, "deals")
    if demo_deals:
        from app.deals.models import Deal

        in_demo = set((await db.execute(select(Deal.player_id).where(Deal.id.in_(demo_deals)))).scalars())
        players = [p for p in players if p.id not in in_demo]
    if not players:
        return {}

    ids = [p.id for p in players]
    season = current_season(today)
    start = season_start(season)

    wt_ids = {p.world_team_id for p in players if p.world_team_id is not None}
    world_teams = {
        t.id: t
        for t in (await db.execute(select(WorldTeam).where(WorldTeam.id.in_(wt_ids)))).scalars()
    } if wt_ids else {}

    transfers: dict = {}
    for t in (await db.execute(
        select(PlayerTransfer).where(PlayerTransfer.player_id.in_(ids), PlayerTransfer.transfer_date.is_not(None))
        .order_by(PlayerTransfer.transfer_date.desc())
    )).scalars():
        transfers.setdefault(t.player_id, t)

    moved_in, _open_deals = await _transferx_deals(db, ids)

    countries = await _countries(db)
    stats = (await db.execute(select(PlayerStats).where(
        PlayerStats.player_id.in_(ids), PlayerStats.season == season, PlayerStats.appearances > 0,
        PlayerStats.team_vendor_id.is_not(None),
    ))).scalars().all()
    missing_leagues = {r.league_id for r in stats if r.league_id and not r.league_name}
    league_names = dict((await db.execute(select(WorldLeague.league_id, WorldLeague.name).where(
        WorldLeague.league_id.in_(missing_leagues)))).all()) if missing_leagues else {}
    played: dict = defaultdict(dict)
    for r in stats:
        name = r.team_name or ""
        competition = r.league_name or league_names.get(r.league_id) or ""
        if _YOUTH.sub("", name).lower() in countries or competition.lower().startswith("friendlies"):
            continue
        played[r.player_id].setdefault(r.team_vendor_id, (name, r.team_logo))

    last_game = {(pid, team): day for pid, team, day in (await db.execute(
        select(PlayerFixtureRating.player_id, PlayerFixtureRating.team_vendor_id, func.max(PlayerFixtureRating.fixture_date))
        .where(PlayerFixtureRating.player_id.in_(ids), PlayerFixtureRating.fixture_date >= start)
        .group_by(PlayerFixtureRating.player_id, PlayerFixtureRating.team_vendor_id)
    )).all()}

    seen = set(team_to_club.keys()) | {team for by_team in played.values() for team in by_team}
    crests = dict((await db.execute(
        select(WorldTeam.vendor_id, WorldTeam.crest_url).where(WorldTeam.vendor_id.in_(seen))
    )).all()) if seen else {}
    club_names = dict((await db.execute(select(Club.id, Club.name).where(Club.playable.is_(True)))).all())
    dismissed = set((await db.execute(
        select(RealWorldDismissal.player_id, RealWorldDismissal.real_team_vendor_id)
        .where(RealWorldDismissal.player_id.in_(ids))
    )).all())
    # Skip players who already have an active PlayerLoan pointing at the real-world club.
    from app.loans.models import LoanStatus, PlayerLoan

    active_loan_rows = (await db.execute(
        select(PlayerLoan.player_id, PlayerLoan.loanee_club_id, PlayerLoan.loanee_world_team_id)
        .where(PlayerLoan.player_id.in_(ids), PlayerLoan.status == LoanStatus.ACTIVE)
    )).all()
    loan_wt_ids = {r.loanee_world_team_id for r in active_loan_rows if r.loanee_world_team_id}
    loan_wt_vendor = dict((await db.execute(
        select(WorldTeam.id, WorldTeam.vendor_id).where(WorldTeam.id.in_(loan_wt_ids))
    )).all()) if loan_wt_ids else {}
    active_loan_vendors: set[tuple[uuid.UUID, str]] = set()
    for pid, lc_id, lwt_id in active_loan_rows:
        if lc_id is not None and lc_id in playable_teams:
            active_loan_vendors.add((pid, playable_teams[lc_id]))
        if lwt_id is not None and lwt_id in loan_wt_vendor:
            active_loan_vendors.add((pid, loan_wt_vendor[lwt_id]))

    out: dict[uuid.UUID, dict] = {}
    for p in players:
        evidence = []
        for team, (name, logo) in played[p.id].items():
            day = last_game.get((p.id, team))
            evidence.append((day or start, 0, "playing", team, name, logo, None, day))
        t = transfers.get(p.id)
        if t is not None and t.team_in_vendor_id and t.transfer_date >= start:
            evidence.append((t.transfer_date, 1, _kind(t), t.team_in_vendor_id, t.team_in_name,
                             t.team_in_crest_url, t.fee_display, None))

        if evidence:
            day, _, kind, team, name, logo, fee, _last = max(evidence, key=lambda e: (e[0], e[1]))
            if team not in team_to_club:
                continue
            moved = t if t is not None and t.team_in_vendor_id == team and t.transfer_date >= start else None
            if kind == "playing" and moved is not None:
                kind, fee = _kind(moved), moved.fee_display
            logo = logo or (moved.team_in_crest_url if moved is not None else None) or crests.get(team)
            moved_on = moved.transfer_date if moved is not None else None
            lp = max((d for (pid, tm), d in last_game.items() if pid == p.id and tm == team), default=None)
        else:
            wt = world_teams.get(p.world_team_id) if p.world_team_id else None
            if wt is None or wt.vendor_id not in team_to_club:
                continue
            day = None
            kind = "squad"
            team = wt.vendor_id
            name = wt.name
            logo = wt.crest_url or crests.get(team)
            fee = None
            moved_on = None
            lp = None

        if (p.id, team) in dismissed:
            continue
        if (p.id, team) in active_loan_vendors:
            continue
        target_club_id = team_to_club[team]
        # Skip if a completed TransferEx deal already moved him out of this club
        # on or after the evidence date.
        tx = moved_in.get(p.id)
        if tx is not None and tx.seller_club_id == target_club_id:
            tx_day = _day(tx.completed_at)
            if day is None or tx_day >= day:
                continue

        out[p.id] = {
            "kind": kind,
            "registered_club_id": None,
            "registered_club": None,
            "real_team_vendor_id": team,
            "real_club": name or club_names.get(target_club_id),
            "real_club_logo": logo,
            "real_club_on_transferx_id": str(target_club_id),
            "moved_on": moved_on.isoformat() if moved_on else None,
            "fee": _fee(fee) if kind == "transfer" else None,
            "last_played": lp.isoformat() if lp is not None else None,
            "season": season,
            "case": "arrival",
            "transferx_move": None,
            "open_deal": None,
        }
    return out


def _day(dt) -> date:
    return dt.date() if hasattr(dt, "date") else dt


async def _transferx_deals(db: AsyncSession, ids) -> tuple[dict, dict]:
    """({player: his latest completed TransferEx deal}, {player: his open deal})."""
    from app.deals.models import Deal, DealStatus

    moved_in: dict = {}
    for d in (await db.execute(select(Deal).where(
            Deal.player_id.in_(ids), Deal.status == DealStatus.COMPLETED, Deal.completed_at.is_not(None))
            .order_by(Deal.completed_at.desc()))).scalars():
        moved_in.setdefault(d.player_id, d)
    open_deals = {d.player_id: d for d in (await db.execute(select(Deal).where(
        Deal.player_id.in_(ids), Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION]))
    )).scalars()}
    return moved_in, open_deals


def for_viewer(move: dict | None, *, staff: bool) -> dict | None:
    """What the player page may show: everything for TransferEx staff. Anyone
    else sees no "behind TransferEx" or "arrival" case (arrivals show the
    on_platform_club_id note on the player page instead) and nothing about his deals."""
    if move is None or staff:
        return move
    if move["case"] in ("behind_transferx", "arrival"):
        return None
    return {**move, "open_deal": None, "transferx_move": None}


async def list_moves(db: AsyncSession, *, today: date | None = None) -> dict:
    """Every contracted player whose real-world club differs from his
    TransferEx one, plus external players whom API-Football places at a
    playable TransferEx club, for Admin → Real-world moves."""
    from sqlalchemy import or_
    from app.players.models import Player, PlayerStatus, PlayerTransfer
    from app.stats.models import PlayerStats
    from app.world.models import WorldTeam

    contracted = (await db.execute(select(Player).where(
        Player.status == PlayerStatus.CONTRACTED, Player.current_club_id.is_not(None)))).scalars().all()

    season = current_season(today)
    start = season_start(season)
    playable_teams = await club_teams(db, playable_only=True)
    vendor_ids = set(playable_teams.values())
    external = []
    if vendor_ids:
        wt_sq = select(WorldTeam.id).where(WorldTeam.vendor_id.in_(vendor_ids))
        stats_sq = select(PlayerStats.player_id).where(
            PlayerStats.season == season,
            PlayerStats.appearances > 0,
            PlayerStats.team_vendor_id.in_(vendor_ids),
        )
        transfers_sq = select(PlayerTransfer.player_id).where(
            PlayerTransfer.transfer_date >= start,
            PlayerTransfer.team_in_vendor_id.in_(vendor_ids),
        )
        external = (await db.execute(select(Player).where(
            Player.status == PlayerStatus.EXTERNAL,
            Player.current_club_id.is_(None),
            or_(
                Player.world_team_id.in_(wt_sq),
                Player.id.in_(stats_sq),
                Player.id.in_(transfers_sq),
            ),
        ))).scalars().all()

    players = list(contracted) + list(external)
    found = await check(db, players, today=today)
    by_id = {p.id: p for p in players}
    blocked = await _blockers(db, found)
    rows = []
    for pid, m in found.items():
        p = by_id[pid]
        rows.append({"player_id": str(pid), "name": p.name, "photo_url": p.photo_url,
                     "position": getattr(p.position, "value", p.position) if p.position else None,
                     **m, "apply_blocked": blocked.get(pid)})
    rows.sort(key=lambda r: (r["registered_club"] or r["real_club"] or "", r["name"]))
    kinds = Counter(r["kind"] for r in rows)
    return {
        "season": season,
        "checked": len(contracted),
        "mismatches": rows,
        "counts": {"transfer": kinds["transfer"], "loan": kinds["loan"], "loan_return": kinds["loan_return"],
                   "playing": kinds["playing"], "squad": kinds["squad"],
                   "to_transferx_club": sum(1 for r in rows if r["real_club_on_transferx_id"]),
                   "in_deal": sum(1 for r in rows if r["open_deal"] and r["case"] == "moved"),
                   "behind_transferx": sum(1 for r in rows if r["case"] == "behind_transferx"),
                   "arrivals": sum(1 for r in rows if r["case"] == "arrival"),
                   "departures": sum(1 for r in rows if r["case"] != "arrival")},
    }


# ── Acting on a move (TransferEx staff) ───────────────────────────────────────

LOAN_OUTSIDE = ("A loan to a club outside TransferEx doesn't change his registration: he's still "
                "{club}'s player. Dismiss it to stop it being reported.")
LOAN_INSIDE = ("A loan between TransferEx clubs needs terms API-Football doesn't have (dates, wage split, "
               "options). Record it as a loan deal between the clubs, or dismiss it.")
LOAN_INCOMING = ("He is on loan from a club outside TransferEx. Registering him as contracted would let "
                 "the club sell a player it doesn't own. Dismiss it to stop reporting.")


IN_DEAL = ("He's in a deal on TransferEx. Collapse the deal and apply the move together, "
           "or confirm his registration to let the deal complete.")
BEHIND = ("TransferEx moved him from {from_club} on {on}{fee}. Moving him back would undo a paid transfer: "
          "settle it with both clubs first, or confirm his registration.")


def _money(v) -> str:
    return f" for £{v / 1e6:g}m" if v and v >= 1e6 else (f" for £{v:,.0f}" if v else "")


async def _blockers(db: AsyncSession, moves: dict[uuid.UUID, dict], *,
                    ignore_deal: bool = False) -> dict[uuid.UUID, str]:
    """{player_id: why the move can't be applied}, for the moves that can't.
    `ignore_deal` leaves out an open deal (collapse_and_apply ends it first)."""
    from app.deals.service import get_active_deals_for_players
    from app.loans.service import get_active_loans_for_players

    ids = list(moves)
    deals = await get_active_deals_for_players(db, ids)
    loans = await get_active_loans_for_players(db, ids)
    out = {}
    for pid, m in moves.items():
        deal = deals.get(pid)
        if m["case"] == "behind_transferx":
            tx = m["transferx_move"]
            out[pid] = BEHIND.format(from_club=tx["from_club"] or "his old club",
                                     on=date.fromisoformat(tx["on"]).strftime("%-d %b %Y"), fee=_money(tx["fee"]))
        elif m["case"] == "arrival" and m["kind"] == "loan":
            out[pid] = LOAN_INCOMING
        elif not ignore_deal and deal is not None and deal.status.value in ("IN_PROGRESS", "PENDING_COMPLETION"):
            out[pid] = IN_DEAL
        elif pid in loans:
            out[pid] = "He's on loan on TransferEx. End the loan first."
        elif m["kind"] == "loan":
            out[pid] = (LOAN_INSIDE if m["real_club_on_transferx_id"]
                        else LOAN_OUTSIDE.format(club=m["registered_club"] or "his club"))
    return out


async def _locked_player(db: AsyncSession, player_id: uuid.UUID):
    from app.players.models import Player

    player = (await db.execute(select(Player).where(Player.id == player_id).with_for_update())).scalar_one_or_none()
    if player is None:
        raise LookupError("Player not found")
    return player


async def apply_move(db: AsyncSession, admin, player_id: uuid.UUID, *, reason: str,
                     today: date | None = None) -> dict:
    """Correct a player's registration to match his real-world move, as
    TransferEx staff. The move is re-checked here; the client's view of it is
    never trusted. His open offers, listings and enquiries are closed (the
    budget offers held is released), his TransferEx contract ends, and either
    a contract at the TransferEx club he joined starts (unconfirmed, for that
    club's "Check your squad") or he becomes a player at a club outside
    TransferEx. Both clubs are told; the change is audited with the reason.
    No money moves. Raises ValueError when it can't be applied. Caller commits."""
    from app.admin import audit as admin_audit
    from app.clubs.models import Club
    from app.enquiries.models import Enquiry, EnquiryStatus
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.offers.models import Offer, OfferStatus
    from app.offers.service import staff_withdraw_offer
    from app.players.models import Contract, PlayerStatus
    from app.sales.models import Sale, SaleStatus
    from app.sales.service import withdraw_sale
    from app.world.models import WorldTeam

    player = await _locked_player(db, player_id)
    move = (await check(db, [player], today=today)).get(player.id)
    if move is None:
        raise ValueError("Nothing to apply: his registration matches API-Football (or the move was dismissed).")
    blocked = (await _blockers(db, {player.id: move})).get(player.id)
    if blocked:
        raise ValueError(blocked)

    old_club_id = player.current_club_id
    new_club_id = uuid.UUID(move["real_club_on_transferx_id"]) if move["real_club_on_transferx_id"] else None
    real = move["real_club"] or "another club"
    note = f"{player.name} has moved to {real} in real life. {reason}"
    effective = date.fromisoformat(move["moved_on"]) if move["moved_on"] else (today or date.today())

    closed = {"offers": [], "sales": [], "enquiries": []}
    for offer in (await db.execute(select(Offer).where(
            Offer.player_id == player.id, Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED])))).scalars():
        await staff_withdraw_offer(db, offer, reason=note)
        closed["offers"].append(str(offer.id))
    for sale in (await db.execute(select(Sale).where(
            Sale.player_id == player.id, Sale.status == SaleStatus.OPEN))).scalars():
        await withdraw_sale(db, sale, None, staff_reason=note)
        closed["sales"].append(str(sale.id))
    for enquiry in (await db.execute(select(Enquiry).where(
            Enquiry.player_id == player.id, Enquiry.status == EnquiryStatus.OPEN))).scalars():
        enquiry.status = EnquiryStatus.CLOSED
        closed["enquiries"].append(str(enquiry.id))

    for contract in (await db.execute(select(Contract).where(
            Contract.player_id == player.id, Contract.is_active.is_(True)))).scalars():
        contract.is_active = False
        # His wage leaves the club's running wage bill (wage_reserved_weekly),
        # as a completed sale's does (deals/service._complete_deal).
        if contract.wage_weekly and contract.club_id:
            from app.clubs import service as clubs_service

            await clubs_service.release_budget(db, contract.club_id, Decimal("0"), contract.wage_weekly)
        if contract.end_date is None or contract.end_date > effective:
            contract.end_date = effective
        contract.notes = ((contract.notes + " ") if contract.notes else "") + f"Ended by TransferEx staff: moved to {real}."

    team = (await db.execute(select(WorldTeam).where(
        WorldTeam.vendor_id == move["real_team_vendor_id"]))).scalars().first()
    if new_club_id is not None:
        contract_note = (
            "Started by TransferEx staff to match a real-world arrival; terms to confirm."
            if old_club_id is None
            else "Started by TransferEx staff to match a real-world move; terms to confirm."
        )
        db.add(Contract(player_id=player.id, club_id=new_club_id, is_active=True, start_date=effective,
                        notes=contract_note))
        player.current_club_id = new_club_id
        player.status = PlayerStatus.CONTRACTED
        player.team_name = (await db.execute(select(Club.name).where(Club.id == new_club_id))).scalar_one()
    else:
        player.current_club_id = None
        player.status = PlayerStatus.EXTERNAL
        player.team_name = real
    player.world_team_id = team.id if team is not None else None
    await db.flush()

    details = {"player": player.name, "kind": move["kind"], "case": move["case"],
               "from_club_id": old_club_id, "from_club": move["registered_club"],
               "to_club": real, "to_club_id": new_club_id,
               "moved_on": move["moved_on"], "closed": closed}
    audit_desc = (
        f"Registered {player.name} to {real} to match a real-world arrival"
        if old_club_id is None
        else f"Moved {player.name} from {move['registered_club']} to {real} to match a real-world move"
    )
    await admin_audit.record(
        db, admin, "real_world_move.applied", entity_type="player", entity_id=player.id, reason=reason,
        description=audit_desc,
        details=details,
    )
    if old_club_id is not None:
        await notif_service.notify_club(
            db, old_club_id, type=NotificationType.REGISTRATION_UPDATED, related_player_id=player.id,
            message=f"TransferEx staff took {player.name} off your squad: he has joined {real}.",
            link=f"/players/market/{player.id}",
        )
    if new_club_id is not None:
        await notif_service.notify_club(
            db, new_club_id, type=NotificationType.REGISTRATION_UPDATED, related_player_id=player.id,
            message=f"TransferEx staff added {player.name} to your squad. Check his contract details.",
            link="/club/squad-check",
        )
    return {"player_id": str(player.id), "name": player.name, **details}


async def collapse_and_apply(db: AsyncSession, admin, player_id: uuid.UUID, *, reason: str,
                             today: date | None = None) -> dict:
    """For a player in an open TransferEx deal who has moved in real life: end
    the deal (as the staff Collapse tool does: the buyer's budget is released,
    both clubs are told why) and then apply the move. Refused, with nothing
    changed, when the move couldn't be applied anyway. Caller commits."""
    from app.admin import deal_tools

    player = await _locked_player(db, player_id)
    move = (await check(db, [player], today=today)).get(player.id)
    if move is None:
        raise ValueError("Nothing to apply: his registration matches API-Football (or the move was dismissed).")
    if move["case"] != "moved" or not move["open_deal"]:
        raise ValueError("He isn't in an open deal on TransferEx: apply the move on its own.")
    other = (await _blockers(db, {player.id: move}, ignore_deal=True)).get(player.id)
    if other:
        raise ValueError(other)
    real = move["real_club"] or "another club"
    await deal_tools.collapse(db, admin, uuid.UUID(move["open_deal"]["id"]),
                              reason=f"{player.name} has moved to {real} in real life. {reason}")
    return {**await apply_move(db, admin, player_id, reason=reason, today=today),
            "collapsed_deal_id": move["open_deal"]["id"]}


async def record_loan(
    db: AsyncSession,
    admin,
    player_id: uuid.UUID,
    *,
    reason: str,
    end_date: date,
    wage_split_pct: Decimal = Decimal("0"),
    loanee_wage_weekly: Decimal | None = None,
    today: date | None = None,
) -> dict:
    """Record a real-world loan on player_loans without turning it into a permanent transfer.

    Handles all three directions:
      - TransferEx -> TransferEx (suspends parent contract, activates loanee contract)
      - TransferEx -> Outside (keeps parent contract active, stores loanee_world_team_id)
      - Outside -> TransferEx (creates loanee contract with parent_club_id=None so loanee can't sell)
    Caller commits.
    """
    from app.admin import audit as admin_audit
    from app.loans import service as loans_service
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType
    from app.players.models import Contract
    from app.world.models import WorldTeam

    if wage_split_pct < 0 or wage_split_pct > 1:
        raise ValueError("Wage split must be between 0% and 100%.")
    ref_day = today or date.today()
    if end_date <= ref_day:
        raise ValueError("Loan end date must be in the future.")

    player = await _locked_player(db, player_id)
    move = (await check(db, [player], today=today)).get(player.id)
    if move is None:
        raise ValueError("Nothing to record: no real-world loan is reported for him.")
    if move["kind"] != "loan":
        raise ValueError("This move is not a loan — use Apply instead.")
    if move["case"] == "behind_transferx":
        raise ValueError("He is playing on after a TransferEx move; confirm his registration instead.")
    if move.get("open_deal"):
        raise ValueError("He is in an open TransferEx deal. Resolve the deal first.")
    if await loans_service.get_active_loan(db, player.id) is not None:
        raise ValueError("He already has an active loan on TransferEx.")

    start_date = date.fromisoformat(move["moved_on"]) if move["moved_on"] else ref_day
    if start_date >= end_date:
        start_date = ref_day

    target_team = (await db.execute(
        select(WorldTeam).where(WorldTeam.vendor_id == move["real_team_vendor_id"])
    )).scalars().first()
    real = move["real_club"] or "another club"

    if move["case"] == "arrival":
        # Outside -> TransferEx
        parent_club_id = None
        loanee_club_id = uuid.UUID(move["real_club_on_transferx_id"])
        parent_world_team_id = player.world_team_id
        loanee_world_team_id = None
        if parent_world_team_id is None:
            # TX-23: at the end of the loan he goes back to this club. With
            # none on record he'd have nowhere to go back to.
            raise ValueError("We don't know which club he's on loan from. Set his club first, then record the loan.")
    elif move["real_club_on_transferx_id"]:
        # TransferEx -> TransferEx
        parent_club_id = player.current_club_id
        loanee_club_id = uuid.UUID(move["real_club_on_transferx_id"])
        parent_world_team_id = None
        loanee_world_team_id = None
    else:
        # TransferEx -> Outside
        parent_club_id = player.current_club_id
        loanee_club_id = None
        parent_world_team_id = None
        loanee_world_team_id = target_team.id if target_team is not None else None

    if loanee_wage_weekly is not None and move["case"] != "arrival":
        # Between TransferEx clubs the wage is his contract's, split by
        # wage_split_pct; a loan out pays nothing on TransferEx.
        raise ValueError("A weekly wage is entered only for a loan in from an outside club.")
    if parent_club_id is not None:
        # TX-23: as for loan offers, a loan can't outlast his contract with
        # the parent club, or he'd come back to no contract.
        parent_contract = (await db.execute(
            select(Contract).where(Contract.player_id == player.id, Contract.is_active.is_(True))
        )).scalars().first()
        if parent_contract is not None and parent_contract.end_date is not None \
                and end_date > parent_contract.end_date:
            raise ValueError(
                f"The loan can't end after his contract with his club ends ({parent_contract.end_date:%d %b %Y}).")

    loan = await loans_service.start_real_world_loan(
        db,
        player=player,
        start_date=start_date,
        end_date=end_date,
        wage_split_pct=wage_split_pct,
        parent_club_id=parent_club_id,
        loanee_club_id=loanee_club_id,
        parent_world_team_id=parent_world_team_id,
        loanee_world_team_id=loanee_world_team_id,
        loanee_wage_weekly=loanee_wage_weekly,
    )

    details = {
        "player": player.name,
        "loan_id": str(loan.id),
        "parent_club_id": str(parent_club_id) if parent_club_id else None,
        "loanee_club_id": str(loanee_club_id) if loanee_club_id else None,
        "parent_world_team_id": str(parent_world_team_id) if parent_world_team_id else None,
        "loanee_world_team_id": str(loanee_world_team_id) if loanee_world_team_id else None,
        "end_date": end_date.isoformat(),
        "wage_split_pct": str(wage_split_pct),
        "loanee_wage_weekly": str(loanee_wage_weekly) if loanee_wage_weekly is not None else None,
    }
    await admin_audit.record(
        db, admin, "real_world_loan.recorded", entity_type="player", entity_id=player.id, reason=reason,
        description=f"Recorded real-world loan for {player.name} to {real} until {end_date.isoformat()}",
        details=details,
    )
    if parent_club_id is not None:
        await notif_service.notify_club(
            db, parent_club_id, type=NotificationType.LOAN_STARTED, related_player_id=player.id,
            message=f"TransferEx staff recorded {player.name}'s loan to {real} until {end_date:%d %b %Y}. You still own his registration.",
            link=f"/players/market/{player.id}",
        )
    if loanee_club_id is not None:
        await notif_service.notify_club(
            db, loanee_club_id, type=NotificationType.LOAN_STARTED, related_player_id=player.id,
            message=f"TransferEx staff recorded {player.name} on loan to your squad until {end_date:%d %b %Y}.",
            link="/club/squad-check",
        )
    return {"player_id": str(player.id), "name": player.name, **details}


# ── An open deal for a player who has moved (2026-10-21) ─────────────────────

HOLD = ("API-Football has {player} playing for {club}. TransferEx staff are checking his registration "
        "before this deal can complete.")
LOAN_NOTE = ("API-Football has {player} on loan at {club}. A loan doesn't change who holds his "
             "registration, so this deal can go ahead.")


async def deal_notice(db: AsyncSession, deal, *, today: date | None = None) -> dict:
    """What a deal's two clubs are told about a real-world move: `hold`
    (completion waits on staff) or `note` (a loan elsewhere; nothing waits)."""
    from app.players.models import Player

    player = await db.get(Player, deal.player_id)
    move = (await check(db, [player], today=today)).get(player.id) if player is not None else None
    if move is None or move["case"] != "moved":
        return {"hold": None, "note": None}
    club = move["real_club"] or "another club"
    if move["kind"] == "loan":
        return {"hold": None, "note": LOAN_NOTE.format(player=player.name, club=club)}
    return {"hold": HOLD.format(player=player.name, club=club), "note": None}


async def completion_hold(db: AsyncSession, deal) -> str | None:
    """Why the deal can't complete yet, or None. The staff Complete tool
    overrides it, with a reason."""
    return (await deal_notice(db, deal))["hold"]


async def dismiss_move(db: AsyncSession, admin, player_id: uuid.UUID, *, reason: str,
                       today: date | None = None) -> dict:
    """Leave the registration as it is and stop reporting this move (until
    the evidence points at another team). Audited. Caller commits."""
    from app.admin import audit as admin_audit
    from app.players.models import RealWorldDismissal

    player = await _locked_player(db, player_id)
    move = (await check(db, [player], today=today)).get(player.id)
    if move is None:
        raise ValueError("Nothing to dismiss: there's no move reported for him.")
    db.add(RealWorldDismissal(player_id=player.id, real_team_vendor_id=move["real_team_vendor_id"],
                              real_club=move["real_club"], reason=reason, dismissed_by_user_id=admin.id))
    await db.flush()
    dismiss_desc = (
        f"Left {player.name} unregistered on TransferEx despite appearing at {move['real_club']}"
        if move["registered_club"] is None
        else f"Left {player.name} registered to {move['registered_club']} despite a move to {move['real_club']}"
    )
    await admin_audit.record(
        db, admin, "real_world_move.dismissed", entity_type="player", entity_id=player.id, reason=reason,
        description=dismiss_desc,
        details={"player": player.name, "kind": move["kind"], "registered_club": move["registered_club"],
                 "real_club": move["real_club"]},
    )
    return {"player_id": str(player.id), "name": player.name, "dismissed": True}


# ── Telling the club ─────────────────────────────────────────────────────────

ALERT_NAMES = 3  # players named in the message; the rest are counted


async def alert_clubs(db: AsyncSession, *, today: date | None = None) -> int:
    """Tell each club which of its players API-Football has elsewhere, so a
    sporting director doesn't plan around a player who has gone. One
    notification per club listing them all, sent again only when the list
    gains a player (the group key is the set of moves); a move staff apply
    or dismiss drops out on its own. Returns how many clubs were told."""
    import hashlib

    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    by_club: dict[str, list[dict]] = defaultdict(list)
    moves_now = (await list_moves(db, today=today))["mismatches"]
    for move in moves_now:
        if move["case"] in ("behind_transferx", "arrival") or move["registered_club_id"] is None:
            continue  # behind_transferx: staff only; arrival: handled via Admin, not "left your club"
        by_club[move["registered_club_id"]].append(move)
    told = 0
    for club_id, moves in by_club.items():
        moves.sort(key=lambda m: m["name"])
        key = hashlib.sha1("|".join(sorted(f"{m['player_id']}:{m['real_team_vendor_id']}" for m in moves))
                           .encode()).hexdigest()[:16]
        named = ", ".join(f"{m['name']} ({m['real_club'] or 'another club'})" for m in moves[:ALERT_NAMES])
        more = len(moves) - ALERT_NAMES
        n = len(moves)
        message = (f"API-Football has {n} of your players at other clubs: {named}"
                   + (f" and {more} more" if more > 0 else "") + ". "
                   "TransferEx staff will update your squad; until then they're still listed in it.")
        await notif_service.notify_club(
            db, uuid.UUID(club_id), type=NotificationType.REAL_WORLD_MOVES, message=message,
            link=f"/players/market/{moves[0]['player_id']}" if n == 1 else "/club",
            title="Players moved in real life", group_key=f"real-world:{key}", once=True,
        )
        told += 1

    # Both clubs in an open deal for a player who has moved, once per deal and team.
    for move in moves_now:
        deal = move["open_deal"]
        if deal is None or move["case"] != "moved":
            continue
        club = move["real_club"] or "another club"
        loan = move["kind"] == "loan"
        message = (LOAN_NOTE if loan else HOLD).format(player=move["name"], club=club)
        for club_id in ([deal["buyer_club_id"]] if loan else [deal["buyer_club_id"], deal["seller_club_id"]]):
            if club_id is None:
                continue
            await notif_service.notify_club(
                db, uuid.UUID(club_id), type=NotificationType.REAL_WORLD_MOVES, message=message,
                link=f"/deals/{deal['id']}", related_player_id=uuid.UUID(move["player_id"]),
                title="Player moved in real life" if loan else "Deal held: player moved in real life",
                group_key=f"real-world-deal:{deal['id']}:{move['real_team_vendor_id']}", once=True,
            )
    return told
