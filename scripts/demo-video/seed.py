"""Data for the demo video: two invented clubs with full squads, an agent, and
the player who moves. Piped into the throwaway API container by render.sh.

Every club, person and figure is made up. It refuses any database but the
throwaway one, because these accounts share a published password.
"""
import asyncio
import random
import sys
from datetime import date, timedelta
from decimal import Decimal as D

from sqlalchemy import select, text

import app.main  # noqa: F401 (registers every model)
from app.auth.models import UserType
from app.auth.service import create_agent_profile, create_user
from app.clubs.service import create_club, create_club_finance
from app.database import AsyncSessionLocal
from app.lite.models import UserPreference
from app.mandates.models import Mandate, MandateStatus
from app.players.models import Contract, Player, PlayerPosition, PlayerStatus
from app.stats.models import PlayerForm, PlayerStats
from app.valuation.constants import ValuationConfidence
from app.valuation.models import PlayerValuation

PASSWORD = "demo-video-1"
LEAGUE = "National First Division"
STAR = "Marcus Elwood"

SQUADS = {
    "buyer": ("Meridian FC", "Port Meridian", "#1f3a5f", [
        ("Tom Ashdown", "GK", 28, 14), ("Luca Ferrand", "GK", 22, 5), ("Ben Oakhurst", "DEF", 26, 18), ("Kofi Darrow", "DEF", 24, 21),
        ("Elias Norling", "DEF", 29, 12), ("Jamie Thorpe", "DEF", 21, 9), ("Rafael Quill", "DEF", 31, 6), ("Owen Marsh", "MID", 27, 24),
        ("Idris Falk", "MID", 32, 5), ("Callum Reyes", "MID", 23, 19), ("Samir Holt", "FWD", 25, 32), ("Danny Voss", "FWD", 22, 17),
        ("Leon Hartwell", "FWD", 30, 11)]),
    "seller": ("Castlebrook United", "Castlebrook", "#7a1f2b", [
        ("Will Penrose", "GK", 27, 11), ("Aaron Lusk", "DEF", 25, 13), ("Nico Brandt", "DEF", 23, 15), ("Joel Kerrigan", "DEF", 28, 10),
        ("Peter Vance", "DEF", 30, 5), ("Hugo Lindqvist", "MID", 26, 14), ("Theo Mallory", "MID", 21, 12), ("Ray Castellan", "MID", 29, 9),
        ("Ollie Trent", "FWD", 24, 18), ("Marco Bellweather", "FWD", 27, 16)]),
}


def valuation(player, value: float, band: float = 0.15) -> PlayerValuation:
    m = D(1_000_000)
    return PlayerValuation(
        player_id=player.id, fair_value=D(str(value)) * m, fair_value_low=D(str(round(value * (1 - band), 1))) * m,
        fair_value_high=D(str(round(value * (1 + band), 1))) * m, performance_score=D("68"), confidence=ValuationConfidence.HIGH,
        model_version="market-v3", league_tier=1, age_factor=D("1.05"))


def season(player, club: str, year: int, apps: int, goals: int, assists: int, rating: str) -> PlayerStats:
    return PlayerStats(
        player_id=player.id, vendor="demo", season=str(year), league_name=LEAGUE, team_name=club, appearances=apps, lineups=apps - 1,
        minutes=apps * 84, goals=goals, assists=assists, avg_rating=D(rating), key_passes=apps * 2, tackles_total=apps * 2,
        interceptions=apps, pass_accuracy=87, shots_total=apps * 2, shots_on_target=apps, duels_total=apps * 9, duels_won=apps * 5,
        dribbles_attempts=apps * 3, dribbles_success=apps * 2, passes_total=apps * 52, position_played="M")


async def main() -> None:
    rng = random.Random(7)
    today = date.today()
    june = lambda years: date(today.year + years, 6, 30)  # noqa: E731
    async with AsyncSessionLocal() as db:
        name = (await db.execute(text("SELECT current_database()"))).scalar_one()
        if name != "transferx_browser_test":
            sys.exit(f"Refusing to run: this database is {name!r}.")
        if (await db.execute(select(Player.id).limit(1))).first():
            sys.exit("Already seeded. Start again with an empty database.")

        clubs = {}
        for role, (club_name, city, colour, squad) in SQUADS.items():
            user = await create_user(db, f"{role}@demo.video", PASSWORD, UserType.CLUB)
            # The buyer works in the full app on the laptop, the seller in Lite on the phone.
            db.add(UserPreference(user_id=user.id, lite_mode=role == "seller"))
            club = clubs[role] = await create_club(db, user.id, club_name)
            club.country, club.city, club.league_name, club.verified = "England", city, LEAGUE, True
            club.crest_url, club.brand_primary = f"/demo-assets/{role}.svg", colour
            wages = 0
            for who, position, age, value in squad:
                p = Player(name=who, age=age, nationality="England", position=PlayerPosition[position], current_club_id=club.id,
                           birth_date=today - timedelta(days=age * 365 + rng.randint(20, 300)), status=PlayerStatus.CONTRACTED)
                db.add(p)
                await db.flush()
                wage = 20_000 + value * 2_500
                wages += wage
                db.add(Contract(player_id=p.id, club_id=club.id, wage_weekly=D(wage), start_date=june(-2), end_date=june(rng.choice([1, 2, 2, 3]))))
                db.add(valuation(p, value))
                db.add(season(p, club_name, today.year, rng.randint(12, 18), rng.randint(0, 6), rng.randint(0, 5), f"{rng.uniform(6.6, 7.4):.2f}"))
                db.add(PlayerForm(player_id=p.id, form_score=D(rng.randint(55, 78))))
            if role == "seller":
                wages += 60_000  # the star's, below
            finance = await create_club_finance(db, club.id)
            finance.transfer_budget_total, finance.wage_budget_total_weekly = D(60_000_000), D(1_000_000)
            finance.wage_committed_weekly = D(wages)

        agent_user = await create_user(db, "agent@demo.video", PASSWORD, UserType.AGENT)
        agent_user.first_name, agent_user.last_name = "Daniel", "Reeve"
        agent = await create_agent_profile(db, agent_user.id, "Daniel Reeve", "Northgate Sports", "England")
        seller = clubs["seller"]
        star = Player(name=STAR, age=24, nationality="England", position=PlayerPosition.MID, birth_date=today - timedelta(days=24 * 365 + 100),
                      current_club_id=seller.id, status=PlayerStatus.CONTRACTED, agent_id=agent.id, height="183 cm")
        db.add(star)
        await db.flush()
        db.add(Contract(player_id=star.id, club_id=seller.id, wage_weekly=D(60_000), start_date=june(-2), end_date=june(2)))
        db.add(valuation(star, 22.5, 0.12))
        for row in ((0, 18, 6, 5, "7.42"), (1, 34, 9, 8, "7.28"), (2, 29, 5, 6, "7.05")):
            db.add(season(star, seller.name, today.year - row[0], *row[1:]))
        db.add(PlayerForm(player_id=star.id, form_score=D(81), trend=D(4)))
        db.add(Mandate(agent_id=agent.id, player_id=star.id, status=MandateStatus.ACTIVE, exclusive=True,
                       start_date=today - timedelta(days=365), end_date=today + timedelta(days=365)))
        await db.commit()
    print("Seeded the demo.")


asyncio.run(main())
