export type ClubRole = "SELLER" | "BUYER" | "BOTH" | "ADMIN";

export type PlayerPosition = "GK" | "DEF" | "MID" | "FWD";
export type PlayerVisibility = "PUBLIC" | "CLUBS_ONLY" | "PRIVATE";
// EXTERNAL = under contract to a real-world club that isn't on TransferEx
// (ADR 0003). Not signable; never presented as an available player.
export type PlayerStatus = "CONTRACTED" | "EXTERNAL" | "FREE_AGENT";

/** AUCTION is retired (product ADR 0011): no new auctions, but past listings
 *  and the deals they produced still carry it. */
export type SaleType = "AUCTION" | "OPEN_TO_OFFERS" | "FIXED_PRICE";
/** What a listing's club will consider — separate from SaleType, which is how
 *  offers arrive. */
export type ListingAvailability = "TRANSFER" | "LOAN" | "EITHER";
/** What clubs bidding for a listed player learn about the other offers. */
export type BidderVisibility = "NOTHING" | "INTEREST" | "RANKING";
export type SaleStatus = "OPEN" | "CLOSED" | "WITHDRAWN" | "EXPIRED";

export type OfferStatus =
  | "DRAFT"
  | "SENT"
  | "COUNTERED"
  | "ACCEPTED"
  | "REJECTED"
  | "WITHDRAWN"
  | "EXPIRED";

export type OfferEventType =
  | "CREATED"
  | "SENT"
  | "COUNTERED"
  | "IMPROVED"
  | "ACCEPTED"
  | "REJECTED"
  | "WITHDRAWN"
  | "EXPIRED"
  | "MESSAGE"
  | "COUNTER_RETRACTED";

export type DealStatus =
  | "IN_PROGRESS"
  | "PENDING_COMPLETION"
  | "COMPLETED"
  | "COLLAPSED";

export type DealStage =
  | "AGREEMENT"
  | "AGENT_NEGOTIATION"
  | "PERSONAL_TERMS"
  | "PAPERWORK"
  | "CONFIRMED"
  | "COMPLETED";

// Mirrors backend `DealType` (app/deals/models.py). FREE_TRANSFER and
// PRE_CONTRACT are never offered — they are created by the free-agent and
// pre-contract signing paths (players/service.py) — but they reach the client
// on any deal response, so the union has to carry them.
export type DealType = "PERMANENT" | "LOAN" | "FREE_TRANSFER" | "PRE_CONTRACT";
export type ClauseType = "APPEARANCES" | "GOALS" | "PROMOTION" | "RESALE" | "OTHER";
export type ClauseStatus = "PENDING" | "TRIGGERED" | "PAID";
export type MedicalStatus = "PENDING" | "PASSED" | "FAILED";
export type AgreementStatus = "PENDING" | "AGREED" | "DECLINED";
export type NegotiationStatus = "IN_PROGRESS" | "TERMS_AGREED" | "COLLAPSED";
export type CommissionPayer = "BUYER" | "SELLER" | "PLAYER";

export type NotificationType =
  | "OUTBID"
  | "OFFER_RECEIVED"
  | "OFFER_ACCEPTED"
  | "OFFER_REJECTED"
  | "OFFER_COUNTERED"
  | "OFFER_WITHDRAWN"
  | "OFFER_EXPIRING"
  | "OFFER_COMPETITION"
  | "OFFER_MESSAGE"
  | "AUCTION_BID_RECEIVED"
  | "AUCTION_ENDING"
  | "AUCTION_BID_ACCEPTED"
  | "DEAL_COMPLETED"
  | "DEAL_COLLAPSED"
  | "DEAL_EXPIRING"
  | "DEAL_SELL_ON"
  | "DEAL_AGENT_INVITED"
  | "DEAL_PERSONAL_TERMS_SENT"
  | "PLAYER_AVAILABLE"
  | "VERIFICATION_APPROVED"
  | "VERIFICATION_REJECTED"
  | "REPRESENTATION_STARTED"
  | "REPRESENTATION_REVOKED"
  | "PERSONAL_TERMS_DECISION"
  | "INSTALMENT_DUE"
  | "DEAL_CLAUSE_TRIGGERED"
  | "NEGOTIATION_MESSAGE"
  | "CLIENT_ALERT"
  | "STAFF_INVITATION"
  | "APPROVAL_REQUESTED"
  | "LOAN_STARTED"
  | "LOAN_ENDING_SOON"
  | "LOAN_ENDED"
  | "LOAN_RECALLED"
  | "LOAN_CONVERTED"
  // Preference only — switches the daily "waiting on you" email.
  | "DAILY_DIGEST"
  | "DEAL_PAPERWORK"
  | "ENQUIRY_RECEIVED"
  | "ENQUIRY_REPLIED"
  | "LITE_QUESTION"
  | "APPROVAL_DECIDED"
  | "REGISTRATION_UPDATED"
  | "DEADLINE_DAY"
  | "REAL_WORLD_MOVES"
  | "MOVE_REMINDER"
  | "MOVE_ESCALATED"
  | "MOVE_STALLED"
  | "HELD_ACTION_FAILED"
  | "PRE_CONTRACT_NOTICE"
  | "DEAL_CANCELLATION_REQUESTED";

// TRA-151 — club roles & capabilities (server matrix is the only truth; the
// UI only ever consumes the capability list from GET /clubs/me/membership)
export type StaffRole = "SPORTING_DIRECTOR" | "MANAGER" | "FINANCE" | "SCOUT" | "READONLY";
export type ClubMemberRole = "OWNER" | StaffRole;
export type ClubCapability =
  | "SCOUTING_WRITE"
  | "MARKET_WRITE"
  | "DEAL_WRITE"
  | "FINANCE_WRITE"
  | "CLUB_ADMIN"
  | "TEAM_MANAGE"
  | "APPROVE_ACTIONS";

// Phase 5 — spending-authority approvals
export type ApprovalActionType =
  | "PLACE_BID"
  | "CREATE_OFFER"
  | "COUNTER_OFFER"
  | "IMPROVE_OFFER"
  | "ACCEPT_OFFER"
  | "ACCEPT_BID"
  | "EXERCISE_OPTION"
  | "TRIGGER_RELEASE_CLAUSE";
export type ApprovalStatus =
  | "PENDING"
  | "APPROVED_EXECUTED"
  | "APPROVED_FAILED"
  | "REJECTED"
  | "EXPIRED"
  | "CANCELLED";

export type ValuationSource = "ETV" | "TRANSFERMARKT" | "MANUAL";
export type WageSource = "CAPOLOGY" | "ESTIMATED" | "MANUAL";

// TRA-91/92 — fair-value model signal
export type ValuationConfidence = "HIGH" | "MEDIUM" | "LOW";
export type ValuationBand = "WELL_BELOW" | "BELOW" | "IN_LINE" | "ABOVE" | "WELL_ABOVE";

export type InterestLevel = "WATCHING" | "INTERESTED" | "PRIORITY";
export type InterestStage = "SCOUTED" | "CONTACTED" | "NEGOTIATING" | "DROPPED";
