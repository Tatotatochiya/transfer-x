from calendar import monthrange
from datetime import date


def add_months(day: date, months: int) -> date:
    """The same day `months` calendar months on (or back, if negative), or that
    month's last day if it's shorter. Contracts end on dates like 30 June, so
    30-day months miss them: six months from 30 December is 30 June, not 28."""
    years, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + years, month + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))
