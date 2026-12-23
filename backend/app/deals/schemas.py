import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.agents.models import AgreementStatus, CommissionPayer, NegotiationStatus  # noqa: F401 (re-exported)
from app.common.schemas import WhoseMove
from app.config import settings
from app.deals.models import ClauseStatus, ClauseType, DealStage, DealStatus, DealType, MedicalStatus


class ClubSummary(BaseModel):
    id: uuid.UUID
    name: str
    crest_url: str | None = None
    model_config = {"from_attributes": True}


class PlayerSummary(BaseModel):
    id: uuid.UUID
    name: str
    position: str | None = None
    photo_url: str | None = None  # his photo, wherever his name is shown
    model_config = {"from_attributes": True}


class DealNoteResponse(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    author_club_id: uuid.UUID | None
    body: str
    created_at: datetime
    author_club: ClubSummary | None = None
    model_config = {"from_attributes": True}


class DealNoteRequest(BaseModel):
    body: str


class TransferActivityItem(BaseModel):
    id: uuid.UUID
    player: PlayerSummary | None = None
    buyer_club: ClubSummary | None = None
    seller_club: ClubSummary | None = None
    agreed_fee: Decimal | None = None
    fee_undisclosed: bool = False
    deal_type: DealType = DealType.PERMANENT
    is_auction_deal: bool = False
    completed_at: datetime | None
    created_at: datetime
    model_config = {"from_attributes": True}


class SetFeeVisibilityRequest(BaseModel):
    fee_undisclosed: bool


# ── Analytics schemas ─────────────────────────────────────────────────────────

class ClubTransferStat(BaseModel):
    club: ClubSummary
    count: int
    total_spend: Decimal

    model_config = {"from_attributes": True}


class PositionBreakdown(BaseModel):
    position: str
    count: int
    total_spend: Decimal


class OngoingStats(BaseModel):
    total_count: int
    by_stage: dict[str, int]
    total_committed_fees: Decimal


class CompletedStats(BaseModel):
    total_count: int
    total_spend: Decimal
    avg_fee: Decimal | None
    highest_fee_deal: TransferActivityItem | None
    top_transfers: list[TransferActivityItem]
    most_active_buyer: ClubTransferStat | None
    most_active_seller: ClubTransferStat | None
    by_position: list[PositionBreakdown]
    by_deal_type: dict[str, int] = Field(default_factory=dict)
    auction_count: int
    offer_count: int
    recent_30d_count: int
    recent_30d_spend: Decimal


class TransferAnalytics(BaseModel):
    completed: CompletedStats
    ongoing: OngoingStats


# ── Clause schemas (TRA-57) ───────────────────────────────────────────────────

class DealClauseResponse(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    clause_type: ClauseType
    trigger_description: str
    amount: Decimal
    cap: Decimal | None
    status: ClauseStatus
    created_at: datetime
    model_config = {"from_attributes": True}


class CreateClauseRequest(BaseModel):
    clause_type: ClauseType
    trigger_description: str
    amount: Decimal
    cap: Decimal | None = None


class UpdateClauseStatusRequest(BaseModel):
    status: ClauseStatus


# ── Instalment schemas (TRA-58) ───────────────────────────────────────────────

class InstalmentItem(BaseModel):
    due_date: date
    amount: Decimal


class CreateInstalmentsRequest(BaseModel):
    instalments: list[InstalmentItem]


class DealInstalmentResponse(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    due_date: date
    amount: Decimal
    paid: bool
    paid_at: datetime | None
    model_config = {"from_attributes": True}


# ── Medical check schemas (TRA-61) ───────────────────────────────────────────

class MedicalCheckResponse(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    status: MedicalStatus
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class UpsertMedicalCheckRequest(BaseModel):
    status: MedicalStatus
    notes: str | None = None


# ── Personal terms schemas (TRA-60) ──────────────────────────────────────────

class PersonalTermsResponse(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    agent_id: uuid.UUID | None = None
    wage_weekly: Decimal | None = None
    signing_bonus: Decimal | None = None
    length_years: int | None = None
    # The last day of the contract. Null only on terms from before it was agreed.
    contract_end_date: date | None = None
    player_consent: AgreementStatus
    # Whose terms these are: "BUYER" (the buying club's) or "PLAYER" (his
    # side's: the player or his agent). The other side answers (ADR 0012).
    proposed_by: str = "BUYER"
    player_has_account: bool
    agreed_at: datetime | None = None
    created_at: datetime
    # Item 9: the consent panel must show which club the player is being asked to join.
    buyer_club_id: uuid.UUID
    buyer_club_name: str
    # The signed terms the buying club attached when it recorded the player's
    # agreement (ADR 0006); a deal-room attachment, downloadable by those who
    # can see its channel.
    consent_evidence_attachment_id: uuid.UUID | None = None
    model_config = {"from_attributes": True}


class SetPersonalTermsRequest(BaseModel):
    # A wage below the offer's releases the buyer's committed wage, so a zero
    # or negative one would free budget for nothing (review item 15).
    wage_weekly: Decimal | None = Field(default=None, gt=0)
    signing_bonus: Decimal | None = Field(default=None, ge=0)
    # The last day of the contract. The app offers GET /deals/{id}/contract-end-dates;
    # any day between 30 days and max_contract_years after he can join is accepted.
    contract_end_date: date | None = None
    # Or at least this many years, which the server turns into a 30 June.
    length_years: int | None = Field(default=None, ge=1, le=settings.max_contract_years)
    # A line to the other side with a proposal or counter, shown in the history.
    note: str | None = Field(default=None, max_length=200)


class TermsRespondRequest(BaseModel):
    """The buying club's answer to the player side's terms."""
    agreement: AgreementStatus
    # On a decline, which ends the transfer: shown to the other side.
    reason: str | None = Field(default=None, max_length=500)


class DealAgentSummary(BaseModel):
    """Who represents the player on a deal: the agent invited to it, else his
    agent under an active mandate."""
    id: uuid.UUID
    display_name: str
    agency_name: str


# ── Agent negotiation schemas (TRA-127) ──────────────────────────────────────

class AgentNegotiationResponse(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    agent_id: uuid.UUID
    status: NegotiationStatus
    # Commission terms — the only thing negotiated at this stage (visible to
    # agent, staff, and buyer club). Personal terms live in PersonalTerms.
    commission_pct: Decimal | None = None
    commission_amount: Decimal | None = None
    commission_payer: CommissionPayer | None = None
    additional_conditions: str | None = None
    club_agreement: AgreementStatus
    # Whose terms are on the table: "AGENT" or "BUYER" (a counter). ADR 0012.
    proposed_by: str = "AGENT"
    created_at: datetime
    agreed_at: datetime | None = None
    model_config = {"from_attributes": True}


class UpdateNegotiationTermsRequest(BaseModel):
    commission_pct: Decimal | None = Field(default=None, ge=0, lt=1)
    commission_amount: Decimal | None = Field(default=None, ge=0)
    commission_payer: CommissionPayer | None = None
    additional_conditions: str | None = None
    note: str | None = Field(default=None, max_length=200)


class NegotiationRespondRequest(BaseModel):
    agreement: AgreementStatus
    # On a decline, which ends the transfer: shown to the other side.
    reason: str | None = Field(default=None, max_length=500)


class CommissionCounterRequest(BaseModel):
    """The buying club's counter to the agent's commission (percentage or flat fee)."""
    commission_pct: Decimal | None = Field(default=None, ge=0, lt=1)
    commission_amount: Decimal | None = Field(default=None, ge=0)
    commission_payer: CommissionPayer
    note: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _require_pct_or_amount(self) -> "CommissionCounterRequest":
        if self.commission_pct is None and self.commission_amount is None:
            raise ValueError("Provide either commission_pct or commission_amount")
        return self


class TermProposalResponse(BaseModel):
    """One round of a negotiation (ADR 0012). `terms` holds money as strings."""
    id: uuid.UUID
    kind: str
    side: str
    terms: dict
    note: str | None = None
    created_at: datetime
    model_config = {"from_attributes": True}


class PlayerConsentRequest(BaseModel):
    agreement: AgreementStatus
    # Required when the buying club records the player's agreement: the signed
    # terms, uploaded to the deal room first.
    evidence_attachment_id: uuid.UUID | None = None
    # On a decline, which ends the transfer: shown to the other side.
    reason: str | None = Field(default=None, max_length=500)


# ── Update deal request (TRA-56) ──────────────────────────────────────────────

class UpdateDealRequest(BaseModel):
    deal_type: DealType | None = None
    loan_start: date | None = None
    loan_end: date | None = None
    loan_fee: Decimal | None = None
    option_to_buy: Decimal | None = None
    obligation_to_buy: bool | None = None
    obligation_conditions: str | None = None
    sell_on_pct: Decimal | None = None

    @model_validator(mode="after")
    def _validate_sell_on(self) -> "UpdateDealRequest":
        if self.sell_on_pct is not None and not (Decimal("0") <= self.sell_on_pct <= Decimal("1")):
            raise ValueError("sell_on_pct must be between 0 and 1")
        return self


# ── Deal response ─────────────────────────────────────────────────────────────

class PaperworkStep(BaseModel):
    """One step of the PAPERWORK checklist (migration 0077)."""
    key: str
    owner: str  # "buyer" | "seller"
    label: str
    done: bool


class DealResponse(BaseModel):
    id: uuid.UUID
    sale_id: uuid.UUID | None
    bid_id: uuid.UUID | None
    offer_id: uuid.UUID | None
    buyer_club_id: uuid.UUID
    seller_club_id: uuid.UUID | None
    player_id: uuid.UUID
    agreed_fee: Decimal
    agreed_wage_weekly: Decimal | None
    status: DealStatus
    stage: DealStage
    # TRA-56
    deal_type: DealType = DealType.PERMANENT
    is_release_clause: bool = False
    effective_date: date | None = None
    fee_undisclosed: bool = False
    loan_start: date | None = None
    loan_end: date | None = None
    loan_fee: Decimal | None = None
    wage_split_pct: Decimal | None = None
    recall_allowed: bool = False
    option_to_buy: Decimal | None = None
    obligation_to_buy: bool = False
    obligation_conditions: str | None = None
    # The consented personal terms, carried onto the deal at PERSONAL_TERMS → PAPERWORK.
    signing_bonus: Decimal | None = None
    contract_length_years: int | None = None
    contract_end_date: date | None = None
    # The club-run paperwork checklist. `paperwork` is the checklist itself,
    # in order; the timestamps say when each club acted.
    agreement_signed_by_buyer_at: datetime | None = None
    agreement_signed_by_seller_at: datetime | None = None
    registration_submitted_at: datetime | None = None
    paperwork: list[PaperworkStep] = []
    # TRA-57
    sell_on_pct: Decimal | None = None
    clauses: list[DealClauseResponse] = []
    # TRA-58
    instalments: list[DealInstalmentResponse] = []
    # TRA-59
    agent_commission_pct: Decimal | None = None
    agent_commission_amount: Decimal | None = None
    commission_payer: CommissionPayer | None = None
    commission_agent_id: uuid.UUID | None = None
    # TRA-60
    personal_terms: PersonalTermsResponse | None = None
    # TRA-61
    medical_check: MedicalCheckResponse | None = None
    notes: str | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    is_auction_deal: bool = False
    buyer_club: ClubSummary | None = None
    seller_club: ClubSummary | None = None
    # Item 5: completion SLA
    sla_deadline: datetime | None = None
    sla_escalated_at: datetime | None = None
    # The deal collapses then unless it has completed (product ADR 0014).
    expires_at: datetime | None = None
    player: PlayerSummary | None = None
    deal_notes: list[DealNoteResponse] = []
    # B1
    whose_move: WhoseMove | None = None
    # A collapsed deal: why (optional) and which club called it off (None
    # for a staff override). Both clubs see these, as on the timeline.
    collapse_reason: str | None = None
    collapsed_by_club_id: uuid.UUID | None = None
    # TX-17: a mutual cancellation one club has asked for, waiting on the other.
    cancellation_requested_by_club_id: uuid.UUID | None = None
    cancellation_reason: str | None = None
    cancellation_requested_at: datetime | None = None
    # The player's agent on this deal, named on every negotiation stage.
    agent: DealAgentSummary | None = None
    model_config = {"from_attributes": True}


class DealCollapseRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class DealCancellationRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class DealCancellationAnswer(BaseModel):
    agree: bool
    note: str | None = Field(default=None, max_length=500)
