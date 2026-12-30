"""Gathers what engine.assess needs, for up to a page of players at once, in
a fixed number of queries. Everything read here is something the viewing club
can already see, or its own money. Never read a seller's finances, or any
other club's offers, enquiries, deals or shortlists: a result that moved when
they did would give them away.
"""
import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.feasibility import constants as c
from app.feasibility.engine import Inputs, Level, assess
from app.feasibility.rivals import are_rivals
from app.feasibility.schemas import Feasibility
from app.players.models import Contract, Player, PlayerStatus, PlayerVisibility
from app.stats.models import PlayerFixtureRating, PlayerInjuryFixture, PlayerStats, TeamSeasonFixtures
from app.valuation.constants_v2 import LEAGUE_COEFFICIENTS
from app.vendor.client import VENDOR


async def for_club(
    db: AsyncSession, club, players: list[Player], *, user_id: uuid.UUID | None = None, today: date | None = None,
) -> dict[uuid.UUID, Feasibility]:
    """{player_id: result} for `club`, looking at `players`. Left out: its own
    players, one it is already signing, and those at clubs that aren't on
    TransferEx or aren't taking part."""
    today = today or date.today()
    players = [p for p in players if is_visible(p, user_id)]
    owners = await _owners(db, players)
    signing = await _our_signings(db, club.id, [p.id for p in players])
    clubs = await _clubs(db, set(owners.values()))
    players = [p for p in players if p.id not in signing and (
        p.status == PlayerStatus.FREE_AGENT
        or (owners.get(p.id) in clubs and owners[p.id] != club.id and clubs[owners[p.id]].playable))]
    if not players:
        return {}

    contracted = [p for p in players if p.status != PlayerStatus.FREE_AGENT]
    inputs = {p.id: {"free_agent": True} for p in players if p.status == PlayerStatus.FREE_AGENT}
    if contracted:
        inputs |= await _inputs(db, club, contracted, owners, clubs, today)
    return {pid: assess(Inputs(**i)) for pid, i in inputs.items()}


def is_visible(player: Player, user_id: uuid.UUID | None) -> bool:
    """A private player is only for whoever added him, as on his page."""
    return player.visibility != PlayerVisibility.PRIVATE or player.created_by_user_id == user_id


async def _owners(db: AsyncSession, players: list[Player]) -> dict[uuid.UUID, uuid.UUID | None]:
    """The club that can sell each player: on loan, his parent club
    (players.service.get_owning_club_id, for many at once)."""
    from app.loans.service import get_active_loans_for_players

    loans = await get_active_loans_for_players(db, [p.id for p in players])
    return {p.id: loans[p.id].parent_club_id if p.id in loans else p.current_club_id for p in players
            if p.status != PlayerStatus.FREE_AGENT}


async def _our_signings(db: AsyncSession, club_id: uuid.UUID, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """Players this club has a deal in progress to sign. Only its own deals:
    another club's must never show."""
    from app.deals.models import Deal, DealStatus

    return set((await db.execute(select(Deal.player_id).where(
        Deal.player_id.in_(ids), Deal.buyer_club_id == club_id,
        Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION]),
    ))).scalars())


async def _clubs(db: AsyncSession, ids: set) -> dict:
    from app.clubs.models import Club

    rows = (await db.execute(select(Club.id, Club.name, Club.playable).where(Club.id.in_([i for i in ids if i])))).all()
    return {r.id: r for r in rows}


async def _budget(db: AsyncSession, club_id: uuid.UUID) -> float | None:
    from app.clubs.models import ClubFinance

    finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club_id))).scalar_one_or_none()
    return float(finance.transfer_remaining) if finance is not None else None


async def _held_for(db: AsyncSession, club_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, float]:
    """What our own open offers already hold for each player. It's money for
    him, so it counts as available: without it, bidding would make him look
    less affordable."""
    from app.offers.models import Offer, OfferStatus

    rows = await db.execute(
        select(Offer.player_id, func.sum(Offer.reserved_transfer_amount))
        .where(Offer.from_club_id == club_id, Offer.player_id.in_(ids),
               Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED]))
        .group_by(Offer.player_id))
    return {pid: float(total or 0) for pid, total in rows}


