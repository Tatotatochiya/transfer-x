"""Rescale a club's contract wages to a set average a week, keeping each
player's share of the bill, and its wage budget to 30% above the new bill.

Onboarding (onboard_premier_league_clubs.py) sets each wage from the fee
model: 0.4% of his value a week. Until the valuation weights by league
(leagues-and-club-teams spec §5.2), a promoted club's squad is valued on
Championship form as if it were Premier League form, and its wage bill
comes out above the Premier League's biggest clubs. This brings it into line.

Each club's change is an audit event (CLUB_WAGES_RESET). Only a club with no
wages committed to open deals is changed: its reserved wages must equal its
contracts' total.

  python scripts/reset_club_wages.py --clubs "Coventry,Hull City,Ipswich" --average 35000 [--dry-run]
"""
import argparse
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

import backfill_demo_squad_contracts  # noqa: E402,F401  registers every model module
from app.audit import service as audit_service  # noqa: E402
from app.clubs.models import Club, ClubFinance  # noqa: E402
from app.config import settings  # noqa: E402
from app.players.models import Contract, Player  # noqa: E402


def _round(wage: Decimal) -> Decimal:
    return max(Decimal("1000"), (wage / 500).quantize(Decimal("1")) * 500)


async def main(args) -> None:
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    average = Decimal(args.average)
    names = [n.strip() for n in args.clubs.split(",") if n.strip()]

    async with session_factory() as db:
        for name in names:
            club = (await db.execute(select(Club).where(Club.name == name))).scalar_one_or_none()
            if club is None:
                sys.exit(f"No club called {name!r}")
            finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club.id))).scalar_one()
            contracts = (await db.execute(select(Contract).where(
                Contract.club_id == club.id, Contract.is_active.is_(True), Contract.wage_weekly.is_not(None),
            ))).scalars().all()
            old_bill = sum((c.wage_weekly for c in contracts), Decimal("0"))
            if not contracts or old_bill == 0:
                print(f"  {name}: no wages to rescale")
                continue
            if finance.wage_reserved_weekly != old_bill:
                sys.exit(f"{name}: reserved wages £{finance.wage_reserved_weekly:,.0f} aren't its contracts' "
                         f"£{old_bill:,.0f}; it has wages on open deals, so it's left alone")

            factor = average * len(contracts) / old_bill
            players = {p.id: p for p in (await db.execute(
                select(Player).where(Player.id.in_([c.player_id for c in contracts])))).scalars()}
            new_bill = Decimal("0")
            for c in contracts:
                new = _round(c.wage_weekly * factor)
                player = players.get(c.player_id)
                if player is not None and player.wage_weekly == c.wage_weekly:
                    player.wage_weekly = new
                c.wage_weekly = new
                new_bill += new
            old_budget = finance.wage_budget_total_weekly
            finance.wage_reserved_weekly = new_bill
            finance.wage_budget_total_weekly = (new_bill * Decimal("1.3") / 1000).quantize(Decimal("1")) * 1000
            await audit_service.emit(
                db, entity_type="CLUB", entity_id=club.id, action="CLUB_WAGES_RESET",
                payload={"players": len(contracts), "average": str(average),
                         "wage_bill": [str(old_bill), str(new_bill)],
                         "wage_budget": [str(old_budget), str(finance.wage_budget_total_weekly)]},
                description=f"Wages rescaled to an average of £{average:,.0f} a week",
            )
            print(f"  {name}: {len(contracts)} players, wage bill £{old_bill:,.0f} → £{new_bill:,.0f}/wk, "
                  f"budget £{finance.wage_budget_total_weekly:,.0f}/wk")

        if args.dry_run:
            await db.rollback()
            print("Dry run — nothing written.")
        else:
            await db.commit()
            print("Written.")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clubs", required=True, help="Club names, comma-separated")
    parser.add_argument("--average", type=int, default=35_000, help="Average weekly wage, £")
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main(parser.parse_args()))
