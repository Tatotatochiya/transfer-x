import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.common.schemas import WhoseMove

ColumnKey = Literal["talking", "offers", "fee_agreed", "terms", "paperwork", "done"]


class BoardOther(BaseModel):
    """Another open item for the same player in the same column (a second
    offer for him, say): enough to tell them apart and open it."""
    kind: Literal["enquiry", "listing", "offer", "deal"]
    entity_id: uuid.UUID
    counterparty: str | None = None  # masked as on its own card
    amount: Decimal | None = None
    is_loan: bool = False
    detail: str
    whose_move: WhoseMove = WhoseMove.NEITHER
    deadline: datetime | None = None
    link: str


class BoardCard(BaseModel):
    """One player the club is buying or selling, at its furthest point
    (product ADR 0008)."""
    key: str  # side:player_id, stable across refreshes
    side: Literal["BUYING", "SELLING"]
    column: ColumnKey | Literal["closed"]
    kind: Literal["enquiry", "listing", "offer", "deal"]
    entity_id: uuid.UUID
    player_id: uuid.UUID
    player_name: str
    player_position: str | None = None
    player_photo_url: str | None = None
    counterparty: str | None = None  # masked while an anonymous buyer is hidden
    amount: Decimal | None = None
    # Its amount is a loan fee, which can't be ranked against a transfer fee.
    is_loan: bool = False
    detail: str
    whose_move: WhoseMove = WhoseMove.NEITHER
    deadline: datetime | None = None
    link: str
    updated_at: datetime | None = None
    # Other open items for the same player in the same column (e.g. three
    # offers received): the card shows the most pressing one.
    others: int = 0
    # Those items themselves, most pressing first, so the board can open any of them.
    other_items: list[BoardOther] = []
    # Your move, and the other side has chased it since it last moved
    # (docs/feature_spec/move-reminders): shown in red on the card.
    chased: Literal["REMINDED", "ESCALATED"] | None = None


class BoardColumn(BaseModel):
    key: ColumnKey
    label: str
    cards: list[BoardCard]


class BoardResponse(BaseModel):
    columns: list[BoardColumn]
    closed: list[BoardCard]
    counts: dict[str, int]  # buying / selling / your_move / your_move_items


class BoardHistoryResponse(BaseModel):
    items: list[BoardCard]
    total: int
    page: int
    page_size: int
