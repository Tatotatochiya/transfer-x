---
title: "Workflow: Transfer Lifecycle"
last_updated: 2026-12-25
status: Active
owner: "TODO — assign a Product Owner"
---

# Workflow: Transfer Lifecycle

## Purpose

Describes the end-to-end journey of a player transfer on TransferX, from a club listing a player through to a completed transfer. This is the top-level workflow that [`negotiation-and-offers.md`](./negotiation-and-offers.md), [`agent-representation.md`](./agent-representation.md), and [`deal-completion.md`](./deal-completion.md) each zoom into in more detail.

## Scope

In scope: the overall sequence and the deal stages a transfer moves through.
Out of scope: bidding/offer mechanics (see [`negotiation-and-offers.md`](./negotiation-and-offers.md)), agent negotiation detail (see [`agent-representation.md`](./agent-representation.md)), the approval process detail (see [`deal-completion.md`](./deal-completion.md)).

## Table of Contents

- [Overview](#overview)
- [Deal stages](#deal-stages)
- [Diagram](#diagram)
- [Related documents](#related-documents)

## Overview

A transfer begins with a selling club listing a player (see [`negotiation-and-offers.md`](./negotiation-and-offers.md) for how listings and bidding/offers work). Once a bid or offer is accepted, a **Deal** is created and proceeds through a sequence of stages. Where the player has an active agent mandate, the deal routes through an agent-negotiation stage before personal terms; where there is no mandate, it goes to personal terms directly. Both paths converge at `PERSONAL_TERMS` — every deal requires the player's consent before paperwork, whether or not an agent is involved.

> **Verified 2026-07-04:** this description matches the implementation. The non-mandated path previously had a regression where it skipped personal-terms consent entirely — see [`docs/CHANGELOG.md`](../../CHANGELOG.md) — fixed and covered by regression tests in `backend/tests/test_deals.py`. As of [ADR 0002](../decisions/0002-single-capture-point-for-personal-terms.md), personal terms are captured exactly once regardless of path — `AGENT_NEGOTIATION` no longer duplicates them.

## Deal stages

| Stage | Description |
|---|---|
| `AGREEMENT` | Initial stage after a bid/offer is accepted. The terms are fixed: the fee, the loan terms, the payment schedule, add-ons and sell-on were all agreed on the offer and are shown read-only in the deal room. To change them, the clubs collapse the deal and re-approach. |
| `AGENT_NEGOTIATION` | Entered only when the player has an active agent mandate. The agent negotiates commission with the buying club only: the club accepts, counters or declines his proposal, and he accepts a counter or proposes again ([ADR 0012](../decisions/0012-commission-and-personal-terms-are-negotiated.md)) — see [`agent-representation.md`](./agent-representation.md). |
| `PERSONAL_TERMS` | The buying club and the player's side agree the wage, signing bonus and the day the contract ends (a 30 June, at most five years out). The mandated agent opens with the player's terms, or the buying club when there's no mandate; the other side accepts, counters or declines, for as many rounds as it takes ([ADR 0012](../decisions/0012-commission-and-personal-terms-are-negotiated.md)). The player side's terms are the buying club's to answer; the club's terms are the player's. The player consents himself if he has an account (players join by invitation from their club), and his mandated agent may answer for him either way ([ADR 0007](../decisions/0007-players-join-by-invitation-agents-can-answer.md)); with neither, the buying club records his answer with the signed terms, audited as the club's record ([ADR 0006](../decisions/0006-buying-club-records-consent-for-unrepresented-player.md)). When the deal moves on, **the consented terms become the deal's**: the wage and the bonus are committed against the buying club's budget (offers carry no wage since 2026-12-22; for an older offer that did, only the difference is committed). The deal is refused if that budget cannot cover them, and the message carries no figures. Loans are exempt: their wage and length are set by the loan. |
| `PAPERWORK` | The clubs' checklist: each signs the transfer agreement, and the buying club records a passed medical and submits the registration. The last step confirms the deal; staff can override. See [`deal-completion.md`](./deal-completion.md). |
| `CONFIRMED` | Paperwork complete; ready for the transfer to be executed. Neither club can call it off alone (D3). One club asks the other to cancel, with a reason; if the other agrees, the deal collapses as below; if it declines, the transfer goes on. Both clubs are told and each step is audited (TX-17). Pre-contracts, release-clause buyouts and signings with no selling club are cancelled by TransferEx staff. |
| `COMPLETED` | The transfer is finalized. For a **permanent** deal the player's contract moves to the buying club. For a **loan** the registration moves but ownership does not — see [Deal types](#deal-types) below. |
| `COLLAPSED` | A deal status rather than a stage: any deal not yet completed can collapse. That happens when either party withdraws, when a required consent is declined, or when the buying club's transfer window closes before the deal completes ([product ADR 0014](../decisions/0014-offers-and-deals-run-out-at-the-window-close.md)). Reserved money is released. Every answer that ends a transfer is confirmed first, with an optional reason both sides see. **One deal per player past personal terms (TX-13):** rival deals for a player (a pre-contract and a January sale, say) can run side by side until he agrees terms in one; when that one reaches `PAPERWORK` the others collapse, no new deal can start or offer be accepted for him while it's open, and completing it collapses anything left. A database index (migration 0130) holds the rule. |

**When a transfer stalls.** Whoever is waiting can remind whoever holds the move: the other club,
a club with paperwork outstanding, the agent, or the player ([`move-reminders`](../../feature_spec/move-reminders/README.md)).
A reminder goes in-app, by email and by push, is on the deal's timeline, and never changes the
deal. After two ignored reminders or a week, it escalates: an agent's player and the other club are
told, a player's agent (or the selling club), and a club's owner and sporting directors. TransferX
also reminds automatically at 3 and 7 days without movement. Confirmed deals are left to their
completion deadline (`deal_sla`).

**When the window closes.** A deal between two clubs collapses if it hasn't completed when the buying club's window closes. A deal made between windows has until the next window closes. When it collapses, the budget is released and the listing re-opens. Both clubs are warned two days before. The deal page shows the time with a live countdown, and so does the deal's row on the board. Free agents and pre-contracts don't expire (job `expire_deals`, [product ADR 0014](../decisions/0014-offers-and-deals-run-out-at-the-window-close.md)).

> **TODO:** Keep this table in sync with the actual stage machine as it evolves — see [`../../architecture/data-model.md`](../../architecture/data-model.md) for the authoritative technical definition.

## Rules D1 to D5

Five product rules shipped in P1 and P2. The product owner confirmed each on 2026-12-22 ([ADR 0015](../decisions/0015-market-and-deal-rules-d1-to-d5.md)).

| Rule | As built |
|---|---|
| **D1** | `/sales` and `/transfers` are for signed-in members only. The clubs can mark a completed fee undisclosed (`Deal.fee_undisclosed`); then only they and TransferEx staff see it, everywhere a completed fee shows (TX-01). |
| **D2** | Personal terms (wage, signing bonus, length) are between the buying club and the player's side. The selling club sees where they stand, never the figures (TX-02). An offer carries no wage: it's first set in personal terms (confirmed by the product owner, 2026-12-22). |
| **D3** | Neither club can collapse a `CONFIRMED` deal alone; they cancel it together (TX-17), or TransferEx staff do. |
| **D4** | A deal opens at agent negotiation or personal terms, skipping `AGREEMENT`. Deal writes need `DEAL_WRITE`, so scouts and read-only staff can see a deal but not move it. |
| **D5** | A `FINANCE` staff role: it approves spending, records instalments and clauses, and edits club details (`APPROVE_ACTIONS`, `FINANCE_WRITE`, `CLUB_ADMIN`), but can't make offers or move deals. |

**Talks don't block a sale.** Until the player agrees terms, free-agent and pre-contract talks don't pause anything: his club can still list or sell him, and other clubs can bid (`Deal.blocks_offers`). Only the clubs in the talks see them. Once he agrees, new offers and listings stop.

**When a contract runs out,** the player becomes a free agent the next day and his wage comes off the club's bill. An agreed transfer, a loan or a confirmed pre-contract finishes first ([ADR 0017](../decisions/0017-a-contract-ends-when-its-date-passes.md)).

Pre-contracts (a player in the last months of his contract signing for next season) follow a timing rule a regulations expert still needs to check (TX-09).

## Deal types

Every deal carries a `deal_type`. The stage machine above is identical for all of them; what differs is what `COMPLETED` actually does.

| Type | Where it comes from | What completion does |
|---|---|---|
| `PERMANENT` | Chosen when the offer is made | The player's contract moves to the buying club permanently |
| `LOAN` | Chosen when the offer is made | The registration moves to the loanee for a fixed spell; the parent club keeps ownership and the player returns — see [Loans](#loans) |
| `FREE_TRANSFER` | Derived — created by the free-agent signing path, never offered | As permanent, with no selling club and no fee |
| `PRE_CONTRACT` | Derived — created by the pre-contract path, never offered | As permanent, executed at contract expiry |

The type is fixed when the offer is made and is **not negotiable afterwards**: countering a loan with a permanent offer is a different proposal, not a counter, and the deal room shows the type read-only. Before this was enforced, a loan could only be expressed by editing the deal *after* the seller had accepted it — so the seller agreed to one thing and was then asked to run another.

## Loans

A loan moves the registration without moving ownership, which the single-contract model cannot express directly. The mechanism — a `player_loans` row, the parent's contract suspended rather than ended, and `get_owning_club_id` answering the parent for the duration — is recorded in [ADR 0005](../../architecture/decisions/0005-loan-registration-separate-from-ownership.md).

What this means in workflow terms:

- **During the loan** the player is in the loanee's squad and on their wage bill (their agreed share of it), but the **parent club is the only one who can sell him**. The loanee is refused.
- **A loan ends** by running to its end date (a daily job returns the player automatically, with both clubs warned two weeks ahead), by an early **recall** if the terms allowed one, or by the player being bought — see below.
- **If the parent sells him mid-loan**, the loan terminates when that sale completes. Blocking the sale instead would make a loaned player unsellable for up to a year.
- **An obligation to buy** creates an ordinary permanent deal at the agreed price at expiry. If it has conditions, both clubs confirm them first: both say met and it converts; both say not met and the player returns; if they disagree, TransferX staff settle it with a reason both clubs see. **An option to buy** never fires by itself — the loanee has to exercise it (approval-gated like any spend). Either way the resulting deal passes the normal budget, medical and paperwork gates: the price was agreed when the loan was, the ability to pay it today was not.

Full specification, including the wage-split model and the decisions log: [`../../feature_spec/loan-transfers.md`](../../feature_spec/loan-transfers.md).

## Diagram

```mermaid
stateDiagram-v2
    [*] --> AGREEMENT: offer or bid accepted
    AGREEMENT --> AGENT_NEGOTIATION: player has an active mandate
    AGREEMENT --> PERSONAL_TERMS: no mandate
    AGENT_NEGOTIATION --> PERSONAL_TERMS: commission agreed
    PERSONAL_TERMS --> PAPERWORK: player (or agent / buying club) consents
    PAPERWORK --> CONFIRMED: checklist complete
    CONFIRMED --> COMPLETED: transfer executed
    AGREEMENT --> COLLAPSED
    AGENT_NEGOTIATION --> COLLAPSED
    PERSONAL_TERMS --> COLLAPSED
    PAPERWORK --> COLLAPSED
    CONFIRMED --> COLLAPSED
    COMPLETED --> [*]
    COLLAPSED --> [*]
```

## Related documents

- [`negotiation-and-offers.md`](./negotiation-and-offers.md) — how a deal comes to exist in the first place
- [`agent-representation.md`](./agent-representation.md) — detail on the `AGENT_NEGOTIATION` stage
- [`deal-completion.md`](./deal-completion.md) — detail on `PAPERWORK` → `COMPLETED`
- [`../../business/glossary.md`](../../business/glossary.md) — definitions of terms used here