async def _mid_season(db: AsyncSession, country: str | None) -> bool | None:
    """Whether the window we'd sign him in, open now or next, is between seasons."""
    from app.transfer_window import service as windows

    w = await windows.get_current_window(db, country) or await windows.get_next_window(db, country)
    return w.opens_at.month not in c.SUMMER_MONTHS if w is not None else None


class Season:
    """Matches played and minutes, this season and last, for the clubs and
    players in one request. Leagues only; cups count toward nothing here
    except which European competition a club is in."""

    def __init__(self, today: date):
        from app.players.ledger import season_of

        self.now = season_of(today)
        self.last = str(int(self.now) - 1)
        self.played: dict[tuple[str, str, str], int] = {}   # (season, team, league)
        self.europe: dict[tuple[str, str], str] = {}        # (season, team) -> league id
        self.rows: dict[uuid.UUID, list] = defaultdict(list)
        self.missed: Counter = Counter()                    # (player, season, team, league)
        self.missed_matches: set[tuple[uuid.UUID, str]] = set()   # (player, fixture)
        self.today = today
        # This season's matches we hold line-ups for, newest first, by (team,
        # competition name), and minutes by (player, fixture). A player who
        # wasn't in the squad has no entry.
        self.fixtures: dict[tuple[str, str], list[tuple[date, str]]] = defaultdict(list)
        self.minutes: dict[tuple[uuid.UUID, str], int] = {}

    async def load(self, db: AsyncSession, player_ids: list[uuid.UUID], injured_ids: list[uuid.UUID],
                   our_team: str | None, their_teams: set[str]) -> None:
        seasons = (self.now, self.last)
        for r in (await db.execute(
            select(PlayerStats.player_id, PlayerStats.season, PlayerStats.team_vendor_id, PlayerStats.league_id,
                   PlayerStats.league_name, PlayerStats.team_name, PlayerStats.minutes)
            .where(PlayerStats.player_id.in_(player_ids), PlayerStats.vendor == VENDOR,
                   PlayerStats.season.in_(seasons), PlayerStats.league_id.in_(list(LEAGUE_COEFFICIENTS)),
                   PlayerStats.team_vendor_id.is_not(None))
        )).all():
            self.rows[r.player_id].append(r)
        teams = {r.team_vendor_id for pid in injured_ids for r in self.rows[pid]} | their_teams
        if our_team:
            teams.add(our_team)
        for team, league, season, played in (await db.execute(
            select(TeamSeasonFixtures.team_vendor_id, TeamSeasonFixtures.league_id, TeamSeasonFixtures.season,
                   TeamSeasonFixtures.played)
            .where(TeamSeasonFixtures.team_vendor_id.in_(teams), TeamSeasonFixtures.season.in_(seasons),
                   TeamSeasonFixtures.league_id.in_([*LEAGUE_COEFFICIENTS, *c.EUROPE]))
        )).all():
            if league in c.EUROPE:
                best = self.europe.get((season, team))
                if best is None or c.EUROPE[league][0] > c.EUROPE[best][0]:
                    self.europe[season, team] = league
            else:
                self.played[season, team, league] = played or 0
        for pid, season, team, league, reason, fixture in (await db.execute(
            select(PlayerInjuryFixture.player_id, PlayerInjuryFixture.season, PlayerInjuryFixture.team_vendor_id,
                   PlayerInjuryFixture.league_id, PlayerInjuryFixture.reason, PlayerInjuryFixture.fixture_vendor_id)
            .where(PlayerInjuryFixture.player_id.in_(injured_ids), PlayerInjuryFixture.season.in_(seasons),
                   PlayerInjuryFixture.injury_type == "Missing Fixture")
        )).all():
            if (reason or "").strip().lower() not in c.NOT_MISSED:
                self.missed[pid, season, team, league] += 1
                self.missed_matches.add((pid, fixture))
        await self._load_matches(db, injured_ids, teams)

    async def _load_matches(self, db: AsyncSession, player_ids: list[uuid.UUID], teams: set[str]) -> None:
        start = date(int(self.now), 7, 1)
        match = PlayerFixtureRating
        for team, competition, fixture, day in (await db.execute(
            select(match.team_vendor_id, match.league_name, match.fixture_vendor_id, func.max(match.fixture_date))
            .where(match.team_vendor_id.in_(teams), match.fixture_date >= start)
            .group_by(match.team_vendor_id, match.league_name, match.fixture_vendor_id)
        )).all():
            self.fixtures[team, competition].append((day, fixture))
        for matches in self.fixtures.values():
            matches.sort(reverse=True)
        for pid, fixture, minutes in (await db.execute(
            select(match.player_id, match.fixture_vendor_id, match.minutes)
            .where(match.player_id.in_(player_ids), match.fixture_date >= start)
        )).all():
            self.minutes[pid, fixture] = minutes or 0

    def lost_place(self, player_id: uuid.UUID, team: str, competition: str | None) -> tuple[float, float] | None:
        """(minutes a match recently, before that) for a regular who has been
        dropped. He must have been in the squad for one of the recent matches:
        with no trace of him he may have left, or be hurt and not reported."""
        matches = self.fixtures.get((team, competition), [])
        if not matches or matches[0][0] < self.today - timedelta(days=c.PLACE_FRESH_DAYS):
            return None
        available = [f for _, f in matches if (player_id, f) not in self.missed_matches]
        recent, earlier = available[:c.PLACE_MATCHES], available[c.PLACE_MATCHES:]
        if len(earlier) < c.PLACE_MIN_EARLIER or not any((player_id, f) in self.minutes for f in recent):
            return None
        now, before = (sum(self.minutes.get((player_id, f), 0) for f in part) / len(part) for part in (recent, earlier))
        return (now, before) if before >= c.PLACE_BEFORE and now <= c.PLACE_NOW else None

    def level(self, team: str | None) -> Level | None:
        """A club's level this season, or last season's until this one is known."""
        for season in (self.now, self.last):
            leagues = [lg for (s, t, lg) in self.played if s == season and t == team]
            if leagues:
                # One a season; the strongest if a row was filed wrongly.
                league = max(leagues, key=lambda lg: LEAGUE_COEFFICIENTS[lg])
                extra, name = c.EUROPE.get(self.europe.get((season, team)), (0.0, None))
                return Level(league, LEAGUE_COEFFICIENTS[league] + extra, name)
        return None

    def share(self, player_id: uuid.UUID) -> dict | None:
        """His share of league minutes, at the club he has played most for: after
        a move he'd look like a fringe player at the new one. Matches he missed
        injured or banned don't count against him."""
        for season in (self.now, self.last):
            rows = [r for r in self.rows[player_id] if r.season == season]
            if not rows:
                continue
            r = max(rows, key=lambda r: (r.minutes or 0, r.team_vendor_id))
            missed = self.missed[player_id, season, r.team_vendor_id, r.league_id]
            available = self.played.get((season, r.team_vendor_id, r.league_id), 0) - missed
            if available < c.MIN_MATCHES:
                continue
            dropped = self.lost_place(player_id, r.team_vendor_id, r.league_name) if season == self.now else None
            share = dropped[0] / 90 if dropped else (r.minutes or 0) / (available * 90)
            return {"share": min(1.0, share), "last": season == self.last, "lost_place": dropped,
                    "missed": missed > 0, "team": r.team_vendor_id, "team_name": r.team_name}
        return None

    def share_here(self, player_id: uuid.UUID, team: str | None) -> float | None:
        """His share of this season's league minutes at this club, over the
        matches he was available for. None with no record of him here."""
        rows = [r for r in self.rows[player_id] if r.season == self.now and r.team_vendor_id == team]
        if not rows:
            return None
        r = max(rows, key=lambda r: r.minutes or 0)
        available = self.played.get((self.now, team, r.league_id), 0) - self.missed[player_id, self.now, team, r.league_id]
        return min(1.0, (r.minutes or 0) / (available * 90)) if available >= c.MIN_MATCHES else None

    def league_minutes(self, player_id: uuid.UUID, season: str) -> int:
        return sum(r.minutes or 0 for r in self.rows[player_id] if r.season == season)

    def is_regular(self, player_id: uuid.UUID, seasons: tuple[str, ...]) -> bool:
        return any(self.league_minutes(player_id, s) >= c.REGULAR_MINUTES for s in seasons)

    def regular_seasons(self, team: str | None) -> tuple[str, ...]:
        """The seasons that make a regular at this club: last season's too
        until enough of this one has been played."""
        return (self.now,) if self.matches(team) >= c.REGULAR_MIN_MATCHES else (self.now, self.last)

    def matches(self, team: str | None) -> int:
        return max((n for (s, t, _), n in self.played.items() if s == self.now and t == team), default=0)


