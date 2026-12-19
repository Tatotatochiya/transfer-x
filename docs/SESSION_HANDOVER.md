---
title: "Session Handover"
last_updated: 2026-12-19
status: Active
owner: "TODO — assign a Documentation Owner"
---

# Session Handover

## Purpose

The single, current handover note between one working session and the next, human or Claude. Read it at the start of every session, right after [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md).

## Scope

In scope: the latest session's summary, what's in motion now.
Out of scope: history ([`CHANGELOG.md`](./CHANGELOG.md)). This file is overwritten, not appended to.

## How this file works

Overwritten at the end of each session by the [`session-lifecycle`](../.claude/skills/session-lifecycle/SKILL.md) skill. It holds exactly one thing: the latest summary.

## Latest Session Summary

## Session Summary — 2026-12-19 (Postgres CI fix & P1.2–P1.5 transfer realism)

**Completed work (branch `p1-transfer-realism`, branched from `origin/main` after PR #108 & PR #109):**
- **Postgres CI fix (`fdc8d8a`):**
  - Fixed `NUMERIC(5, 4)` overflow in `backend/tests/test_p0_money_approvals.py` (`sell_on_pct=Decimal("0.20")`), fixed Postgres `pg_isready` healthcheck in `.github/workflows/ci.yml`, and added P1.1–P1.5 regression suites to CI.
- **P1.2 — Pre-contracts (Bosman), Free Agents & Release Clauses (`9666256`, migration `0124`):**
  - Added `deals.is_release_clause` and `deals.effective_date` (`0124_deal_effective_date_and_release_clause.py`).
  - Pre-contracts enforce domestic 30-day (England) vs cross-border 180-day windows, `check_playable` & `check_buyer_not_excluded`, FIFA Art. 18.3 written notice to current club, `effective_date=end_date`, keep rival paid offers open until player consent, block non-staff completion before `effective_date`, and auto-execute via daily scheduled job `execute_due_pre_contracts`.
  - Free agents allow parallel multi-club approaches until player consents to personal terms (auto-collapsing competing deals).
  - Release-clause buyouts set `is_release_clause=True`, invite mandated agents, close open listings, skip seller paperwork, and block seller unilateral collapse.
- **P1.3 — Agent Commission Authority, Negotiation Messaging & Flat Fees (`66982ed`):**
  - Restricted `club-respond`, `club-counter`, and agent-negotiation messages to the buying club (enabling buying-club staff via `get_club_for_user`), added flat-fee `commission_amount` counters for £0 deals, bounded `commission_pct` to `[0, 1)`, and fixed `AgentNegotiationWorkspace` to display/edit percentages (`5` for 5%) instead of raw decimals (`0.05`).
- **P1.4 — Deal Stages (D3/D4), Silent-Agent Reminders, Loan Conversion & Buyer-Window Deadline Day (`6304468`):**
  - **D4:** new non-mandated deals land directly in `PERSONAL_TERMS` (mandated deals in `AGENT_NEGOTIATION`; legacy `AGREEMENT` rows still advance).
  - **D3:** blocked unilateral club collapse once `CONFIRMED` (`PENDING_COMPLETION`) with `403` and hid the collapse menu item in `DealDetailPage` (staff override still works).
  - Included invited agents (`AgentDealInvitation`) in move-reminder holders, cleared `PlayerLoan.conversion_deal_id` when collapsing a loan-conversion deal, evaluated outgoing `SELLING` items on `/deadline` against the buying club's country transfer window, and fixed contradictory conditional-obligation copy in `CreateOfferPage`.
- **P1.5 — Finance, Approvals & Instalment/Clause UI (`181b6f9`):**
  - Wired post-completion `"Mark paid"` (instalments) and `"Mark triggered"` / `"Mark paid"` (add-on clauses) with confirmation dialogs in `DealTermsCard` & `useDealActions`.
  - Replaced client-side reconstruction in `FinancePage`'s `CommitmentsTable` with `GET /clubs/me/commitments`.
  - Computed delta-aware `budget_after` server-side in both `GET /clubs/me/approvals` and `GET /clubs/me/approvals/{id}` (omitting seller acceptances so incoming sales never subtract from transfer budget) and wired `ApprovalsPage` to use it directly.
- **Verification:**
  - Backend pytest: `test_p1_2_direct_signings` + `test_direct_signing` + `test_release_clause` (19 passed), `test_p1_3_agent_negotiation` + `test_agent_negotiation` + `test_negotiation_messages` (31 passed), `test_p1_4_stages_reminders_deadline` + `test_deals` + `test_move_reminders` + `test_deadline` + `test_loans` + `test_admin_deal_tools` (120 passed), `test_p1_5_finance_approvals` + `test_approvals` (21 passed).
  - Frontend: `tsc -b` (0 errors), Vitest (`DealDetailPage.test.tsx`, `DealStatusCard.test.tsx`, `TermRounds.test.tsx`, `designSystem.test.ts` with `0 files {}`) all passing.
  - Local Docker stack rebuilt/restarted with Alembic at `0124 (head)`.

**Important decisions (confirmed D1–D5):**
- **D1:** Make `/sales` and `/transfers/analytics` members-only; add an "Undisclosed fee" toggle on completed deals (scheduled for P2).
- **D2:** Personal terms (`wage_weekly`/`contract_years`) belong in the deal room (`PERSONAL_TERMS`), not club-to-club offers (shipped in P1.1).
- **D3:** Block unilateral club collapse once a deal reaches `CONFIRMED` (`PENDING_COMPLETION`); require staff override (shipped in P1.4).
- **D4:** Skip the vestigial `AGREEMENT` stage for non-mandated deals (shipped in P1.4).
- **D5:** Rename `MANAGER` display label to **Transfer Manager** and add a **Finance** role (scheduled for P2.2).

**Outstanding work:**
- Push `p1-transfer-realism` and open a PR for review & merge to `main`.
- Next phases from the prioritised fix plan: **P2** (D1 public confidentiality + undisclosed fee, D5 Transfer Manager label & Finance role, Lite loan offers, real-world move & market polish), then **P3–P4**.
- Railway ops items from P0.5 still to configure on Railway: S3/R2 uploads, transactional SMTP, DPA-backed AI provider, staging/production split.

**Risks:**
- Migration `0124` adds two columns (`is_release_clause`, `effective_date`) to `deals` with safe defaults/nullability; verify Postgres CI passes cleanly once pushed.

**Recommended next task:**
- Push `p1-transfer-realism` and open a PR, then start **P2**.

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
