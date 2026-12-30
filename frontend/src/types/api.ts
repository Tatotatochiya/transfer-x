import type {
  AgreementStatus,
  ApprovalActionType,
  ApprovalStatus,
  ClauseStatus,
  ClauseType,
  ClubCapability,
  ClubMemberRole,
  ClubRole,
  CommissionPayer,
  DealStage,
  DealStatus,
  DealType,
  InterestLevel,
  InterestStage,
  MedicalStatus,
  NegotiationStatus,
  NotificationType,
  OfferEventType,
  OfferStatus,
  PlayerPosition,
  PlayerStatus,
  PlayerVisibility,
  SaleStatus,
  SaleType,
  StaffRole,
  ValuationBand,
  ValuationConfidence,
  ValuationSource,
  WageSource,
  BidderVisibility,
  ListingAvailability,
} from "./enums";

// ── Shared ────────────────────────────────────────────────────────────────────

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export type UserType = "CLUB" | "AGENT" | "PLAYER" | "STAFF" | "ADMIN";

export interface User {
  id: string;
  email: string;
  is_active: boolean;
  is_superuser: boolean;
  user_type: UserType;
  created_at: string;
  first_name?: string | null;
  last_name?: string | null;
  full_name?: string | null;
  /** Owner or staff of a club. TransferEx staff accounts have none. */
  has_club?: boolean;
  /** Set in a read-only "view as this club" session: the staff member looking. */
  viewed_by?: string | null;
  /** Demo mode: whether this person may start a demo. */
  can_demo?: boolean;
  /** Demo mode, in a "play as this house club" tab: the tester playing it. */
  demo_played_by?: string | null;
  /** Two-factor sign-in (TX-05): on; asked for by this person's role; from when it's required; required now. */
  two_factor_enabled?: boolean;
  two_factor_needed?: boolean;
  two_factor_required_from?: string | null;
  two_factor_required?: boolean;
}

