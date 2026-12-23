#!/usr/bin/env python
"""
Fill the browser test's throwaway database (e2e/, scripts/browser-test.sh).

Makes one set of people per screen size, so the desktop and phone runs never
touch the same player: a buying club, a selling club, an agent, and a player
under contract at the selling club whom the agent represents. The listing, the
offers and the deal are all made by the test itself, in the browser.

It refuses to run on any database not named transferx_browser_test: every
account here has the same published password.
"""
import asyncio
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, text

import app.main  # noqa: F401 (registers every model)
from app.auth.models import UserType
from app.auth.service import create_agent_profile, create_user
from app.clubs.service import create_club, create_club_finance
from app.database import AsyncSessionLocal
from app.mandates.models import Mandate, MandateStatus
from app.players.models import Contract, Player, PlayerPosition, PlayerStatus

DATABASE = "transferx_browser_test"
PASSWORD = "browser-test-1"

# The names e2e/tests/people.ts signs in with.
SETS = {
    "desktop": {"buyer": "Ashford Rovers", "seller": "Bramley Town", "agent": "Robin Desk", "player": "Danny Marlow"},
    "phone": {"buyer": "Calder United", "seller": "Dunmore Athletic", "agent": "Sam Pocket", "player": "Eddie Farrow"},
}


async def _club(db, email: str, name: str):
    user = await create_user(db, email, PASSWORD, UserType.CLUB)
    club = await create_club(db, user.id, name)
    club.country = "England"
    finance = await create_club_finance(db, club.id)
    finance.transfer_budget_total = Decimal("60000000")
    finance.wage_budget_total_weekly = Decimal("900000")
    return club


async def main() -> None:
    async with AsyncSessionLocal() as db:
        name = (await db.execute(text("SELECT current_database()"))).scalar_one()
        if name != DATABASE:
            sys.exit(f"Refusing to run: this database is {name!r}, not {DATABASE!r}.")
        if (await db.execute(select(Player.id).limit(1))).first():
            sys.exit("Already seeded. Start again with an empty database.")

        today = date.today()
        for key, who in SETS.items():
            await _club(db, f"buyer.{key}@browser.test", who["buyer"])
            seller = await _club(db, f"seller.{key}@browser.test", who["seller"])
            agent_user = await create_user(db, f"agent.{key}@browser.test", PASSWORD, UserType.AGENT)
            agent = await create_agent_profile(db, agent_user.id, who["agent"], "Touchline Agency", "England")
            player = Player(
                name=who["player"], age=24, nationality="England", position=PlayerPosition.MID,
                birth_date=today - timedelta(days=24 * 365 + 100),
                current_club_id=seller.id, status=PlayerStatus.CONTRACTED, agent_id=agent.id,
            )
            db.add(player)
            await db.flush()
            db.add(Contract(
                player_id=player.id, club_id=seller.id, wage_weekly=Decimal("40000"),
                start_date=today - timedelta(days=365), end_date=today + timedelta(days=3 * 365),
            ))
            db.add(Mandate(
                agent_id=agent.id, player_id=player.id, status=MandateStatus.ACTIVE, exclusive=True,
                start_date=today - timedelta(days=365), end_date=today + timedelta(days=365),
            ))
        await db.commit()
    print("Seeded the browser test.")


if __name__ == "__main__":
    asyncio.run(main())
