import uuid
from typing import Literal
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.common.schemas import WhoseMove
from app.deals.models import ClauseType, DealType
from app.offers.models import OfferEventType, OfferStatus
from app.players.schemas import ActiveDealStub


class ClubSummary(BaseModel):
    id: uuid.UUID
    name: str
    # The offer page shows it beside the name. A masked buyer's whole summary
    # is dropped (router._mask_buyer), so its crest never reaches the seller.
    crest_url: str | None = None
    model_config = {"from_attributes": True}


class PlayerSummary(BaseModel):
    id: uuid.UUID
    name: str
    position: str | None = None
    photo_url: str | None = None  # his photo, wherever his name is shown
    model_config = {"from_attributes": True}


# ── Deal structure on an offer ────────────────────────────────────────────────


class OfferInstalment(BaseModel):
    """One payment in the schedule. The schedule sums to the fee."""
    due_date: date
    amount: Decimal = Field(gt=0)


class OfferClause(BaseModel):
    """An add-on: an amount paid if something happens ("£2m after 50
    appearances"). `cap` bounds a clause that can pay more than once."""
    clause_type: ClauseType
    trigger_description: str = Field(min_length=1, max_length=300)
    amount: Decimal = Field(gt=0)
    cap: Decimal | None = Field(None, gt=0)


# ── Offer schemas ─────────────────────────────────────────────────────────────


class OfferDecisionRequest(BaseModel):
    """Optional body for accept and reject."""
    ai_assisted: bool = False


class OfferCreateRequest(BaseModel):
    player_id: uuid.UUID
    sale_id: uuid.UUID | None = None
    to_club_id: uuid.UUID | None = None
    fee_amount: Decimal | None = None
    wage_weekly: Decimal | None = None
    contract_years: int | None = Field(default=None, ge=1, le=5)
    contract_end_date: date | None = None
    add_ons: dict = {}
    expires_at: datetime | None = None
    # Approach without disclosing the buying club; the seller sees only the
    # league until they accept.
    is_anonymous: bool = False
    # Loan terms. Only PERMANENT and LOAN are offerable — FREE_TRANSFER and
    # PRE_CONTRACT are derived by the signing paths, never proposed by a club.
    # The full cross-field rules live in offers/service.validate_offer_terms,
    # which runs on every path including those that never see this schema.
    deal_type: DealType = DealType.PERMANENT
    loan_start: date | None = None
    loan_end: date | None = None
    loan_fee: Decimal | None = None
    wage_split_pct: Decimal | None = None
    option_to_buy: Decimal | None = None
    obligation_to_buy: bool = False
    recall_allowed: bool = False
    obligation_conditions: str | None = Field(None, max_length=1000)
    # Structure (permanent only). An empty schedule means one payment on
    # completion; empty clauses, no add-ons.
    instalments: list[OfferInstalment] = []
    clauses: list[OfferClause] = []
    sell_on_pct: Decimal | None = None
    # Required when a permanent offer's fee is £0; posted to the thread.
    no_fee_reason: str | None = Field(None, max_length=500)
    # Sent from a suggestion the assistant made (Lite's action card);
    # audited as AI_SUGGESTION_USED, not binding.
    ai_assisted: bool = False

    @field_validator("fee_amount", "wage_weekly", "loan_fee", "option_to_buy", mode="before")
    @classmethod
    def non_negative(cls, v):
        if v is not None and v < 0:
            raise ValueError("must be non-negative")
        return v

    @field_validator("deal_type")
    @classmethod
    def offerable_type(cls, v):
        if v not in (DealType.PERMANENT, DealType.LOAN):
            raise ValueError("An offer may only be PERMANENT or LOAN")
        return v


class OfferCounterRequest(BaseModel):
    fee_amount: Decimal | None = None
    wage_weekly: Decimal | None = None
    contract_years: int | None = Field(default=None, ge=1, le=5)
    contract_end_date: date | None = None
    add_ons: dict | None = None
    expires_at: datetime | None = None
    # Loan terms are negotiable; `deal_type` deliberately is not. Countering a
    # loan with a permanent offer is a different proposal, and allowing the
    # swap would make the deal's own audit trail incoherent.
    loan_start: date | None = None
    loan_end: date | None = None
    loan_fee: Decimal | None = None
    wage_split_pct: Decimal | None = None
    option_to_buy: Decimal | None = None
    # None leaves the clause as it is; true/false sets it.
    obligation_to_buy: bool | None = None
    recall_allowed: bool | None = None
    obligation_conditions: str | None = Field(None, max_length=1000)
    # Structure. None leaves it as it is; a list (empty included) replaces it.
    # An explicit "sell_on_pct": null removes the sell-on (as with the option).
    instalments: list[OfferInstalment] | None = None
    clauses: list[OfferClause] | None = None
    sell_on_pct: Decimal | None = None
    # The counter started from the assistant's suggestion; audited, not binding.
    ai_assisted: bool = False
    # Which suggestion: the counter advisor (default) or an Ask proposal.
    ai_feature: Literal["counter_advisor", "ask_proposal"] | None = None

    @field_validator("fee_amount", "wage_weekly", "loan_fee", "option_to_buy", mode="before")
    @classmethod
    def non_negative(cls, v):
        if v is not None and v < 0:
            raise ValueError("must be non-negative")
        return v


