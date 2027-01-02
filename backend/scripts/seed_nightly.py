#!/usr/bin/env python
"""
Fill the nightly run's throwaway database (e2e/nightly/, scripts/nightly-qa.sh;
docs/feature_spec/daily-qa-agent).

Playwright runs test files side by side, so each has its own set of clubs,
people and players, made once per screen size. No test reads another's set:

- crawl: something on every page, and nothing in it is ever changed
- approval: a club whose manager needs approval for £10M or more
- loan: two clubs and a player with a contract wage
- player: a player with an account and no agent, and one with neither

People and squads are written straight to the database. Listings, offers,
deals and messages go through the app's own API, so budgets, stages and
notifications are what the app itself would have made.

It refuses to run on any database not named transferx_browser_test: every
account here has the same published password.
"""
import asyncio
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from sqlalchemy import select, text

from app.auth.models import User, UserType
from app.auth.service import create_agent_profile, create_player_profile, hash_password, start_session
from app.clubs.models import Club, ClubFinance, ClubStaff, StaffRole
from app.clubs.service import create_club, create_club_finance
from app.database import AsyncSessionLocal
from app.fixtures.models import Fixture
from app.lite.models import UserPreference
from app.main import app
from app.mandates.models import Mandate, MandateStatus
from app.players.models import Contract, Player, PlayerPosition, PlayerStatus
from app.stats.models import PlayerForm, PlayerStats
from app.transfer_window.models import TransferWindow
from app.valuation.constants import ValuationConfidence
from app.valuation.models import PlayerValuation
from app.world.models import WorldTeam

DATABASE = "transferx_browser_test"
PASSWORD = "browser-test-1"
LEAGUE = "National First Division"

# The two screen sizes (e2e/playwright.nightly.config.ts). A name is the same
# in both but for this word, so a test can work out who it's looking for.
CLUB_WORD = {"desktop": "Rovers", "phone": "Athletic"}
FIRST_NAME = {"desktop": "Adam", "phone": "Billy"}

STAFF = {
    "director": StaffRole.SPORTING_DIRECTOR, "manager": StaffRole.MANAGER, "finance": StaffRole.FINANCE,
    "scout": StaffRole.SCOUT, "readonly": StaffRole.READONLY,
}
SIGNED_TERMS = ("signed-terms.pdf", b"%PDF-1.4 signed", "application/pdf")


def refusal(database: str, has_players: bool) -> str | None:
    """Why this database must not be filled, or None."""
    if database != DATABASE:
        return f"Refusing to run: this database is {database!r}, not {DATABASE!r}."
    if has_players:
        return "Already seeded. Start again with an empty database."
    return None


def june(today: date, years: int) -> date:
    """The end of a season: `years` summers after the next one."""
    first = date(today.year, 6, 30)
    if first <= today + timedelta(days=60):  # never about to run out
        first = date(today.year + 1, 6, 30)
    return date(first.year + years, 6, 30)


