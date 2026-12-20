"""The English divisions TransferEx covers, top first (leagues-and-club-teams
spec §5.3), and which one a club or player is in.

A player's division is his team's league: his club's on TransferEx, else the
real-world team he plays for. Welsh clubs play in the EFL too (Cardiff,
Swansea, Wrexham, Newport), so a Welsh team in one of these leagues counts.
Everything else is "other": a league abroad, a cup, or no team at all.
"""
from sqlalchemy import and_, func, not_, or_

DIVISIONS = {
    "premier_league": "Premier League",
    "championship": "Championship",
    "league_one": "League One",
    "league_two": "League Two",
}
OTHER = "other"
ALL = (*DIVISIONS, OTHER)
COUNTRIES = ("England", "Wales")


def division_of(league_name: str | None, country: str | None) -> str:
    if country in COUNTRIES:
        for key, name in DIVISIONS.items():
            if (league_name or "").strip() == name:
                return key
    return OTHER


def nearby(division: str) -> list[str]:
    """A club's own division and the ones either side: the market's default.
    Empty (browse all) for a club outside them."""
    order = list(DIVISIONS)
    if division not in order:
        return []
    i = order.index(division)
    return order[max(0, i - 1):i + 2]


def parse(value: str | None) -> list[str]:
    """A comma-separated `divisions` query parameter. Raises ValueError for
    an unknown one."""
    keys = [v.strip() for v in (value or "").split(",") if v.strip()]
    unknown = [k for k in keys if k not in ALL]
    if unknown:
        raise ValueError(f"Unknown division(s): {', '.join(unknown)}. Choose from {', '.join(ALL)}.")
    return keys


def clause(keys: list[str], league_col, country_col):
    """SQL for "in one of these divisions", over a league and country column."""
    league = func.coalesce(league_col, "")
    country = func.coalesce(country_col, "")

    def named(key: str):
        return and_(league == DIVISIONS[key], country.in_(COUNTRIES))

    parts = [named(k) for k in keys if k in DIVISIONS]
    if OTHER in keys:
        parts.append(not_(or_(*(named(k) for k in DIVISIONS))))
    return or_(*parts)