/** A demo run (backend app/demo): what reset would put back. */
export interface DemoRun {
  id: string;
  status: "ACTIVE" | "RESET" | "KEPT";
  started_at: string;
  resets_on: string | null;
  changes: number;
  /** How fast house clubs answer: on the next tick, after a few minutes, or only when the tester says. */
  speed?: "instant" | "realistic" | "manual";
  /** Whether another house club bids against you: never, sometimes (about one offer in three) or always. */
  rivals?: "never" | "sometimes" | "always";
  report: { undone?: number; kept?: number; skipped?: { table: string; pk: Record<string, unknown>; why: string }[] } | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

/** /auth/login: tokens, or (two-factor on) a challenge for /auth/login/2fa. */
export interface LoginResponse {
  access_token?: string;
  refresh_token?: string;
  token_type?: string;
  two_factor_challenge?: string;
}

export interface AgentProfileResponse {
  id: string;
  user_id: string;
  display_name: string;
  agency_name: string;
  licence_no: string | null;
  country: string;
  verified: boolean;
  created_at: string;
}

export interface RepresentedPlayerItem {
  mandate_id: string;
  player_id: string;
  player_name: string;
  player_position: string | null;
  exclusive: boolean;
  start_date: string | null;
  end_date: string | null;
  status: "PENDING" | "ACTIVE" | "EXPIRED" | "REVOKED";
  client_status: ClientStatus;
}

export interface MandateResponse {
  id: string;
  agent_id: string;
  player_id: string;
  start_date: string | null;
  end_date: string | null;
  exclusive: boolean;
  territory: string | null;
  status: "PENDING" | "ACTIVE" | "EXPIRED" | "REVOKED";
  created_at: string;
}

/** A mandate on a player's page: who holds it, and whether it's yours. */
export interface PlayerRepresentation extends MandateResponse {
  agent_name: string;
  agency_name: string;
  is_mine: boolean;
}

export type ClientStatus =
  | "ACTIVE"
  | "SEEKING_MOVE"
  | "LOAN_AVAILABLE"
  | "CONTRACT_EXTENSION"
  | "UNAVAILABLE";

export interface MandateDetailResponse extends MandateResponse {
  client_status: ClientStatus;
  agent_notes: string | null;
  preferred_destinations: string | null;
  asking_price: number | null;
  asking_wage: number | null;
  player_name: string;
  player_position: string | null;
  player_nationality: string | null;
  player_age: number | null;
  player_club_name: string | null;
  contract_expiry: string | null;
  // TRA-134: alert preferences
  alert_contract_expiry_enabled: boolean;
  alert_contract_expiry_months: number;
  alert_valuation_change_enabled: boolean;
  alert_valuation_change_pct: number;
  alert_club_interest_enabled: boolean;
}

export interface UpdateMandateRequest {
  client_status?: ClientStatus;
  agent_notes?: string | null;
  preferred_destinations?: string | null;
  asking_price?: number | null;
  asking_wage?: number | null;
  start_date?: string | null;
  end_date?: string | null;
  territory?: string | null;
  exclusive?: boolean;
  alert_contract_expiry_enabled?: boolean;
  alert_contract_expiry_months?: number;
  alert_valuation_change_enabled?: boolean;
  alert_valuation_change_pct?: number;
  alert_club_interest_enabled?: boolean;
}

// ── TRA-134: client-roster alerts ─────────────────────────────────────────────

export type AlertType = "CONTRACT_EXPIRY" | "VALUATION_CHANGE" | "CLUB_INTEREST";
export type AlertSeverity = "RED" | "AMBER" | "GREEN";

export interface ClientAlert {
  id: string;
  mandate_id: string;
  agent_id: string;
  player_id: string;
  alert_type: AlertType;
  severity: AlertSeverity;
  message: string;
  context: Record<string, unknown>;
  is_read: boolean;
  created_at: string;
  player_name: string | null;
  /** The agent's home only. Money as strings. */
  player_position?: string | null;
  player_photo_url?: string | null;
  contract_expiry?: string | null;
  value?: string | null;
}

// ── Roster import ─────────────────────────────────────────────────────────────

export interface MatchCandidate {
  player_id: string;
  player_name: string;
  player_position: string | null;
  player_club: string | null;
}

export interface RosterPreviewRow {
  row_index: number;
  name: string;
  dob: string | null;
  nationality: string | null;
  position: string | null;
  current_club: string | null;
  contract_expiry: string | null;
  match_status: "matched" | "ambiguous" | "no_match";
  match_candidates: MatchCandidate[];
}

export interface RosterPreviewResponse {
  rows: RosterPreviewRow[];
}

export interface ImportRow {
  action: "create" | "link" | "skip";
  player_id?: string;
  name?: string;
  dob?: string;
  nationality?: string;
  position?: string;
  current_club?: string;
}

export interface RosterImportRequest {
  rows: ImportRow[];
  exclusive: boolean;
  start_date: string | null;
  end_date: string | null;
  territory: string | null;
}

export interface RosterImportResult {
  created: number;
  linked: number;
  skipped: number;
  errors: string[];
  mandate_ids: string[];
}

// ── Clubs ─────────────────────────────────────────────────────────────────────

export interface ClubFinance {
  transfer_budget_total: number;
  wage_budget_total_weekly: number;
  transfer_reserved: number;
  wage_reserved_weekly: number;
  transfer_committed: number;
  transfer_spent: number;
  wage_committed_weekly: number;
  transfer_remaining: number;
  wage_remaining_weekly: number;
  approval_threshold: number | null;
  updated_at: string;
}

export interface CommitmentItem {
  kind: "offer" | "deal";
  id: string;
  player_name: string | null;
  transfer_amount: number | string;
  wage_weekly_amount: number | string | null;
  status: "reserved" | "committed";
  releases_when: string;
  link: string;
}

export interface CommitmentsResponse {
  items: CommitmentItem[];
  total_transfer_reserved: number | string;
  total_wage_reserved_weekly: number | string;
  total_transfer_committed: number | string;
  total_wage_committed_weekly: number | string;
}

export interface Club {
  id: string;
  name: string;
  country: string | null;
  city: string | null;
  league_name: string | null;
  crest_url: string | null;
  /** The club's own colours, '#RRGGBB' (its own view only): the Dashboard band and the sidebar crest ring. */
  brand_primary?: string | null;
  brand_secondary?: string | null;
  /** False when the club isn't taking part in transfers this season. */
  playable?: boolean;
  /** Its division (lib/divisions.ts): premier_league … league_two, else "other". */
  division?: string;
  role: ClubRole;
  verified: boolean;
  created_at: string;
  finance: ClubFinance | null;
  my_role?: string; // OWNER | MANAGER | READONLY — only present on /clubs/me
}

export interface ClubPublic {
  id: string;
  name: string;
  country: string | null;
  city: string | null;
  league_name: string | null;
  crest_url: string | null;
  role: ClubRole;
  verified: boolean;
  created_at: string;
}

// ── Club membership & team management (TRA-151 / TRA-86) ────────────────────

export interface ClubMembership {
  club: ClubPublic;
  role: ClubMemberRole;
  capabilities: ClubCapability[];
}

export interface ClubStaffMember {
  id: string;
  user_id: string;
  email: string;
  name?: string | null;
  /** Lite's "Ask {name}" goes to this person (L7). */
  is_lite_contact?: boolean;
  role: StaffRole;
  created_at: string;
}

export interface ClubStaffInvitation {
  id: string;
  email: string;
  role: StaffRole;
  created_at: string;
  expires_at: string;
}

export interface TeamResponse {
  staff: ClubStaffMember[];
  invitations: ClubStaffInvitation[];
}

export interface StaffInviteResponse {
  invitation: ClubStaffInvitation;
  accept_url: string;
}

export interface InvitationPreview {
  club_name: string;
  club_crest_url: string | null;
  role: StaffRole;
  email: string;
  expires_at: string;
}

// ── Spending-authority approvals (Phase 5) ───────────────────────────────────

export interface PendingApproval {
  id: string;
  club_id: string;
  action_type: ApprovalActionType;
  amount: number;
  requested_by_user_id: string;
  requested_by_email: string | null;
  requested_by_name?: string | null;
  status: ApprovalStatus;
  decided_by_user_id: string | null;
  decided_at: string | null;
  failure_reason: string | null;
  created_at: string;
  expires_at: string;
  summary: string | null;
  /** The approval's player (every row); budget_after on pending outgoing spends. */
  player_id?: string | null;
  player_name?: string | null;
  player_photo_url?: string | null;
  budget_after?: number | string | null;
}

export interface ApprovalPolicy {
  approval_threshold: number | null;
}

/** The 202 body returned when a money action was captured for approval. */
export interface PendingApprovalCaptured {
  status: "PENDING_APPROVAL";
  approval_id: string;
}

// ── World teams ───────────────────────────────────────────────────────────────

export interface WorldTeam {
  id: string;
  vendor: string;
  vendor_id: string;
  name: string;
  country: string | null;
  league_name: string | null;
  crest_url: string | null;
  season: string | null;
  created_at: string;
  club_id?: string | null;
}

export interface WorldTeamMinimal {
  id: string;
  vendor_id: string;
  name: string;
  crest_url: string | null;
  country: string | null;
  league_name: string | null;
}

// ── Players ───────────────────────────────────────────────────────────────────

export interface ClubMinimal {
  id: string;
  name: string;
  crest_url: string | null;
}

export interface Contract {
  id: string;
  club_id: string;
  start_date: string | null;
  end_date: string | null;
  wage_weekly: number | null;
  release_clause: number | null;
  club_valuation: number | null;
  is_active: boolean;
  notes: string | null;
  created_at: string;
}

export interface Player {
  id: string;
  name: string;
  firstname: string | null;
  lastname: string | null;
  age: number | null;
  nationality: string | null;
  position: PlayerPosition | null;
  status: PlayerStatus;
  visibility: PlayerVisibility;
  open_to_offers: boolean;
  photo_url: string | null;
  team_name: string | null;
  current_club: ClubMinimal | null;
  world_team: WorldTeamMinimal | null;
  height: string | null;
  weight: string | null;
  birth_date: string | null;
  birth_place: string | null;
  birth_country: string | null;
  created_at: string;
  updated_at: string;
  // TRA-66/73 enrichment (optional — only present when data has been populated)
  market_value?: number | null;
  market_value_currency?: string | null;
  valuation_low?: number | null;
  valuation_high?: number | null;
  valuation_source?: ValuationSource | null;
  valuation_as_of?: string | null;
  contract_expiry?: string | null;
  wage_weekly?: number | null;
  wage_currency?: string | null;
  wage_source?: WageSource | null;
  wage_verified?: boolean;
  // GET /players/market and /players/market/{id}, for a signed-in viewer the listing doesn't shut out: what it says.
  asking_price?: number | null;
  listed_for?: "TRANSFER" | "LOAN" | "EITHER" | null;
}

export interface ActiveDealStub {
  id: string;
  // Any deal status. The player endpoint returns an open deal (IN_PROGRESS,
  // or PENDING_COMPLETION once confirmed) or a recent COMPLETED one; the offer
  // embed deliberately includes COLLAPSED — that is the whole point of it.
  status: DealStatus;
  stage: string | null;
  buyer_club: ClubMinimal | null;
  seller_club: ClubMinimal | null;
  agreed_fee: number | null;
  // The clubs agreed to keep the fee undisclosed (D1): agreed_fee is null
  // for everyone but them and staff.
  fee_undisclosed?: boolean;
  completed_at: string | null;
  // False for free-agent or pre-contract talks he hasn't agreed: new offers
  // and listings carry on (lib/openDeal.blocksOffers).
  blocks_offers?: boolean;
}

export interface ActiveLoanStub {
  id: string;
  end_date: string;
  parent_club: { id: string; name: string } | null;
  loanee_club: { id: string; name: string } | null;
  parent_world_team?: { id: string; name: string } | null;
  loanee_world_team?: { id: string; name: string } | null;
}

export interface PlayerDetail extends Player {
  active_contract: Contract | null;
  active_deal: ActiveDealStub | null;
  // During a loan `current_club` is the loanee. `active_loan.parent_club`
  // is who actually owns him, and who an approach must be addressed to.
  active_loan: ActiveLoanStub | null;
  is_verified_player: boolean;
  on_platform_club_id?: string | null;
}

// ── Sales ─────────────────────────────────────────────────────────────────────

export interface PlayerSummary {
  id: string;
  name: string;
  position: string | null;
  photo_url?: string | null;
}

export interface SellerClubSummary {
  id: string;
  name: string;
}

export interface Sale {
  cancelled_by_staff?: boolean;
  staff_cancel_reason?: string | null;
  id: string;
  player_id: string;
  seller_club_id: string;
  sale_type: SaleType;
  availability: ListingAvailability;
  asking_price: number | null;
  /** The seller's private floor: null for everyone but the seller and staff (TRA-139). */
  reserve_price: number | null;
  /** "Offers by": the listing closes then. */
  deadline: string | null;
  notes: string | null;
  status: SaleStatus;
  created_at: string;
  updated_at: string;
  player: PlayerSummary | null;
  seller_club: SellerClubSummary | null;
  // TRA-91 fair-value signal — null for player-account/anonymous viewers and
  // ineligible players; divergence present on FIXED_PRICE and OPEN_TO_OFFERS
  // (D7). Auctions are retired (ADR 0011).
  fair_value_signal?: FairValueSignal | null;
  // Detail endpoint only, and only once the listing is no longer OPEN — explains
  // what resolved it. Null when nothing did (withdrawn, expired unsold).
  active_deal?: ActiveDealStub | null;
  /** Clubs and leagues that can't make an offer for him while he's listed.
   *  Detail and create only; empty for everyone but the seller and staff. */
  excluded_clubs?: { id: string; name: string }[];
  /** What bidders learn about the other offers. Null for everyone but the seller and staff. */
  bidder_visibility?: BidderVisibility | null;
  excluded_leagues?: string[];
}

// ── Fair-value signal (TRA-91/92) ─────────────────────────────────────────────

export interface ValuationBreakdownEntry {
  label: string;
  value: string;
  norm: number;
  weight: number;
  contribution: number;
}

/** One step of the market-v3 value build-up (anchor → … → last fee anchor → fair value). */
export interface ValuationDriver {
  key: string;
  label: string;
  detail: string;
  factor: number | null;
  value_after: number;
}

export interface ValuationDivergence {
  reference_price: number;
  pct: number;
  band: ValuationBand;
}

/** A player's last permanent transfer with a known fee: API-Football's, a TransferEx deal, or a staff-entered one. */
export interface LastTransfer {
  fee_gbp: number;
  /** As reported, e.g. "€ 116.6M"; null for a TransferEx deal. */
  fee_display: string | null;
  date: string;
  from: string | null;
  to: string | null;
  source: "API-Football" | "TransferEx" | "Staff-entered";
  /** "PERMANENT" | "RELEASE_CLAUSE". Null on figures that predate the field. */
  basis?: string | null;
}

/** market-v3: how the player's own last fee moved the model, or why it didn't. */
export interface FeeAnchorInfo {
  applied: boolean;
  factor: number;
  weight: number;
  anchor_value: number | null;
  fee_today: number | null;
  reason: string;
}

export interface FairValueSignal {
  player_id: string;
  fair_value: number;
  fair_value_low: number;
  fair_value_high: number;
  currency: string;
  performance_score: number;
  confidence: ValuationConfidence;
  model_version: string;
  league_tier: number;
  age_factor: number;
  age: number | null;
  minutes: number | null;
  as_of: string;
  breakdown: ValuationBreakdownEntry[];
  /** What a club last paid for him, beside the model's value. */
  last_transfer?: LastTransfer | null;
  /** market-v3: the last-fee anchor step, applied or explained. Null on earlier rows. */
  fee_anchor?: FeeAnchorInfo | null;
  /** A low value with under a year on his contract: more likely to move on a free than for a fee. */
  free_transfer_likely?: boolean;
  /** market-v3 (and market-v2); empty on boxscore-v1 valuations. */
  drivers?: ValuationDriver[];
  comparables_used?: number | null;
  divergence: ValuationDivergence | null;
}

export interface DealStub {
  id: string;
  sale_id: string | null;
  bid_id: string | null;
  buyer_club_id: string;
  seller_club_id: string;
  player_id: string;
  agreed_fee: number;
  agreed_wage_weekly: number | null;
  status: string;
  stage: string;
  created_at: string;
  updated_at: string;
}

// ── Offers ────────────────────────────────────────────────────────────────────

export interface ClubSummary {
  id: string;
  name: string;
  crest_url: string | null;
}

export interface OfferMessage {
  id: string;
  offer_id: string;
  sender_club_id: string | null;
  body: string;
  created_at: string;
  sender_club: ClubSummary | null;
}

export interface OfferEvent {
  id: string;
  offer_id: string;
  event_type: OfferEventType;
  actor_club_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface PaperworkStep {
  key: "agreement_buyer" | "agreement_seller" | "medical" | "registration";
  owner: "buyer" | "seller";
  label: string;
  done: boolean;
}

export interface OfferInstalment {
  due_date: string;
  amount: number | string;
}

export interface OfferClause {
  clause_type: ClauseType;
  trigger_description: string;
  amount: number | string;
  cap: number | string | null;
}

export interface Offer {
  id: string;
  player_id: string;
  sale_id: string | null;
  /** Null when the buying club is anonymous and hasn't been revealed to you —
   *  the id is withheld along with the name, since it resolves via /clubs/{id}. */
  from_club_id: string | null;
  to_club_id: string | null;
  last_actor_club_id: string | null;
  fee_amount: number | null;
  wage_weekly: number | null;
  contract_years: number | null;
  contract_end_date: string | null;
  add_ons: Record<string, unknown>;
  /** Fixed when the offer is made and not counterable. A loan's money is
   *  `loan_fee`, never `fee_amount` — read them through lib/offerTerms. */
  deal_type: "PERMANENT" | "LOAN";
  loan_start: string | null;
  loan_end: string | null;
  loan_fee: number | null;
  /** A fraction, 0–1, of the player's wage the borrowing club pays. Null
   *  means all of it. */
  wage_split_pct: number | null;
  option_to_buy: number | null;
  obligation_to_buy: boolean;
  /** What an obligation depends on ("if promoted"). Free text, agreed here and
   *  carried onto the deal. */
  obligation_conditions: string | null;
  recall_allowed: boolean;
  /** Deal structure, agreed on the offer and copied onto the deal at
   *  acceptance. Permanent offers only. The schedule sums to the fee. */
  instalments: OfferInstalment[];
  clauses: OfferClause[];
  sell_on_pct: number | null;
  status: OfferStatus;
  expires_at: string | null;
  last_action_at: string;
  created_at: string;
  player: PlayerSummary | null;
  from_club: ClubSummary | null;
  to_club: ClubSummary | null;
  messages: OfferMessage[];
  events: OfferEvent[];
  // The deal this offer produced (list + detail endpoints). `status` above stays
  // truthful about the offer; this says what became of the transfer.
  deal?: ActiveDealStub | null;
  /** Both parties always know an offer is anonymous — only the identity is
   *  withheld, never the fact of it. */
  is_anonymous: boolean;
  /** Set only while the buyer is masked from you: the one thing you're told
   *  about them. */
  buyer_league_name: string | null;
  /** What this offer holds of your own transfer budget: the buying club only.
   *  It stays at your bid while the seller's counter waits. */
  held_from_your_budget?: number | string | null;
  /** The viewer's own club's acceptance waiting on an approver (detail endpoint only). */
  pending_approval?: { id: string; requested_by: string | null; requested_at: string; expires_at: string } | null;
}

// ── Deals ─────────────────────────────────────────────────────────────────────

export interface AuditEvent {
  id: string;
  actor_user_id: string | null;
  actor_label: string | null;
  entity_type: string;
  entity_id: string;
  action: string;
  description: string | null;
  payload_json: Record<string, unknown> | null;
  created_at: string;
}

export interface DealClause {
  id: string;
  deal_id: string;
  clause_type: ClauseType;
  trigger_description: string;
  amount: number;
  cap: number | null;
  status: ClauseStatus;
  created_at: string;
}

export interface DealInstalment {
  id: string;
  deal_id: string;
  due_date: string;
  amount: number;
  paid: boolean;
  paid_at: string | null;
}

export interface PersonalTerms {
  id: string;
  deal_id: string;
  agent_id: string | null;
  wage_weekly: number | null;
  signing_bonus: number | null;
  /** Terms from before end dates were agreed (contract_end_date null). */
  length_years: number | null;
  /** The last day of the contract, usually a 30 June. */
  contract_end_date?: string | null;
  player_consent: AgreementStatus;
  /** Whose terms these are: the buying club's, or the player side's (his agent or himself). The other side answers. */
  proposed_by: "BUYER" | "PLAYER";
  player_has_account: boolean;
  agreed_at: string | null;
  created_at: string;
  buyer_club_id: string;
  buyer_club_name: string;
  /** The signed terms the buying club attached when it recorded agreement. */
  consent_evidence_attachment_id: string | null;
}

export interface MedicalCheck {
  id: string;
  deal_id: string;
  status: MedicalStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface AgentNegotiation {
  id: string;
  deal_id: string;
  agent_id: string;
  status: NegotiationStatus;
  commission_pct: number | null;
  commission_amount: number | null;
  commission_payer: CommissionPayer | null;
  additional_conditions: string | null;
  club_agreement: AgreementStatus;
  /** Whose terms are on the table: the agent's, or the buying club's counter (ADR 0012). */
  proposed_by: "AGENT" | "BUYER";
  created_at: string;
  agreed_at: string | null;
}

/** One round of a deal's commission or personal-terms negotiation (ADR 0012). Money as strings. */
export interface TermProposal {
  id: string;
  kind: "COMMISSION" | "PERSONAL_TERMS";
  side: "AGENT" | "BUYER" | "PLAYER";
  terms: {
    commission_pct?: string | null; commission_amount?: string | null; commission_payer?: string | null;
    additional_conditions?: string | null;
    wage_weekly?: string | null; signing_bonus?: string | null; length_years?: number | null;
    contract_end_date?: string | null;
  };
  note: string | null;
  created_at: string;
}

// ── TRA-81: deal room ──────────────────────────────────────────────────────────

export interface DealTermsVersion {
  id: string;
  deal_id: string;
  version_number: number;
  terms_snapshot: Record<string, unknown>;
  changed_by_user_id: string | null;
  changed_by_label: string | null;
  created_at: string;
}

export interface TermsDiffField {
  field: string;
  old_value: unknown;
  new_value: unknown;
}

export interface TermsDiff {
  from_version: number | null;
  to_version: number | null;
  changes: TermsDiffField[];
}

export type CommentAudience = "SHARED" | "BUYER_ONLY" | "SELLER_ONLY";

export interface DealParticipant {
  user_id: string;
  label: string;
}

export interface DealAttachment {
  id: string;
  deal_id: string;
  uploaded_by_user_id: string | null;
  uploaded_by_label: string | null;
  filename: string;
  content_type: string;
  size_bytes: number;
  audience: CommentAudience;
  created_at: string;
}

/** The player's agent on a deal (invited to it, else his mandated agent). */
export interface DealAgent {
  id: string;
  display_name: string;
  agency_name: string;
}

export interface Deal {
  /** The player's agent on this deal, named on every negotiation stage. */
  agent?: DealAgent | null;
  id: string;
  sale_id: string | null;
  bid_id: string | null;
  offer_id: string | null;
  buyer_club_id: string;
  seller_club_id: string | null;
  player_id: string;
  agreed_fee: number;
  agreed_wage_weekly: number | null;
  status: DealStatus;
  stage: DealStage;
  // TRA-56
  deal_type: DealType;
  is_release_clause?: boolean;
  effective_date?: string | null;
  fee_undisclosed?: boolean;
  loan_start: string | null;
  loan_end: string | null;
  loan_fee: number | null;
  option_to_buy: number | null;
  obligation_to_buy: boolean;
  obligation_conditions: string | null;
  /** Loan only: fraction 0–1 of his wage the borrowing club pays. */
  wage_split_pct: number | null;
  /** The personal terms the player consented to, carried onto the deal when
   *  it left PERSONAL_TERMS; completion creates the contract from them. */
  signing_bonus: number | null;
  contract_length_years: number | null;
  contract_end_date?: string | null;
  /** The club-run PAPERWORK checklist, in order (migration 0077). */
  agreement_signed_by_buyer_at: string | null;
  agreement_signed_by_seller_at: string | null;
  registration_submitted_at: string | null;
  paperwork: PaperworkStep[];
  /** When a deal awaiting completion is flagged as overdue (CONFIRMED stage). */
  sla_deadline?: string | null;
  /** When the deal collapses unless it has completed: by default the buying
   *  club's window close (product ADR 0014). Null when it never does. */
  expires_at?: string | null;
  recall_allowed: boolean;
  // TRA-57
  sell_on_pct: number | null;
  clauses: DealClause[];
  // TRA-58
  instalments: DealInstalment[];
  // TRA-59
  agent_commission_pct: number | null;
  agent_commission_amount: number | null;
  commission_payer: CommissionPayer | null;
  commission_agent_id: string | null;
  // TRA-60
  /** Whose move it is for your club, from the server (compute_deal_whose_move). */
  whose_move?: "your" | "their" | "neither";
  personal_terms: PersonalTerms | null;
  // TRA-61
  medical_check: MedicalCheck | null;
  notes: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  is_auction_deal: boolean;
  buyer_club: ClubSummary | null;
  seller_club: ClubSummary | null;
  player: PlayerSummary | null;
  /** A collapsed deal: the reason given, if any, and the club that called it off (null for a staff override). */
  collapse_reason?: string | null;
  collapsed_by_club_id?: string | null;
  /** TX-17: a mutual cancellation one club asked for, waiting on the other. */
  cancellation_requested_by_club_id?: string | null;
  cancellation_reason?: string | null;
  cancellation_requested_at?: string | null;
}

export interface DealInvitationDealSummary {
  id: string;
  agreed_fee: number;
  buyer_club_name: string | null;
  seller_club_name: string | null;
  player_name: string | null;
  player_id?: string | null;
  buyer_club_id?: string | null;
  seller_club_id?: string | null;
  buyer_club_crest?: string | null;
  seller_club_crest?: string | null;
}

export interface AgentDealInvitation {
  id: string;
  deal_id: string;
  status: "PENDING" | "ACCEPTED" | "DECLINED";
  created_at: string;
  deal: DealInvitationDealSummary | null;
}

// ── Agent pipeline (TRA-130) ──────────────────────────────────────────────────

export interface PipelineDealItem {
  deal_id: string;
  player_id: string;
  player_name: string;
  player_photo_url: string | null;
  buyer_club_name: string | null;
  seller_club_name: string | null;
  buyer_club_id?: string | null;
  seller_club_id?: string | null;
  buyer_club_crest?: string | null;
  seller_club_crest?: string | null;
  stage: string;
  deal_status: string;
  agreed_fee: number | null;
  commission_amount: number | null;
  commission_pct: number | null;
  action_required: boolean;
  action_description: string | null;
  has_unread_messages: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentPipelineResponse {
  deals_in_progress: number;
  deals_completed_this_window: number;
  total_commission_pipeline: number;
  items: PipelineDealItem[];
}

// ── Transfer activity ─────────────────────────────────────────────────────────

export interface TransferActivity {
  id: string;
  player: PlayerSummary | null;
  buyer_club: ClubSummary | null;
  seller_club: ClubSummary | null;
  agreed_fee: number | null;
  fee_undisclosed?: boolean;
  deal_type?: DealType;
  is_auction_deal: boolean;
  completed_at: string | null;
  created_at: string;
}

// ── Transfer window ───────────────────────────────────────────────────────────

export interface TransferWindowResponse {
  id: string;
  name: string;
  /** The country whose clubs it governs; null covers every club. */
  country: string | null;
  opens_at: string;
  closes_at: string;
  /** Where an admin read the dates, and when. */
  source_url: string | null;
  checked_on: string | null;
  is_open: boolean;
  created_at: string;
}

/** The windows of the signed-in club's country. Deals run all year; a
 *  closed window holds only completion. */
export interface TransferWindowStatus {
  enforced: boolean;
  is_open: boolean;
  country: string | null;
  current_window: TransferWindowResponse | null;
  next_window: TransferWindowResponse | null;
}

/** One country with clubs on TransferEx (admin). */
export interface WindowCoverage {
  country: string;
  own_windows: boolean;
  current_window: TransferWindowResponse | null;
  next_window: TransferWindowResponse | null;
  /** Nothing open or opening in the next six months. */
  missing: boolean;
}

export interface ShortlistHit {
  player_id: string;
  player_name: string;
  position: string | null;
  shortlist_name: string;
  sale_id: string;
  sale_type: string;
  asking_price: number | null;
  deadline: string | null;
}

export interface ExpiringContractItem {
  player_id: string;
  player_name: string;
  position: string | null;
  end_date: string;
  days_remaining: number;
}

// ── Transfer analytics ────────────────────────────────────────────────────────

export interface ClubTransferStat {
  club: ClubSummary;
  count: number;
  total_spend: number;
}

export interface PositionBreakdown {
  position: string;
  count: number;
  total_spend: number;
}

export interface OngoingStats {
  total_count: number;
  by_stage: Record<string, number>;
  total_committed_fees: number;
}

export interface CompletedStats {
  total_count: number;
  total_spend: number;
  avg_fee: number | null;
  highest_fee_deal: TransferActivity | null;
  top_transfers: TransferActivity[];
  most_active_buyer: ClubTransferStat | null;
  most_active_seller: ClubTransferStat | null;
  by_position: PositionBreakdown[];
  by_deal_type?: Record<string, number>;
  auction_count: number;
  offer_count: number;
  recent_30d_count: number;
  recent_30d_spend: number;
}

export interface TransferAnalytics {
  completed: CompletedStats;
  ongoing: OngoingStats;
}

// ── Scouting ──────────────────────────────────────────────────────────────────

export interface ShortlistItem {
  id: string;
  shortlist_id: string;
  player_id: string;
  priority: number;
  notes: string | null;
  created_at: string;
  player: {
    id: string;
    name: string;
    position: string | null;
    status: string | null;
    open_to_offers: boolean;
    team_name: string | null;
    market_value?: number | string | null;
    /** Transfermarkt values are in EUR. */
    market_value_currency?: string | null;
  } | null;
}

export interface Shortlist {
  id: string;
  club_id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  items: ShortlistItem[];
}

export interface ShortlistSummary {
  id: string;
  club_id: string;
  name: string;
  description: string | null;
  item_count: number;
  created_at: string;
  updated_at: string;
  /** Whether the player asked about (`?player_id=`) is already on it. */
  contains_player?: boolean | null;
}

export interface PlayerInterest {
  id: string;
  club_id: string;
  player_id: string;
  level: InterestLevel;
  stage: InterestStage;
  notes: string | null;
  last_touched_at: string;
  created_at: string;
  player: {
    id: string;
    name: string;
    position: string | null;
    status: string | null;
    open_to_offers: boolean;
    team_name: string | null;
  } | null;
}

export interface TargetPlayer {
  player_id: string;
  name: string;
  position: string | null;
  status: string;
  open_to_offers: boolean;
  on_shortlists: string[];
  interest_level: string | null;
  interest_stage: string | null;
}

// ── Admin ─────────────────────────────────────────────────────────────────────

export interface AdminUser {
  id: string;
  email: string;
  full_name?: string | null;
  deleted_at?: string | null;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
  user_type?: "CLUB" | "AGENT" | "PLAYER" | null;
  last_active_at?: string | null;
  /** Their club and role, agency, or player name. */
  club_name?: string | null;
  club_id?: string | null;
  role?: string | null;
  profile_label?: string | null;
  /** Two-factor sign-in is on (staff can reset it). */
  two_factor_enabled?: boolean;
}

export interface AdminClubFinance {
  transfer_budget_total: number;
  wage_budget_total_weekly: number;
  transfer_reserved: number;
  wage_reserved_weekly: number;
  transfer_committed: number;
  transfer_spent: number;
  wage_committed_weekly: number;
  transfer_remaining: number;
  wage_remaining_weekly: number;
}

export interface AdminClub {
  id: string;
  user_id: string;
  name: string;
  country: string | null;
  city: string | null;
  league_name: string | null;
  crest_url: string | null;
  role: string;
  created_at: string;
}

export interface AdminClubDetail extends AdminClub {
  finance: AdminClubFinance | null;
}

export interface AdminDeal {
  id: string;
  player: { id: string; name: string; position: string | null; photo_url?: string | null } | null;
  buyer_club: { id: string; name: string } | null;
  seller_club: { id: string; name: string } | null;
  agreed_fee: number;
  status: DealStatus;
  stage: DealStage;
  created_at: string;
  updated_at?: string | null;
  completed_at: string | null;
  /** A test transfer: left out of valuations, comparable transfers and Recent Transfers. */
  is_test?: boolean;
}

export interface AdminStats {
  total_users: number;
  total_clubs: number;
  total_players: number;
  active_sales: number;
  open_offers: number;
  active_deals: number;
  deals_by_stage: Record<string, number>;
}

export interface ActivityItem {
  event_type: string;
  message: string;
  link: string | null;
  entity_id: string | null;
  occurred_at: string;
}

export interface HealthIssue {
  severity: "critical" | "warning" | "info";
  category: string;
  message: string;
  count: number;
  details: { id: string; label: string }[];
}

export interface HealthReport {
  issues: HealthIssue[];
  checked_at: string;
  healthy: boolean;
  /** What the platform depends on, and whether each works. */
  services?: { key: string; label: string; ok: boolean; detail: string }[];
  /** Scheduled jobs: when each last ran and runs next. */
  jobs?: { id: string; label: string; every: string; last_run_at: string | null; last_ok: boolean | null; last_error: string | null; next_run_at: string | null }[];
}

export interface ClubStaffUser {
  id: string;
  email: string;
  is_active: boolean;
}

export interface ClubStaff {
  id: string;
  club_id: string;
  user_id: string;
  role: "MANAGER" | "READONLY";
  created_at: string;
  user: ClubStaffUser | null;
}

// ── Stats ─────────────────────────────────────────────────────────────────────

export interface PlayerStats {
  id: string;
  player_id: string;
  vendor: string;
  league_id: string | null;
  season: string | null;
  // Core
  goals: number;
  assists: number;
  appearances: number;
  avg_rating: number | null;
  form_score: number | null;
  minutes: number | null;
  // Team context
  team_vendor_id: string | null;
  team_name: string | null;
  // Games detail
  lineups: number | null;
  shirt_number: number | null;
  // Shots
  shots_total: number | null;
  shots_on_target: number | null;
  // Passing
  key_passes: number | null;
  pass_accuracy: number | null;
  // Defending
  tackles_total: number | null;
  interceptions: number | null;
  blocks: number | null;
  // Duels
  duels_total: number | null;
  duels_won: number | null;
  // Dribbles
  dribbles_attempts: number | null;
  dribbles_success: number | null;
  // Discipline
  yellow_cards: number | null;
  red_cards: number | null;
  fouls_committed: number | null;
  fouls_drawn: number | null;
  // Goalkeeper
  saves: number | null;
  goals_conceded: number | null;
  // Penalty
  penalty_scored: number | null;
  penalty_missed: number | null;
  penalty_won: number | null;
  penalty_committed: number | null;
  penalty_saved: number | null;
  // Cards
  cards_yellowred: number | null;
  // Substitutions
  substitutes_in: number | null;
  substitutes_out: number | null;
  substitutes_bench: number | null;
  // Additional
  passes_total: number | null;
  dribbles_past: number | null;
  position_played: string | null;
  updated_at: string;
}

export interface PlayerForm {
  id: string;
  player_id: string;
  form_score: number;
  games_considered: number;
  key_metrics: Record<string, unknown> | null;
  trend: number | null;
  last_updated: string;
}

// ── Player search views ───────────────────────────────────────────────────────

export interface PlayerSearchView {
  id: string;
  club_id: string;
  name: string;
  filters: Record<string, unknown>;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

// ── Notifications ─────────────────────────────────────────────────────────────

export interface Notification {
  id: string;
  recipient_user_id: string;
  type: NotificationType;
  message: string;
  link: string | null;
  is_read: boolean;
  related_player_id: string | null;
  related_club_id: string | null;
  created_at: string;
  /** The push wording (mobile notifications §3), deadlines already written out. */
  title?: string | null;
  body?: string | null;
  group_key?: string | null;
  deadline_at?: string | null;
  /** YOUR_MOVE, HEADS_UP or FYI. */
  tier?: "YOUR_MOVE" | "HEADS_UP" | "FYI" | null;
  /** The player and club it's about, for links and pictures (never an anonymous buyer). */
  player?: { id: string; name: string; image_url: string | null } | null;
  club?: { id: string; name: string; image_url: string | null } | null;
}

export interface UnreadCount {
  count: number;
}

// ── Club dashboard aggregate (B2) ─────────────────────────────────────────────

/** One "waiting on you" item from GET /clubs/me/dashboard. `kind` identifies
 *  which part of the app it belongs to, which is what lets the sidebar count
 *  them per section without a request per section. */
// ── Enquiries ─────────────────────────────────────────────────────────────────

/** A club in an enquiry. `id` is null (and `name` is "A {league} club") when
 *  the asking club is anonymous and you are the owning club. */
export interface EnquiryParty {
  id: string | null;
  name: string;
  /** Null when the club is masked. */
  crest_url?: string | null;
}

export interface Enquiry {
  id: string;
  player_id: string;
  player_name: string | null;
  player_photo_url?: string | null;
  status: "OPEN" | "CLOSED";
  is_anonymous: boolean;
  /** The player's own club wrote first, to ask whether the other wants him. */
  started_by_owner?: boolean;
  asking_club: EnquiryParty;
  owning_club: EnquiryParty;
  /** Which side you are on. */
  role: "asking" | "owning";
  whose_move: "your" | "their" | "neither";
  created_at: string;
  updated_at: string;
  last_message: string | null;
  messages: { id: string; body: string; created_at: string; side: "mine" | "theirs" }[];
  open_sale_id?: string | null;
  /** The offer that followed and closed it, where the conversation goes on. */
  offer_id?: string | null;
}

export interface DashboardItem {
  kind: "approval" | "deal" | "offer" | "enquiry";
  id: string;
  player_name: string | null;
  player_id?: string | null;
  player_photo_url?: string | null;
  club_name: string | null;
  amount: number | null;
  reason: string;
  link: string;
  side?: "BUYING" | "SELLING" | null;
  /** A loan's fee can't be ranked against a transfer fee. */
  is_loan?: boolean;
  /** An anonymous buyer: `club_name` is its league, not its name. */
  club_hidden?: boolean;
  /** An offer's or approval's expiry, or the day a deal collapses (often null). */
  deadline: string | null;
}

export interface DashboardResponse {
  waiting_on_you: DashboardItem[];
}

export interface NotificationPreferenceItem {
  type: string;
  enabled: boolean;
  email_enabled: boolean;
  push_enabled: boolean;
  /** FYI is never pushed (mobile notifications §2). */
  tier: "YOUR_MOVE" | "HEADS_UP" | "FYI";
}

/** A device that receives push notifications (GET /notifications/push/subscriptions). */
export interface PushDevice {
  id: string;
  platform: "IOS_HOME_SCREEN" | "ANDROID" | "DESKTOP" | "OTHER";
  label: string;
  endpoint: string;
  created_at: string;
  last_success_at: string | null;
}

export interface NotificationPreferencesResponse {
  preferences: NotificationPreferenceItem[];
}

// ── Player career ─────────────────────────────────────────────────────────────

export interface PlayerTransfer {
  transfer_date: string | null;
  transfer_type: string | null;
  team_in_vendor_id: string | null;
  team_in_name: string | null;
  team_in_crest_url: string | null;
  team_out_vendor_id: string | null;
  team_out_name: string | null;
  team_out_crest_url: string | null;
  fee_display: string | null;
}

export interface PlayerInjury {
  league_name: string | null;
  season: string | null;
  fixture_date: string | null;
  injury_type: string | null;
  reason: string | null;
  games_absent: number | null;
}

// ── Fixtures ──────────────────────────────────────────────────────────────────

export interface Fixture {
  fixture_vendor_id: number;
  league_id: number | null;
  league_name: string | null;
  round: string | null;
  home_team_vendor_id: number;
  home_team_name: string;
  home_team_crest_url: string | null;
  away_team_vendor_id: number;
  away_team_name: string;
  away_team_crest_url: string | null;
  kickoff_at: string | null;
  status_short: string;
  status_long: string | null;
  home_goals: number | null;
  away_goals: number | null;
  venue_name: string | null;
}

// ── Order book ────────────────────────────────────────────────────────────────

export interface OrderBookClubSummary {
  id: string;
  name: string;
  crest_url: string | null;
}

export interface OrderBookEntry {
  rank: number;
  kind: "offer";
  id: string;
  club: OrderBookClubSummary | null;
  /** The buying club's own bid, even while the seller's counter is waiting. */
  fee_amount: number | null;
  /** What the selling club has asked for instead, until the buyer answers. */
  asked_amount?: number | null;
  wage_weekly: number | null;
  /** Offers only; bids leave these unset. */
  deal_type?: "PERMANENT" | "LOAN" | null;
  loan_fee?: number | null;
  status: string;
  is_countered: boolean;
  is_active: boolean;
  last_action_at: string;
  /** The selling club's open entries only: when the offer runs out, and whether the seller answers next. */
  expires_at?: string | null;
  your_move?: boolean;
}

export interface OrderBookTier {
  label: string;
  count: number;
  includes_yours: boolean;
}

export interface OrderBook {
  sale_id: string;
  role: "seller" | "buyer";
  /** A buyer gets it only with a rank, so never 0 or 1 (review R-05). */
  active_count: number | null;
  // seller fields
  entries: OrderBookEntry[];
  summary: string;
  // buyer fields
  tiers: OrderBookTier[];
  /** False also means "the seller isn't saying": never read it as no rivals. */
  other_interest?: boolean;
  your_rank: number | null;
  is_leading: boolean;
  your_entry: OrderBookEntry | null;
}

// ── AI admin ──────────────────────────────────────────────────────────────────

export interface AIUsageStats {
  total_requests: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_cost_usd: number;
  by_endpoint: Record<string, { requests: number; cost_usd: number }>;
  note: string;
}

export interface PromptInfo {
  key: string;
  content: string;
  is_overridden: boolean;
  default_content: string;
}

// ── AI ────────────────────────────────────────────────────────────────────────

/** One of TransferEx's figures beside the AI's words (backend/app/ai/text.py). */
export interface KeyFigure {
  label: string;
  /** Money may be a [low, high] pair. */
  value: number | string | [number, number] | null;
  kind: "money" | "percent" | "date" | "number" | "text";
  note?: string | null;
}

/** One position in the squad, counted by TransferEx (backend/app/ai/squad.py). */
export interface SquadPosition {
  position: string;
  players: number;
  should_have_at_least: number;
  /** Null when TransferEx has no form for anyone at the club. */
  played_recently: number | null;
  average_age: number | null;
  aged_31_or_over: number;
  contracts_ending_within_12_months: number;
  average_form: number | null;
  form_against_the_same_position_at_other_clubs: "better" | "worse" | "about the same" | null;
  status: "SHORT" | "SHORT_SOON" | "FEW_PLAYING" | "AGEING" | "COVERED";
}

export interface SquadReport {
  summary: string;
  figures: KeyFigure[];
  positions: SquadPosition[];
  needs: { position: string; priority: "high" | "medium" | "low"; reason: string }[];
  contracts: { player_id: string; name: string; position: string | null; ends: string }[];
  contracts_total: number;
  cached: boolean;
}

export type FitVerdict = "FILLS_A_GAP" | "UPGRADE" | "COVER" | "NOT_NEEDED";

export interface PlayerFitResponse {
  verdict: FitVerdict;
  reason: string;
  /** At most two of each. */
  points_for: string[];
  points_against: string[];
  cached: boolean;
}

export type FeasibilityBand = "FEASIBLE" | "CHALLENGING" | "UNLIKELY" | "VERY_UNLIKELY" | "NOT_ENOUGH_INFORMATION";

export interface FeasibilityPart {
  key: "availability" | "importance" | "pull" | "rivalry" | "affordability" | "timing";
  known: boolean;
  helps: "for" | "neutral" | "against";
  reason: string;
  /** An obstacle that caps the band whatever the rest say. */
  limits: boolean;
}

/** "Can we sign him?" (backend/app/feasibility). No total: it isn't a probability. */
export interface Feasibility {
  band: FeasibilityBand;
  /** The strongest first, then what isn't known. */
  parts: FeasibilityPart[];
}

/** One line of "At a glance" on a club's page, and the players behind it (backend/app/clubs/facts.py). */
export interface ClubFact {
  key: "contracts" | "regulars" | "little_played" | "joined" | "left";
  text: string;
  note: string | null;
  players: { id: string; name: string; position: string | null; detail: string }[];
}

export interface ClubFacts {
  facts: ClubFact[];
}

export interface PlayerClubFacts {
  club_name: string;
  lines: string[];
}

export interface PlayerRecommendation {
  player_id: string;
  sale_id: string | null;
  name: string;
  position: string;
  age: number | null;
  club: string | null;
  /** Asking price, else the fee model's; 0 for a free agent. */
  price: number;
  price_basis: string | null;
  for_sale: boolean;
  form: number;
  appearances: number | null;
  goals: number | null;
  assists: number | null;
  reason: string;
}

export interface MarketRecommendationsResponse {
  recommendations: PlayerRecommendation[];
  total_candidates: number;
  budget: number | null;
  cached: boolean;
}

export interface ShortlistPlayer {
  player_id: string;
  name: string;
  position: string | null;
  age: number | null;
  price: number | null;
  form: number | null;
  verdict: FitVerdict | null;
  comparison: string;
  note: string;
}

export interface ShortlistReviewResponse {
  summary: string;
  figures: KeyFigure[];
  players: ShortlistPlayer[];
  missing_positions: string[];
  cached: boolean;
}

export interface NLParsedFilters {
  position: string | null;
  /** Every position searched, when there's more than one. */
  positions?: string[];
  min_age: number | null;
  max_age: number | null;
  min_form_score: number | null;
  nationalities: string[] | null;
  min_height_cm: number | null;
  open_to_offers: boolean | null;
  buyable?: boolean;
  min_value?: number | null;
  max_value?: number | null;
  contract_ends_within_months?: number | null;
  max_wage_weekly?: number | null;
  league?: string | null;
  interpreted_as: string;
  /** What they asked for that TransferEx can't search by: "left-footed". */
  not_searched?: string[];
}

export interface NLPlayerSearchResult {
  player_id: string;
  name: string;
  age: number | null;
  position: string | null;
  nationality: string | null;
  current_club: string | null;
  form_score: number | null;
  open_to_offers: boolean;
  /** Asking price, else the fee model; a free agent is "free agent". */
  price?: number | null;
  price_basis?: string | null;
  contract_ends?: string | null;
  wage_weekly?: number | null;
  /** Why he matched, one plain phrase per filter that applied. */
  why?: string[];
}

export interface NLSearchResponse {
  players: NLPlayerSearchResult[];
  filters: NLParsedFilters;
  total: number;
}

// TRA-132/133: Commission tracking
export type CommissionStatus = "PENDING" | "CONFIRMED" | "INVOICED" | "PAID" | "CANCELLED";

export interface AgentCommission {
  id: string;
  deal_id: string;
  agent_id: string;
  window_id: string | null;
  window_label: string | null;
  player_name?: string | null;
  buyer_club_name?: string | null;
  seller_club_name?: string | null;
  amount: number;
  pct: number | null;
  payer: CommissionPayer | null;
  status: CommissionStatus;
  created_at: string;
  confirmed_at: string | null;
  invoiced_at: string | null;
  paid_at: string | null;
}

export interface CommissionSummary {
  earned: number;
  pipeline: number;
  outstanding: number;
  total: number;
}

export interface AgentCommissionsResponse {
  summary: CommissionSummary;
  commissions: AgentCommission[];
}

// TRA-89: Verification / trust badges
export type VerificationEntityType = "CLUB" | "AGENT" | "PLAYER";
export type VerificationStatus = "PENDING" | "APPROVED" | "REJECTED";

export interface VerificationRequest {
  id: string;
  entity_type: VerificationEntityType;
  entity_id: string;
  requested_by_user_id: string | null;
  status: VerificationStatus;
  evidence_ref: string | null;
  notes: string | null;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  created_at: string;
  entity_name: string | null;
  requested_by_email: string | null;
}

// TRA-62: Audit log
export interface AuditEvent {
  id: string;
  actor_user_id: string | null;
  entity_type: string;
  entity_id: string;
  action: string;
  description: string | null;
  payload_json: Record<string, unknown> | null;
  created_at: string;
}

// ── Loans (feature_spec/loan-transfers.md) ────────────────────────────────────

export type LoanStatus = "ACTIVE" | "COMPLETED" | "RECALLED" | "CONVERTED";

export interface Loan {
  id: string;
  player_id: string;
  deal_id: string;
  parent_club_id: string;
  loanee_club_id: string;
  start_date: string;
  end_date: string;
  loan_fee: number | null;
  wage_split_pct: number | null;
  loanee_wage_share: number;
  option_to_buy: number | null;
  obligation_to_buy: boolean;
  obligation_conditions: string | null;
  recall_allowed: boolean;
  status: LoanStatus;
  ended_at: string | null;
  end_reason: string | null;
  // Non-null once the loan is being made permanent — an option was
  // exercised or an obligation crystallised, and that deal is running.
  conversion_deal_id: string | null;
  /** A conditional obligation: each club's answer to "were its conditions met?". */
  parent_obligation_answer: "MET" | "NOT_MET" | null;
  loanee_obligation_answer: "MET" | "NOT_MET" | null;
  created_at: string;
  player: { id: string; name: string; position: string | null; photo_url: string | null } | null;
  parent_club: { id: string; name: string; crest_url: string | null } | null;
  loanee_club: { id: string; name: string; crest_url: string | null } | null;
  // Which side the caller is on: "out" = we own him and he is away,
  // "in" = we borrowed him. Server-derived so no consumer re-compares club ids.
  direction: "out" | "in" | null;
}

// ── Workflow assistant (backend/app/ai/assist.py) ─────────────────────────────

export interface TermsWarning {
  severity: "high" | "medium" | "low";
  code: string;
  message: string;
}

/** What the terms do to the viewer's budget (POST /ai/offer-check), computed
 *  by the same arithmetic the offer endpoints refuse with. */
export interface OfferMoney {
  transfer_budget: number | null;
  transfer_before: number | null;
  transfer_after: number | null;
  this_action: number;
  wage_before_weekly: number | null;
  wage_after_weekly: number | null;
  wage_this_action: number | null;
  /** A seller's fee arrives when the deal completes. */
  on_completion: boolean;
  over_transfer: boolean;
  over_wage: boolean;
  over_budget: boolean;
  requires_approval: boolean;
}

export interface OfferCheckResponse {
  role: "buyer" | "seller";
  warnings: TermsWarning[];
  money?: OfferMoney;
}

export interface SuggestedTerms {
  fee_amount?: number;
  wage_weekly?: number;
  contract_years?: number;
  sell_on_pct?: number;
  loan_fee?: number;
  wage_split_pct?: number;
  option_to_buy?: number;
}

export interface OfferAdvice {
  summary: string;
  recommendation: "accept" | "counter" | "reject" | "wait";
  suggested_terms: SuggestedTerms | null;
  reasons: string[];
  watch_outs: string[];
  checks: TermsWarning[];
  written_by_ai?: boolean;
  figures: KeyFigure[];
  facts: {
    model_fair_value: number | null;
    model_range: [number | null, number | null] | null;
    fee_vs_model_pct: number | null;
    listing_guide_price: number | null;
    competing_offers: { count: number; best_fee: number | null } | null;
    your_budget: { transfer_budget_remaining: number | null; wage_budget_remaining_weekly: number | null } | null;
  };
  cached: boolean;
}

export interface NegotiationSummary {
  summary: string;
  gap: string | null;
  their_moves: string[];
  your_moves: string[];
  figures: KeyFigure[];
  rounds: number;
  cached: boolean;
}

export interface DealStep {
  label: string;
  owner: "you" | "them" | "either" | "player" | "agent" | "staff";
  due?: string | null;
}

export interface DealNextSteps {
  steps: DealStep[];
  idle_days: number | null;
}

export interface ClubBriefing {
  headline: string;
  focus: string;
  points: string[];
  figures: KeyFigure[];
  waiting_count: number;
  cached: boolean;
}

export interface ListingAdvice {
  guide_price: number | null;
  guide_basis: string | null;
  figures: KeyFigure[];
  comparables: { player: string; age: number | null; fee: number | null; completed: string | null }[];
  listing: { days_listed: number; guide_price: number | null; availability: string; offers_received: number } | null;
  availability: "TRANSFER" | "LOAN" | "EITHER";
  summary: string | null;
  reasons: string[];
  tips: string[];
}

export interface PotentialBuyers {
  summary: string | null;
  clubs: { club_id: string; club: string; figures: KeyFigure[] }[];
}

/** Something Ask prepared for the user to confirm on a Lite action card,
 *  checked by TransferEx first. Nothing is sent until they confirm. */
export interface AskProposal {
  kind: "bid" | "counter" | "accept" | "reject";
  player: string | null;
  club: string | null;
  amount: number | null;
  player_id?: string;
  offer_id?: string;
  card_path: string;
}

export interface AskAnswer {
  /** Null when Lite falls back (the assistant couldn't answer). */
  answer: string | null;
  links: { label: string; path: string }[];
  proposal?: AskProposal | null;
  fallback?: boolean;
  cached: boolean;
}

export type DraftKind = "deal_message" | "counter_note" | "enquiry_reply";

export interface SuggestionStat {
  feature: string;
  label: string;
  shown: number;
  used: number;
  used_pct: number | null;
  /** "Keep", "Review", "Consider removing" or "Not enough data yet" (ai/tracking.py). */
  verdict?: string;
}

// ── Player profile ledger (GET /players/market/{id}/ledger) ──────────────────

export interface LedgerStats {
  apps: number;
  starts: number;
  minutes: number;
  goals: number;
  assists: number;
  shots: number;
  key_passes: number;
  passes: number;
  tackles: number;
  interceptions: number;
  duels_won: number;
  duels_total: number;
  yellow_cards: number;
  red_cards: number;
  /** Weighted by minutes. */
  pass_accuracy: number | null;
  /** Weighted by appearances. */
  rating: number | null;
}

export interface LedgerCompetition extends LedgerStats {
  name: string;
  logo: string | null;
}

export interface LedgerSeason {
  season: string;
  label: string;
  club: string;
  club_logo: string | null;
  is_loan: boolean;
  totals: LedgerStats;
  competitions: LedgerCompetition[];
}

export interface LedgerTransfer {
  date: string | null;
  season: string | null;
  type: string | null;
  fee: string | null;
  from: string | null;
  from_logo: string | null;
  to: string | null;
  to_logo: string | null;
}

export interface LedgerInjury {
  start: string;
  end: string | null;
  type: string | null;
  season: string;
  /** Null in a season where matches missed aren't recorded. */
  games_missed: number | null;
  severe: boolean;
}

export interface LedgerInjurySeason {
  injuries: number;
  /** Null when `recorded` is false. */
  games_missed: number | null;
  longest: number | null;
  /** Percent; null when the club's match count isn't known. */
  availability: number | null;
  /** False when he only played where API-Football records no matches
   *  missed (League One, League Two): no games missed, no availability. */
  recorded: boolean;
}

export interface LedgerRecentGame {
  date: string | null;
  opponent: string | null;
  opponent_logo: string | null;
  home: boolean | null;
  minutes: number | null;
  rating: number | null;
  competition: string | null;
}

export interface PlayerLedger {
  player_id: string;
  seasons: LedgerSeason[];
  career: LedgerStats | null;
  internationals: LedgerSeason[];
  transfers: LedgerTransfer[];
  /** Null for signed-out visitors. */
  injuries: { periods: LedgerInjury[]; by_season: Record<string, LedgerInjurySeason> } | null;
  form: { score: number | null; trend: number | null; recent: LedgerRecentGame[] };
  /** API-Football has him at another club than the one TransferEx has him registered to. */
  real_world?: RealWorldMove | null;
  /** What a club last paid for him (backend players/last_fee.py). */
  last_transfer?: LastTransfer | null;
  /** A TransferEx move newer than `last_transfer`, whose fee isn't shown. Members only. */
  last_move?: { date: string; from: string | null; to: string | null } | null;
}

/** The viewer's club asked TransferEx to bring his outside club in (backend world/bring_in.py). */
export interface BringInStatus {
  team_name: string;
  requested_at: string;
}

/** One outside club clubs have asked TransferEx to bring in (staff only). */
export interface BringInDemand {
  world_team_id: string;
  name: string;
  crest_url: string | null;
  league: string | null;
  country: string | null;
  /** A club of the same name is on TransferEx now. */
  on_transferx: boolean;
  clubs: string[];
  players: string[];
  requests: number;
  first_requested_at: string;
  last_requested_at: string;
}

/** A real-world move TransferEx doesn't have yet (backend players/real_world.py). */
export interface RealWorldMove {
  kind: "transfer" | "loan" | "loan_return" | "playing" | "squad";
  registered_club_id: string | null;
  registered_club: string | null;
  real_team_vendor_id: string;
  real_club: string | null;
  real_club_logo: string | null;
  /** The TransferEx club he's now at in real life, when it's on TransferEx. */
  real_club_on_transferx_id: string | null;
  moved_on: string | null;
  fee: string | null;
  last_played: string | null;
  season: string;
  /** "moved": real football is ahead of TransferEx. "behind_transferx": he plays
   *  on for the club a TransferEx deal moved him from (TransferEx staff only).
   *  "arrival": EXTERNAL player appearing at a playable TransferEx club. */
  case: "moved" | "behind_transferx" | "arrival";
  /** Staff only: the TransferEx deal he's playing on after. */
  transferx_move: { from_club: string | null; on: string; fee: number | null; deal_id: string } | null;
  /** Staff only: his open TransferEx deal (completion waits on staff unless the move is a loan). */
  open_deal: { id: string; stage: string; status: string; buyer_club_id: string; buyer_club: string | null; seller_club_id: string | null } | null;
}
