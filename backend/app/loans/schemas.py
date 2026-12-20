import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.loans.models import LoanStatus


class LoanClubSummary(BaseModel):
    id: uuid.UUID
    name: str
    crest_url: str | None = None
    model_config = {"from_attributes": True}


class LoanPlayerSummary(BaseModel):
    id: uuid.UUID
    name: str
    position: str | None = None
    photo_url: str | None = None
    model_config = {"from_attributes": True}


class LoanWorldTeamSummary(BaseModel):
    id: uuid.UUID
    name: str
    crest_url: str | None = None
    model_config = {"from_attributes": True}


class LoanResponse(BaseModel):
    id: uuid.UUID
    player_id: uuid.UUID
    deal_id: uuid.UUID | None = None
    parent_club_id: uuid.UUID | None = None
    loanee_club_id: uuid.UUID | None = None
    parent_world_team_id: uuid.UUID | None = None
    loanee_world_team_id: uuid.UUID | None = None
    start_date: date
    end_date: date
    loan_fee: Decimal | None = None
    wage_split_pct: Decimal | None = None
    loanee_wage_share: Decimal
    option_to_buy: Decimal | None = None
    obligation_to_buy: bool = False
    obligation_conditions: str | None = None
    recall_allowed: bool = False
    status: LoanStatus
    ended_at: datetime | None = None
    end_reason: str | None = None
    # Set once the loan is being made permanent. Non-null means an option was
    # exercised or an obligation crystallised, and that deal is now running.
    conversion_deal_id: uuid.UUID | None = None
    # A conditional obligation: each club's answer to "were its conditions
    # met?" — "MET", "NOT_MET" or null. Both MET starts the purchase.
    parent_obligation_answer: str | None = None
    loanee_obligation_answer: str | None = None
    created_at: datetime

    player: LoanPlayerSummary | None = None
    parent_club: LoanClubSummary | None = None
    loanee_club: LoanClubSummary | None = None
    parent_world_team: LoanWorldTeamSummary | None = None
    loanee_world_team: LoanWorldTeamSummary | None = None

    # Which side the *caller* is on. The same row means different things to the
    # two clubs — one is missing a player, the other has borrowed one — and
    # every consumer would otherwise re-derive it by comparing club ids.
    direction: str | None = None

    model_config = {"from_attributes": True}
