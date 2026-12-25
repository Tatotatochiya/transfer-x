import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, Uuid, func, text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.agents.models import AgreementStatus, CommissionPayer  # noqa: F401 — resolve Mapped forward refs


def commission_from_buyer(amount: Decimal | None, payer) -> Decimal:
    """What a commission costs the buying club. It agrees the terms, so one
    that doesn't say who pays is the club's; only "the player" (or, on deals
    from before ADR 0012, the selling club) takes it off the club's budget."""
    if getattr(payer, "value", payer) in ("PLAYER", "SELLER"):
        return Decimal("0")
    return amount or Decimal("0")


class DealStatus(str, enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_COMPLETION = "PENDING_COMPLETION"
    COMPLETED = "COMPLETED"
    COLLAPSED = "COLLAPSED"


class DealStage(str, enum.Enum):
    AGREEMENT = "AGREEMENT"
    AGENT_NEGOTIATION = "AGENT_NEGOTIATION"  # TRA-125/127: inserted when player has active mandate
    PERSONAL_TERMS = "PERSONAL_TERMS"        # TRA-60: player consents to wage/contract terms
    PAPERWORK = "PAPERWORK"
    CONFIRMED = "CONFIRMED"
    COMPLETED = "COMPLETED"


class DealType(str, enum.Enum):
    PERMANENT = "PERMANENT"
    LOAN = "LOAN"
    FREE_TRANSFER = "FREE_TRANSFER"
    PRE_CONTRACT = "PRE_CONTRACT"


class ClauseType(str, enum.Enum):
    APPEARANCES = "APPEARANCES"
    GOALS = "GOALS"
    PROMOTION = "PROMOTION"
    RESALE = "RESALE"
    OTHER = "OTHER"


class ClauseStatus(str, enum.Enum):
    PENDING = "PENDING"
    TRIGGERED = "TRIGGERED"
    PAID = "PAID"


# TX-13: one open deal per player past personal terms (migration 0130).
_ONE_COMMITTED_WHERE = (
    "(status = 'IN_PROGRESS' AND stage IN ('PAPERWORK', 'CONFIRMED')) OR status = 'PENDING_COMPLETION'"
)


class Deal(Base):
    __tablename__ = "deals"
    __table_args__ = (
        Index("uq_deals_one_committed_per_player", "player_id", unique=True,
              postgresql_where=text(_ONE_COMMITTED_WHERE), sqlite_where=text(_ONE_COMMITTED_WHERE)),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sale_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    bid_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bids.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    offer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("offers.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    buyer_club_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    seller_club_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    player_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("players.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    agreed_fee: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    agreed_wage_weekly: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    status: Mapped[DealStatus] = mapped_column(
        SAEnum(DealStatus, name="dealstatus"),
        nullable=False,
        default=DealStatus.IN_PROGRESS,
        index=True,
    )
    stage: Mapped[DealStage] = mapped_column(
        SAEnum(DealStage, name="dealstage"),
        nullable=False,
        default=DealStage.AGREEMENT,
        index=True,
    )
    # TRA-56: loan fields
    deal_type: Mapped[DealType] = mapped_column(
        SAEnum(DealType, name="dealtype"),
        nullable=False,
        default=DealType.PERMANENT,
        server_default="PERMANENT",
    )
    # P1.2: release-clause buyout (seller has no agreement-sign/collapse veto)
    # and deferred effective date for Bosman pre-contracts (current contract end_date).
    is_release_clause: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # D1: when True, agreed_fee is hidden on the /transfers feed and excluded from
    # transfer-analytics fee totals/rankings (participants still see it in the deal room).
    fee_undisclosed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    loan_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    loan_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    loan_fee: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    # The loanee's share of the wage, 0.0–1.0 (a fraction, like sell_on_pct).
    # Carried from the offer so the deal records what was actually agreed
    # rather than re-deriving it. Null on a permanent deal.
    wage_split_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    # Whether the parent club may end the loan early. A plain boolean in v1 —
    # appearance-conditional recalls belong on DealClause if ever wanted.
    recall_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    option_to_buy: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    obligation_to_buy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    obligation_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    # TRA-57: sell-on percentage (0.0–1.0), recorded on the selling club's side
    sell_on_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    # The personal terms the player consented to, carried here when the deal
    # leaves PERSONAL_TERMS and used at completion (migration 0075). The
    # consented wage replaces `agreed_wage_weekly`.
    signing_bonus: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    contract_length_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The agreed last day of his contract (migration 0134), usually a 30 June.
    # Null on terms agreed before it: those run contract_length_years from completion.
    contract_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The PAPERWORK checklist the clubs complete themselves (migration 0077).
    # The medical is the fourth step and lives in MedicalCheck.
    agreement_signed_by_buyer_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agreement_signed_by_seller_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    registration_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # TRA-59: agent commission (set during AGENT_NEGOTIATION; mirrors AgentNegotiation fields for quick read)
    agent_commission_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    agent_commission_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    commission_payer: Mapped[CommissionPayer | None] = mapped_column(
        SAEnum("BUYER", "SELLER", "PLAYER", name="commissionpayer"), nullable=True
    )
    commission_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agent_profiles.id", ondelete="SET NULL"), nullable=True
    )

    @property
    def buyer_commission(self) -> Decimal:
        """The agent's commission the buying club pays: held in its transfer
        budget from the end of AGENT_NEGOTIATION until the deal completes
        (spent) or collapses (released), like the signing bonus."""
        return commission_from_buyer(self.agent_commission_amount, self.commission_payer)

    @property
    def blocks_offers(self) -> bool:
        """Whether this deal stops new offers, listings and approaches for the
        player. Free-agent and pre-contract talks don't until he agrees terms
        (TX-13); deals/service.blocking_deal_for_player is the same rule in SQL."""
        if self.status not in (DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION):
            return False
        return (
            self.deal_type not in (DealType.FREE_TRANSFER, DealType.PRE_CONTRACT)
            or self.status == DealStatus.PENDING_COMPLETION
            or self.stage in (DealStage.PAPERWORK, DealStage.CONFIRMED)
        )

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # A test transfer (e.g. made while trying TransferEx, before demo mode):
    # left out of valuations, comparable transfers and Recent Transfers.
    # Staff mark it, with a reason (Admin → Deals). It changes nothing else.
    is_test: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # TX-17: a confirmed transfer is cancelled only by both clubs. One asks,
    # with a reason; the other agrees (the deal collapses) or declines.
    cancellation_requested_by_club_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="SET NULL"), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cancellation_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Item 5: set once the deal reaches CONFIRMED (status flips to
    # PENDING_COMPLETION) — gives staff an SLA window to actually execute it.
    sla_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the deal collapses if it hasn't completed: the buying club's
    # window close (product ADR 0014, migration 0118). Null for deals that
    # don't wait for a window (free agents, pre-contracts) or with no windows.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    expiry_warned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    sale: Mapped["app.sales.models.Sale | None"] = relationship(  # type: ignore[name-defined]
        "Sale", foreign_keys=[sale_id]
    )
    offer: Mapped["app.offers.models.Offer | None"] = relationship(  # type: ignore[name-defined]
        "Offer", foreign_keys=[offer_id]
    )
    buyer_club: Mapped["app.clubs.models.Club"] = relationship(  # type: ignore[name-defined]
        "Club", foreign_keys=[buyer_club_id]
    )
    seller_club: Mapped["app.clubs.models.Club | None"] = relationship(  # type: ignore[name-defined]
        "Club", foreign_keys=[seller_club_id]
    )
    player: Mapped["app.players.models.Player"] = relationship(  # type: ignore[name-defined]
        "Player", foreign_keys=[player_id]
    )
    deal_notes: Mapped[list["DealNote"]] = relationship(
        "DealNote", back_populates="deal", cascade="all, delete-orphan", order_by="DealNote.created_at"
    )
    clauses: Mapped[list["DealClause"]] = relationship(
        "DealClause", back_populates="deal", cascade="all, delete-orphan"
    )
    instalments: Mapped[list["DealInstalment"]] = relationship(
        "DealInstalment", back_populates="deal", cascade="all, delete-orphan",
        order_by="DealInstalment.due_date",
    )
    personal_terms: Mapped["PersonalTerms | None"] = relationship(
        "PersonalTerms", back_populates="deal", uselist=False, cascade="all, delete-orphan"
    )
    medical_check: Mapped["MedicalCheck | None"] = relationship(
        "MedicalCheck", back_populates="deal", uselist=False, cascade="all, delete-orphan"
    )
    # Read-only, for whose move it is (service.compute_deal_whose_move): the
    # agent's commission negotiation, and whether the player has an account.
    agent_negotiation: Mapped["app.agents.models.AgentNegotiation | None"] = relationship(  # type: ignore[name-defined]
        "AgentNegotiation", uselist=False, viewonly=True,
    )
    player_profile: Mapped["app.auth.models.PlayerProfile | None"] = relationship(  # type: ignore[name-defined]
        "PlayerProfile", uselist=False, viewonly=True,
        primaryjoin="Deal.player_id == foreign(PlayerProfile.player_id)",
    )

    @property
    def is_auction_deal(self) -> bool:
        from app.sales.models import SaleType
        return self.sale_id is not None and (
            self.sale is not None and self.sale.sale_type == SaleType.AUCTION
        )


class DealNote(Base):
    __tablename__ = "deal_notes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_club_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="SET NULL"), nullable=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    deal: Mapped["Deal"] = relationship("Deal", back_populates="deal_notes")
    author_club: Mapped["app.clubs.models.Club | None"] = relationship(  # type: ignore[name-defined]
        "Club", foreign_keys=[author_club_id]
    )


class DealClause(Base):
    __tablename__ = "deal_clauses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clause_type: Mapped[ClauseType] = mapped_column(
        SAEnum(ClauseType, name="clausetype"), nullable=False
    )
    trigger_description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    cap: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    status: Mapped[ClauseStatus] = mapped_column(
        SAEnum(ClauseStatus, name="clausestatus"),
        nullable=False,
        default=ClauseStatus.PENDING,
        server_default="PENDING",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    deal: Mapped["Deal"] = relationship("Deal", back_populates="clauses")


class DealInstalment(Base):
    __tablename__ = "deal_instalments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    deal: Mapped["Deal"] = relationship("Deal", back_populates="instalments")


class MedicalStatus(str, enum.Enum):
    PENDING = "PENDING"
    PASSED  = "PASSED"
    FAILED  = "FAILED"


class MedicalCheck(Base):
    """Medical check stub (TRA-61). A missing record is treated as not-yet-requested,
    which does NOT block PAPERWORK → CONFIRMED. A FAILED record does block it.
    """
    __tablename__ = "medical_checks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    status: Mapped[MedicalStatus] = mapped_column(
        SAEnum(MedicalStatus, name="medicalstatus"),
        nullable=False,
        default=MedicalStatus.PENDING,
        server_default="PENDING",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    deal: Mapped["Deal"] = relationship("Deal", back_populates="medical_check")


class PersonalTerms(Base):
    """Player personal terms proposed during PERSONAL_TERMS stage (TRA-60).

    The single point where wage/signing bonus/contract length are captured and
    consented to — not duplicated at AGENT_NEGOTIATION. player_consent must
    reach AGREED before the deal can advance to PAPERWORK; DECLINED collapses
    the deal. The mandated agent may set it on the player's behalf only when
    the player has no account of their own (mirrors the AGENT_NEGOTIATION
    club-response proxy rule) — otherwise the player must consent themselves.
    """
    __tablename__ = "personal_terms"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    # The agent who drafted these terms (FK to agent_profiles; nullable if no agent involved)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agent_profiles.id", ondelete="SET NULL"), nullable=True
    )
    wage_weekly: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    signing_bonus: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    # What was asked for when terms were a number of years. contract_end_date
    # is the term agreed; null only on terms from before it (migration 0134).
    length_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    player_consent: Mapped[AgreementStatus] = mapped_column(
        SAEnum("PENDING", "AGREED", "DECLINED", name="agreementstatus"),
        nullable=False,
        server_default="PENDING",
    )
    agreed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the buying club records the answer for a player with no account or
    # agent (ADR 0006), the signed terms it attached from the deal room.
    # Cleared whenever the terms change, with the consent itself.
    consent_evidence_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deal_attachments.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Whose terms are on the table: "BUYER" (the buying club's offer) or
    # "PLAYER" (the player's side: the player or his agent). The other side
    # answers; player_consent AGREED means both sides agreed. Null on rows from
    # before counters (2026-11-14): read as "BUYER", the player side answering.
    proposed_by: Mapped[str | None] = mapped_column(String(10), nullable=True)

    deal: Mapped["Deal"] = relationship("Deal", back_populates="personal_terms")


class TermProposal(Base):
    """One round of a negotiation on a deal: the agent's commission
    ("COMMISSION") or the player's personal terms ("PERSONAL_TERMS"), proposed
    or countered by one side ("AGENT", "BUYER" or "PLAYER"). The latest round
    is what's on the table; the rest is the history both sides see."""
    __tablename__ = "term_proposals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    # COMMISSION: commission_pct, commission_amount, commission_payer, additional_conditions.
    # PERSONAL_TERMS: wage_weekly, signing_bonus, contract_end_date, length_years. Money and dates as strings.
    terms: Mapped[dict] = mapped_column(JSON, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    # Set here, to the microsecond, so rounds made in the same second keep their order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