class OfferImproveRequest(BaseModel):
    """Item 2: the buyer raising their own pending offer, bypassing turn order."""
    fee_amount: Decimal | None = None
    wage_weekly: Decimal | None = None
    add_ons: dict | None = None
    loan_fee: Decimal | None = None


class OfferMessageRequest(BaseModel):
    body: str

    @field_validator("body")
    @classmethod
    def not_empty(cls, v):
        if not v.strip():
            raise ValueError("message body cannot be empty")
        return v.strip()


class OfferMessageResponse(BaseModel):
    id: uuid.UUID
    offer_id: uuid.UUID
    sender_club_id: uuid.UUID | None
    body: str
    created_at: datetime
    sender_club: ClubSummary | None = None
    model_config = {"from_attributes": True}


class OfferEventResponse(BaseModel):
    id: uuid.UUID
    offer_id: uuid.UUID
    event_type: OfferEventType
    actor_club_id: uuid.UUID | None
    payload: dict
    created_at: datetime
    model_config = {"from_attributes": True}


class OfferPendingApproval(BaseModel):
    """The viewer's own club's acceptance of this offer, waiting on an
    approver (an offer accepted at or above the club's threshold by a
    manager). Never shown to the other club."""
    id: uuid.UUID
    requested_by: str | None = None
    requested_at: datetime
    expires_at: datetime


class OfferResponse(BaseModel):
    id: uuid.UUID
    player_id: uuid.UUID
    sale_id: uuid.UUID | None
    # Nullable because an anonymous buyer is masked out of their own offer for
    # everyone but themselves and staff. The *id* has to go too, not just the
    # name — anyone holding it could read the club straight off GET /clubs/{id}.
    from_club_id: uuid.UUID | None
    to_club_id: uuid.UUID | None
    last_actor_club_id: uuid.UUID | None
    fee_amount: Decimal | None
    wage_weekly: Decimal | None
    contract_years: int | None
    contract_end_date: date | None
    add_ons: dict
    deal_type: DealType
    loan_start: date | None = None
    loan_end: date | None = None
    loan_fee: Decimal | None = None
    wage_split_pct: Decimal | None = None
    option_to_buy: Decimal | None = None
    obligation_to_buy: bool = False
    recall_allowed: bool = False
    obligation_conditions: str | None = None
    instalments: list[OfferInstalment] = []
    clauses: list[OfferClause] = []
    sell_on_pct: Decimal | None = None
    status: OfferStatus
    expires_at: datetime | None
    last_action_at: datetime
    created_at: datetime
    player: PlayerSummary | None = None
    from_club: ClubSummary | None = None
    to_club: ClubSummary | None = None
    messages: list[OfferMessageResponse] = []
    events: list[OfferEventResponse] = []
    # B1: set explicitly after model_validate() by the router — needs the
    # viewer's own club id, which isn't an attribute of the Offer row itself.
    whose_move: WhoseMove | None = None
    # The deal this offer produced, on the list and detail endpoints. `status`
    # above stays truthful about the *offer* — it really was accepted — but that
    # is not what became of the transfer, and ACCEPTED renders green whether the
    # deal completed or collapsed at personal terms. Readers need both facts.
    deal: ActiveDealStub | None = None
    pending_approval: OfferPendingApproval | None = None
    # What this offer holds of the viewer's own transfer budget: the buying club
    # only, so it's set explicitly by the router and never read off the row
    # (its name matches no Offer attribute). It stays at the buyer's own bid
    # while a seller's counter waits.
    held_from_your_budget: Decimal | None = None
    # Both parties always see *that* an offer is anonymous — a seller has to
    # know they are dealing with an undisclosed club, even before they know
    # which one. Only the identity is withheld, never the fact.
    is_anonymous: bool = False
    # Populated only while the buyer is actually masked from this viewer: the
    # one thing they do get told about the counterparty.
    buyer_league_name: str | None = None
    model_config = {"from_attributes": True}