class Seeder:
    def __init__(self, db, client: httpx.AsyncClient, size: str, today: date, password: str):
        self.db, self.client, self.size, self.today = db, client, size, today
        self.tokens: dict[str, str] = {}
        self.password = password

    # ── People, written to the database ──────────────────────────────────────

    def email(self, who: str) -> str:
        """`who` is "<set>.<role>", as in crawl.owner."""
        return f"{who}.{self.size}@nightly.test"

    async def user(self, who: str, kind: UserType) -> User:
        user = User(email=self.email(who), hashed_password=self.password, user_type=kind,
                    first_name=who.split(".")[1].capitalize(), last_name=self.size.capitalize())
        self.db.add(user)
        await self.db.flush()
        if kind == UserType.CLUB:  # Lite is the default; one person in the crawl uses it
            self.db.add(UserPreference(user_id=user.id, lite_mode=who == "crawl.director"))
        self.tokens[who], _ = await start_session(self.db, user)
        return user

    async def club(self, who: str, place: str, *, threshold: D | None = None, staff: tuple[str, ...] = ()) -> Club:
        owner = await self.user(who, UserType.CLUB)
        club = await create_club(self.db, owner.id, f"{place} {CLUB_WORD[self.size]}")
        club.country, club.city, club.league_name, club.verified = "England", place, LEAGUE, True
        finance = await create_club_finance(self.db, club.id)
        finance.transfer_budget_total, finance.wage_budget_total_weekly = D(300_000_000), D(3_000_000)
        finance.approval_threshold = threshold
        for role in staff:
            member = await self.user(f"{who.split('.')[0]}.{role}", UserType.CLUB)
            self.db.add(ClubStaff(club_id=club.id, user_id=member.id, role=STAFF[role], created_by_user_id=owner.id))
        await self.db.flush()
        return club

    async def player(self, surname: str, club: Club | None, *, position: str = "MID", age: int = 24, wage: int = 40_000,
                     value: int = 15, agent=None, world_team: WorldTeam | None = None) -> Player:
        """Under contract at `club`, at a club outside TransferEx, or a free agent."""
        status = PlayerStatus.CONTRACTED if club else PlayerStatus.EXTERNAL if world_team else PlayerStatus.FREE_AGENT
        player = Player(
            name=f"{FIRST_NAME[self.size]} {surname}", age=age, nationality="England", position=PlayerPosition[position],
            birth_date=self.today - timedelta(days=age * 365 + 100), status=status,
            current_club_id=club.id if club else None, agent_id=agent.id if agent else None,
            world_team_id=world_team.id if world_team else None, team_name=world_team.name if world_team else None,
        )
        self.db.add(player)
        await self.db.flush()
        if club:
            self.db.add(Contract(
                player_id=player.id, club_id=club.id, wage_weekly=D(wage),
                start_date=self.today - timedelta(days=365), end_date=june(self.today, 2),
            ))
            (await self._finance(club)).wage_reserved_weekly += D(wage)
        million = D(1_000_000)
        self.db.add(PlayerValuation(
            player_id=player.id, fair_value=value * million, fair_value_low=value * million * D("0.85"),
            fair_value_high=value * million * D("1.15"), performance_score=D(68), confidence=ValuationConfidence.HIGH,
            model_version="market-v2", league_tier=1, age_factor=D("1.05"),
        ))
        season = self.today.year if self.today.month >= 7 else self.today.year - 1
        for back, rating in enumerate(("7.12", "6.95")):
            self.db.add(PlayerStats(
                player_id=player.id, vendor="nightly", season=str(season - back), league_name=LEAGUE,
                team_name=club.name if club else "Elsewhere", appearances=20, lineups=18, minutes=1600, goals=4, assists=3,
                avg_rating=D(rating), position_played=position[0],
            ))
        self.db.add(PlayerForm(player_id=player.id, form_score=D(66), trend=D(2)))
        if agent:
            self.db.add(Mandate(
                agent_id=agent.id, player_id=player.id, status=MandateStatus.ACTIVE, exclusive=True,
                start_date=self.today - timedelta(days=200), end_date=self.today + timedelta(days=400),
            ))
        await self.db.flush()
        return player

    async def _finance(self, club: Club):
        return (await self.db.execute(select(ClubFinance).where(ClubFinance.club_id == club.id))).scalar_one()

    # ── Everything else, through the API ─────────────────────────────────────

    async def call(self, who: str, method: str, path: str, *, expect: tuple[int, ...] = (200, 201, 204), **kwargs):
        r = await self.client.request(method, path, headers={"Authorization": f"Bearer {self.tokens[who]}"}, **kwargs)
        if r.status_code not in expect:
            raise RuntimeError(f"{who} {method} {path}: {r.status_code} {r.text}")
        return r.json() if r.content else None

    async def offer(self, who: str, player: Player, seller: Club, fee: int, **terms) -> str:
        body = {"player_id": str(player.id), "to_club_id": str(seller.id), **terms}
        if terms.get("deal_type") != "LOAN":
            body["fee_amount"] = fee
        return (await self.call(who, "POST", "/offers", json=body))["id"]

    async def deal(self, buyer: str, seller: str, player: Player, club: Club, fee: int, **terms) -> str:
        offer = await self.offer(buyer, player, club, fee, **terms)
        return (await self.call(seller, "POST", f"/offers/{offer}/accept"))["id"]

    async def propose_terms(self, buyer: str, deal: str, wage: int) -> None:
        await self.call(buyer, "PUT", f"/deals/{deal}/personal-terms",
                        json={"wage_weekly": wage, "signing_bonus": 250_000, "length_years": 4})

    async def to_paperwork(self, buyer: str, deal: str, wage: int) -> None:
        """A player with no account or agent: the club records their agreement."""
        await self.propose_terms(buyer, deal, wage)
        signed = await self.call(buyer, "POST", f"/deals/{deal}/attachments", files={"file": SIGNED_TERMS},
                                 data={"audience": "BUYER_ONLY"})
        await self.call(buyer, "POST", f"/deals/{deal}/personal-terms/player-consent",
                        json={"agreement": "AGREED", "evidence_attachment_id": signed["id"]})
        await self.call(buyer, "POST", f"/deals/{deal}/advance")

    async def finish_paperwork(self, buyer: str, seller: str, deal: str) -> None:
        await self.call(buyer, "POST", f"/deals/{deal}/paperwork/sign-agreement")
        await self.call(buyer, "PUT", f"/deals/{deal}/medical-check", json={"status": "PASSED"})
        await self.call(buyer, "POST", f"/deals/{deal}/paperwork/submit-registration")
        await self.call(seller, "POST", f"/deals/{deal}/paperwork/sign-agreement")

    # ── The sets ─────────────────────────────────────────────────────────────

    async def crawl(self) -> None:
        db, today = self.db, self.today
        buying = await self.club("crawl.owner", "Alderwick", threshold=D(10_000_000), staff=tuple(STAFF))
        selling = await self.club("crawl.seller", "Brackley Moor")
        agent_user = await self.user("crawl.agent", UserType.AGENT)
        agent = await create_agent_profile(db, agent_user.id, f"Robin {self.size.capitalize()}", "Touchline Agency", "England")
        (await self.user("crawl.admin", UserType.CLUB)).is_superuser = True

        # A club outside TransferEx, with a match behind it and one ahead.
        number = {"desktop": 990_001, "phone": 990_101}[self.size]
        away = WorldTeam(vendor="api_football", vendor_id=str(number), name=f"Port Calder {CLUB_WORD[self.size]}",
                         country="England", league_name=LEAGUE)
        db.add(away)
        await db.flush()
        now = datetime.now(timezone.utc)
        for i, days in enumerate((-7, 7)):
            db.add(Fixture(
                vendor="api_football", fixture_vendor_id=number + i, league_name=LEAGUE,
                home_team_vendor_id=number, home_team_name=away.name,
                away_team_vendor_id=number + 50, away_team_name=f"Fenmarsh {CLUB_WORD[self.size]}",
                kickoff_at=now + timedelta(days=days), status_short="FT" if days < 0 else "NS",
                home_goals=2 if days < 0 else None, away_goals=1 if days < 0 else None,
            ))

        outside = await self.player("Outside", None, world_team=away)
        await self.player("Freeman", None, age=30, value=3)
        await self.player("Keeper", buying, position="GK")
        await self.player("Backline", buying, position="DEF")
        ours_listed = await self.player("Listed", buying, position="FWD")
        ours_wanted = await self.player("Wanted", buying)
        theirs = {n: await self.player(n, selling) for n in (
            "Target", "Loanee", "Signed", "Papers", "Ready", "Fallen", "Asked", "Approval")}
        theirs["Client"] = await self.player("Client", selling, agent=agent)
        theirs["Account"] = await self.player("Account", selling)
        player_user = await self.user("crawl.player", UserType.PLAYER)
        await create_player_profile(db, player_user.id, theirs["Account"].id)
        await db.commit()

        owner, seller, manager = "crawl.owner", "crawl.seller", "crawl.manager"
        listing = {"sale_type": "OPEN_TO_OFFERS", "asking_price": 18_000_000}
        await self.call(owner, "POST", "/sales", json={"player_id": str(ours_listed.id), **listing})
        await self.call(seller, "POST", "/sales", json={"player_id": str(theirs["Target"].id), **listing})
        sent = await self.offer(owner, theirs["Target"], selling, 14_000_000)
        await self.offer(seller, ours_wanted, buying, 9_000_000)
        await self.call(owner, "POST", "/conversation", json={"offer_id": sent, "audience": "both_clubs", "body": "We can move quickly on this one."})
        await self.call(manager, "POST", "/enquiries", json={"player_id": str(theirs["Asked"].id), "body": "Is he available?"})
        await self.call(owner, "POST", f"/players/{outside.id}/bring-in")  # so staff have a request to read
        # At the threshold, so it waits for approval.
        await self.call(manager, "POST", "/offers", expect=(202,), json={
            "player_id": str(theirs["Approval"].id), "to_club_id": str(selling.id), "fee_amount": 10_000_000})

        shortlist = await self.call(owner, "POST", "/scouting/shortlists", json={"name": "Midfield"})
        for n in ("Target", "Asked"):
            await self.call(owner, "POST", f"/scouting/shortlists/{shortlist['id']}/items", json={"player_id": str(theirs[n].id)})

        # One deal at every stage, and one of each ending.
        await self.deal(owner, seller, theirs["Client"], selling, 12_000_000)  # with the agent
        terms = await self.deal(owner, seller, theirs["Account"], selling, 8_000_000)
        await self.propose_terms(owner, terms, 55_000)
        papers = await self.deal(owner, seller, theirs["Papers"], selling, 7_000_000)
        await self.to_paperwork(owner, papers, 45_000)
        ready = await self.deal(owner, seller, theirs["Ready"], selling, 6_000_000)
        await self.to_paperwork(owner, ready, 45_000)
        await self.finish_paperwork(owner, seller, ready)
        fallen = await self.deal(owner, seller, theirs["Fallen"], selling, 5_000_000)
        await self.call(seller, "POST", f"/deals/{fallen}/collapse")
        signed = await self.deal(
            owner, seller, theirs["Signed"], selling, 16_000_000,
            instalments=[{"due_date": str(today + timedelta(days=30)), "amount": 10_000_000},
                         {"due_date": str(today + timedelta(days=210)), "amount": 6_000_000}],
            clauses=[{"clause_type": "APPEARANCES", "trigger_description": "After 25 league appearances", "amount": 1_000_000}],
        )
        await self.to_paperwork(owner, signed, 60_000)
        await self.finish_paperwork(owner, seller, signed)
        await self.call(owner, "POST", f"/deals/{signed}/advance")
        loan = await self.deal(
            owner, seller, theirs["Loanee"], selling, 0, deal_type="LOAN", loan_start=str(today), loan_end=str(june(today, 0)),
            loan_fee=1_000_000, wage_split_pct=0.6, option_to_buy=12_000_000,
        )
        await self.finish_loan(owner, seller, loan)

    async def finish_loan(self, buyer: str, seller: str, deal: str) -> None:
        await self.to_paperwork(buyer, deal, 40_000)
        await self.finish_paperwork(buyer, seller, deal)
        await self.call(buyer, "POST", f"/deals/{deal}/advance")

    async def approval(self) -> None:
        await self.club("approval.owner", "Calloway", threshold=D(10_000_000), staff=("manager", "finance"))
        await self.player("Threshold", await self.club("approval.seller", "Dunford"))

    async def loan(self) -> None:
        await self.club("loan.buyer", "Eastmere")
        await self.player("Borrowed", await self.club("loan.seller", "Farrowdale"), wage=48_000)

    async def own_terms(self) -> None:
        await self.club("player.buyer", "Gorsley")
        seller = await self.club("player.seller", "Hexbridge")
        player = await self.player("Decides", seller)
        await self.player("Unsigned", seller)
        user = await self.user("player.player", UserType.PLAYER)
        await create_player_profile(self.db, user.id, player.id)


async def fill(db, client: httpx.AsyncClient, today: date | None = None) -> None:
    today = today or datetime.now(timezone.utc).date()
    now = datetime.now(timezone.utc)
    db.add(TransferWindow(name="Nightly window", opens_at=now - timedelta(days=20), closes_at=now + timedelta(days=20)))
    password = hash_password(PASSWORD)  # once: it's slow on purpose
    for size in CLUB_WORD:
        s = Seeder(db, client, size, today, password)
        await s.approval()
        await s.loan()
        await s.own_terms()
        await s.crawl()
    await db.commit()


async def main() -> None:
    async with AsyncSessionLocal() as db:
        name = (await db.execute(text("SELECT current_database()"))).scalar_one()
        # The name first: nothing else is read from a database that isn't ours.
        problem = refusal(name, False) or refusal(name, (await db.execute(select(Player.id).limit(1))).first() is not None)
        if problem:
            sys.exit(problem)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://seed") as client:
            await fill(db, client)
    print("Seeded the nightly run.")


if __name__ == "__main__":
    asyncio.run(main())