async def _inputs(db: AsyncSession, club, players: list[Player], owners: dict, clubs: dict, today: date) -> dict:
    from app.players.real_world import club_teams
    from app.players.service import imported_contract_end, open_listing_terms
    from app.sales.models import ListingAvailability
    from app.valuation.service import get_latest_valuations

    ids = [p.id for p in players]
    sellers = {owners[pid] for pid in ids}
    teams = await club_teams(db)
    # Everyone at the selling clubs, to count cover in his position.
    squads: dict[uuid.UUID, list] = defaultdict(list)
    for pid, club_id, position in (await db.execute(
        select(Player.id, Player.current_club_id, Player.position).where(Player.current_club_id.in_(sellers))
    )).all():
        squads[club_id].append((pid, position))
    everyone = {pid for squad in squads.values() for pid, _ in squad} | set(ids)
    season = Season(today)
    await season.load(db, list(everyone), ids, teams.get(club.id), {teams[s] for s in sellers if s in teams})

    listings = await open_listing_terms(db, players, viewer_club_id=club.id)
    # Only a contract with the club that owns him: on loan, the active one is
    # with the club he's at and ends when the loan does.
    contracts = {ct.player_id: ct for ct in (await db.execute(
        select(Contract.player_id, Contract.club_id, Contract.end_date, Contract.release_clause)
        .where(Contract.player_id.in_(ids), Contract.is_active.is_(True))
        .order_by(Contract.created_at)
    )).all() if ct.club_id == owners[ct.player_id]}
    values = await get_latest_valuations(db, ids)
    budget = await _budget(db, club.id)
    held = await _held_for(db, club.id, ids)
    mid_season = await _mid_season(db, club.country)
    ours = season.level(teams.get(club.id))

    out = {}
    for p in players:
        seller = clubs[owners[p.id]]
        team = teams.get(seller.id)
        price, availability = listings.get(p.id, (None, None))
        listed = availability is not None and availability != ListingAvailability.LOAN
        contract = contracts.get(p.id)
        share = season.share(p.id)
        seasons = season.regular_seasons(team)
        mates = [pid for pid, position in squads[seller.id] if pid != p.id and position == p.position]
        counted = p.position is not None and any(season.rows[pid] for pid, _ in squads[seller.id] if pid != p.id)
        end = (contract.end_date if contract else None) or imported_contract_end(p, today)
        out[p.id] = {
            "listed": listed,
            "loan_only": availability == ListingAvailability.LOAN,
            "asking_price": price if listed else None,
            "contract_years": (end - today).days / 365.25 if end else None,
            "contract_months": (end.year - today.year) * 12 + end.month - today.month if end else None,
            "release_clause": float(contract.release_clause) if contract and contract.release_clause else None,
            "minutes_share": share["share"] if share else None,
            "last_season": bool(share and share["last"]),
            "missed_some": bool(share and share["missed"]),
            "lost_place": share["lost_place"] if share else None,
            "minutes_club": share["team_name"] if share and share["team"] != team else None,
            "regular_teammates": sum(season.is_regular(pid, seasons) for pid in mates) if counted else None,
            "position": p.position.value if p.position else None,
            "club_name": seller.name,
            "our_level": ours,
            "their_level": season.level(team),
            "rivals": are_rivals(teams.get(club.id), team),
            "fair_value": float(values[p.id].fair_value) if p.id in values and values[p.id].fair_value else None,
            "budget": budget + held.get(p.id, 0.0) if budget is not None else None,
            "mid_season": mid_season,
        }
    return out
