---
title: "Data Model"
last_updated: 2026-11-13
status: Active
owner: "TODO — assign a Technical Owner"
---

# Data Model

## Purpose

TransferX's entities, which module owns each, and how the core ones relate. The technical counterpart to [`../business/glossary.md`](../business/glossary.md).

## Scope

In scope: entities and relationships.
Out of scope: column-level schema (the migrations in `backend/migrations/versions/` are the source of truth) and business definitions (the glossary).

## Table of Contents

- [Entities by module](#entities-by-module)
- [Core relationships](#core-relationships)
- [Rules worth knowing](#rules-worth-knowing)
- [Related documents](#related-documents)

## Entities by module

Verified against `backend/app/*/models.py` on 2026-10-11.

| Module | Entities |
|---|---|
| `auth` | `User`, `RefreshToken` (sessions and signed-in devices), `PasswordResetToken`, `AgentProfile`, `PlayerProfile` |
| `clubs` | `Club` (with `brand_primary` and `brand_secondary`, the club's own colours for its Dashboard band; migration `0115`), `ClubFinance` (budget: reserved, committed, spent; approval thresholds), `ClubStaff`, `ClubInvitation`, `ClubStaffInvitation`, `PlayerInvitation`, `PlayerSearchView` |
| `players` | `Player`, `Contract`, `PlayerTransfer` (history from API-Football, plus staff-entered rows with `vendor = 'manual'` carrying `fee_basis`, `source_note`, `source_url` and `entered_by_user_id`; migration `0114`), `PlayerInjury`, `PlayerView` (profile views, counts per club per day), `RealWorldDismissal` (real-world moves staff chose to leave as they are; [product ADR 0009](../product/decisions/0009-real-world-moves-flagged-applied-by-staff.md)) |
| `sales` | `Sale` (a listing), `Bid`, `SaleEvent` |
| `offers` | `Offer` (permanent or loan, possibly anonymous), `OfferMessage`, `OfferEvent` |
| `enquiries` | `Enquiry` (`started_by_owner` when the player's club wrote first; migration `0138`), `EnquiryMessage` |
| `reminders` | `MoveReminder` (who reminded whom about which move, escalated or automatic; the cooldown and escalation count read it) |
| `conversation` | `ConversationRead` (how far each person has read a transfer's conversation, keyed by player and buying club; migration `0110`); `TeamQuestion`, `TeamQuestionPerson`, `TeamQuestionMessage` (questions between colleagues; migration `0138`) |
| `deals` | `Deal`, `DealClause`, `DealInstalment`, `PersonalTerms` (`proposed_by`: whose terms are on the table), `TermProposal` (every round of the commission and personal-terms negotiations, ADR 0012), `MedicalCheck`, `DealNote`; the deal room: `DealTermsVersion`, `DealComment`, `DealAttachment` |
| `loans` | `PlayerLoan` |
| `agents`, `mandates` | `AgentDealInvitation`, `AgentNegotiation` (`proposed_by`: the agent's proposal or the club's counter), `NegotiationMessage`, `AgentCommission`; `Mandate`, `ClientAlert` |
| `approvals` | `PendingApproval` |
| `lite` | `UserPreference`, `HeldAction` (sends held for undo), `ActionToken` (decisions from email) |
| `notifications` | `Notification`, `NotificationPreference`, `PushSubscription`, `PushDelivery` |
| `scouting` | `Shortlist`, `ShortlistItem`, `PlayerInterest` |
| `valuation` | `PlayerValuation` (append-only; `inputs_json` replays each value) |
| `stats` | `PlayerStats` (one row per player, source, season, competition and club, by a unique index since migration `0139`), `PlayerStatsSnapshot`, `PlayerForm`, `PlayerInjuryFixture`, `PlayerFixtureRating`, `TeamSeasonFixtures`, `VendorSyncState`, `VendorSyncRun`, `VendorFetchLog` |
| `world` | `WorldLeague` (the competitions the data refresh syncs, with their current season), `WorldTeam` |
| `transfer_window` | `TransferWindow` |
| `verification` | `VerificationRequest` |
| `ai` | `AssistantQuery` (every question asked), `AISuggestionEvent` |
| `audit` | `AuditEvent` |
| `analytics` | `AnalyticsEvent` |
| `monitoring` | `JobRun`, `JobRunLog`, `ErrorIssue`, `ErrorEvent`, `RequestMinute` |
| `common` | `SchedulerJobRun` (each in-app job's last run) |
| `fixtures` | `Fixture` |

## Core relationships

```mermaid
erDiagram
    Club ||--o{ ClubStaff : "has"
    Club ||--|| ClubFinance : "budget"
    Club ||--o{ Contract : "employs via"
    Player ||--o{ Contract : "holds"
    Player ||--o{ Sale : "listed in"
    Sale ||--o{ Bid : "receives"
    Player ||--o{ Offer : "subject of"
    Offer ||--o| Deal : "accepted into"
    Bid ||--o| Deal : "accepted into"
    Deal ||--o| PersonalTerms : "agreed"
    Deal ||--o{ DealInstalment : "paid in"
    Deal ||--o| PlayerLoan : "registers"
    Player ||--o{ Mandate : "represented by"
    Player ||--o{ PlayerValuation : "valued"
    Player ||--o{ PlayerStats : "plays"
```

## Rules worth knowing

- **Ownership.** A player belongs to the club holding his active TransferX `Contract`. Vendor data never overrides that ([ADR 0001](./decisions/0001-vendor-data-never-overrides-transferx-contract.md)).
- **Status.** `Player.status` tells a free agent apart from a player at a club outside TransferX ([ADR 0003](./decisions/0003-player-status-distinguishes-external-clubs.md)).
- **Loans.** A loan suspends the parent's contract rather than ending it. The parent stays the owner ([ADR 0005](./decisions/0005-loan-registration-separate-from-ownership.md)).
- **Money.** Every money action moves `ClubFinance` through reserve, then commit, then spend, under row locks.
- **One listing.** A player has at most one open listing (a partial unique index).
- **Append-only.** Valuations and audit events are never updated in place.
- **Staff-entered fees.** A `PlayerTransfer` with `vendor = 'manual'` is a staff correction or a fee the vendor never reported; it is never touched by the vendor sync, which deletes only `vendor = 'api_sports_v3'` rows. When a manual row and a vendor row describe the same move (dates within 60 days), the manual row is the one used as the player's last fee ([model](../feature_spec/valuation/model.md#last-fee-anchor--stage-g2-market-v3)).

## Related documents

- [`../business/glossary.md`](../business/glossary.md): plain-language definitions
- [`backend-architecture.md`](./backend-architecture.md): the modules
- [`../engineering/database-migrations.md`](../engineering/database-migrations.md): how the schema changes
