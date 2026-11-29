"""Check each club's reserved wages against what backs them, and fix the
clubs named.

`ClubFinance.wage_reserved_weekly` is the club's running wage bill plus the
wages its open offers hold (clubs/service.py: a completed signing's wage
moves there from committed). So it should equal its active contracts' wages
plus those offers'. Committed wages (deals in progress) aren't touched.

The original three clubs (Liverpool, Chelsea, Arsenal) were set up before
contracts carried wages, and their reserved wages never took the squad's
bill: £0–275k a week against £1.2–1.4m of contracts. Their wage budgets were
entered as £45–51m a week. --fix sets reserved to what backs it and, with
--budget, the wage budget to 30% above the bill, as onboarding does for every
other club. Each change is an audit event (CLUB_WAGE_BILL_RECONCILED).

  python scripts/reconcile_wage_bills.py                       # report every club
  python scripts/reconcile_wage_bills.py --fix "Liverpool,Chelsea,Arsenal" --budget [--dry-run]
"""
import argparse
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

import backfill_demo_squad_contracts  # noqa: E402,F401  registers every model module
from app.audit import service as audit_service  # noqa: E402
from app.clubs import service as clubs_service  # noqa: E402
from app.clubs.models import Club, ClubFinance  # noqa: E402
from app.config import settings  # noqa: E402
from app.players.models import Contract  # noqa: E402

BUDGET_HEADROOM = Decimal("1.3")


def _thousands(x: Decimal) -> Decimal:
    return (x / 1000).quantize(Decimal("1")) * 1000


async def main(args) -> None:
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    to_fix = {n.strip() for n in (args.fix or "").split(",") if n.strip()}

    async with session_factory() as db:
        clubs = (await db.execute(select(Club).order_by(Club.name))).scalars().all()
        missing = to_fix - {c.name for c in clubs}
        if missing:
            sys.exit(f"No club called {', '.join(sorted(missing))}")
        print(f"{'club':22} {'contracts':>11} {'offers':>9} {'expected':>11} {'reserved':>11} "
              f"{'committed':>10} {'budget':>12}")
        for club in clubs:
            finance = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club.id))).scalar_one_or_none()
            if finance is None:
                continue
            bill = (await db.execute(select(func.coalesce(func.sum(Contract.wage_weekly), 0)).where(
                Contract.club_id == club.id, Contract.is_active.is_(True)))).scalar_one()
            bill = Decimal(bill)
            offers = sum((i.wage_weekly_amount or Decimal("0")
                          for i in await clubs_service.get_commitments(db, club.id) if i.status == "reserved"),
                         Decimal("0"))
            expected = bill + offers
            off = finance.wage_reserved_weekly != expected
            if not off and club.name not in to_fix:
                continue
            print(f"{club.name[:22]:22} {bill:>11,.0f} {offers:>9,.0f} {expected:>11,.0f} "
                  f"{finance.wage_reserved_weekly:>11,.0f} {finance.wage_committed_weekly:>10,.0f} "
                  f"{finance.wage_budget_total_weekly:>12,.0f}")
            if club.name not in to_fix:
                continue

            before = {"reserved": str(finance.wage_reserved_weekly), "budget": str(finance.wage_budget_total_weekly)}
            finance.wage_reserved_weekly = expected
            if args.budget:
                finance.wage_budget_total_weekly = _thousands(bill * BUDGET_HEADROOM)
            if finance.wage_remaining_weekly < 0:
                sys.exit(f"{club.name}: the new budget £{finance.wage_budget_total_weekly:,.0f} is below its reserved "
                         f"and committed wages; nothing written")
            await audit_service.emit(
                db, entity_type="CLUB", entity_id=club.id, action="CLUB_WAGE_BILL_RECONCILED",
                payload={"contracts": str(bill), "offers": str(offers), "before": before,
                         "after": {"reserved": str(finance.wage_reserved_weekly),
                                   "budget": str(finance.wage_budget_total_weekly)}},
                description="Reserved wages set to its contracts and open offers"
                            + (", wage budget to 30% above its bill" if args.budget else ""),
            )
            print(f"  → reserved £{finance.wage_reserved_weekly:,.0f}/wk, budget £{finance.wage_budget_total_weekly:,.0f}/wk, "
                  f"£{finance.wage_remaining_weekly:,.0f}/wk left")

        if not to_fix:
            await db.rollback()
            print("Report only — nothing written.")
        elif args.dry_run:
            await db.rollback()
            print("Dry run — nothing written.")
        else:
            await db.commit()
            print("Written.")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fix", help="Club names to fix, comma-separated; without it, only a report")
    parser.add_argument("--budget", action="store_true", help="Also set the wage budget to 30%% above the bill")
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main(parser.parse_args()))
