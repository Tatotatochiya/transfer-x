import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class DashboardItem(BaseModel):
    """B2: one tier-1 'waiting on you' card. `kind` + `id` are enough to
    identify the underlying entity; the rest is display-ready summary data so
    the dashboard can render without a follow-up fetch per row."""
    kind: Literal["approval", "deal", "offer", "enquiry"]
    id: uuid.UUID
    player_name: str | None = None
    player_id: uuid.UUID | None = None
    player_photo_url: str | None = None
    club_name: str | None = None
    amount: Decimal | None = None
    reason: str
    link: str
    side: Literal["BUYING", "SELLING"] | None = None
    # A loan's fee can't be ranked against a transfer fee, so the Dashboard
    # names no best offer when one of several is a loan.
    is_loan: bool = False
    # An anonymous buyer: `club_name` is its league, not its name.
    club_hidden: bool = False
    # When the chance to act runs out — an approval's TTL, an offer's expiry,
    # or the day a deal collapses unless it completes (often null: only a deal
    # held to a window has one). Urgency is half of "waiting on you", so a
    # consumer that only had `reason` would have to re-fetch each entity to
    # show a countdown.
    deadline: datetime | None = None


class DashboardResponse(BaseModel):
    waiting_on_you: list[DashboardItem]
