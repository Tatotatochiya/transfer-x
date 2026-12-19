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

## Session Summary — 2026-12-19 (P0.5 security/CI baseline & P1.1 club-to-club offers, order books & exclusions)

**Completed work:**
- Merged **P0.1–P0.4** (`p0-confidentiality-leaks`) to `main` and applied migrations `0122` and `0123` locally.
- Locked in product decisions **D1–D5** (recommended defaults).
- Built and committed **P0.5** (`e6d1054`) and **P1.1** (`d6e1d7d`) on branch `p0-5-security-and-p1-1`:
  - **P0.5 — Security & CI baseline (`CR #4–#7`):**
    - Unified `PasswordStr` validator (min 8 chars, max 72 UTF-8 bytes) across all 6 password-setting paths; password change revokes all other sessions and closes their live WebSockets; added rate-limited, neutral-202 `POST /auth/password-reset/request` + `ForgotPasswordPage` linked from `LoginPage`.
    - Moved WebSocket auth to first-message JSON (`{"type":"auth","token":...}`), rejecting URL `?token=`; verified `User.is_active` and session liveness; closed live sockets on logout, session revoke, password change/reset, account closure, and admin deactivation.
    - Replaced all 6 `body: dict` AI endpoints with bounded Pydantic schemas; added global daily AI cap (`ai_global_daily_limit`) with Slack alert; stored analyst conversation turns server-side (`conversation_id`) so forged client `history` cannot bypass `keep_known_figures`.
    - Added streaming chunked upload reader returning `413` on deal attachments (>10 MB) and agent CSV previews (>1 MB); added `.github/workflows/ci.yml` running Alembic migrations + core suites on Postgres 16 and frontend `tsc -b` + Vitest.
  - **P1.1 — Club-to-club offers, order books & exclusions (D2):**
    - Removed weekly wage and contract length inputs from `CreateOfferPage`, `CounterForm`, `RaiseOfferForm`, and `LiteBidPage`; redacted buyer-private wage/contract fields from selling clubs in offer responses/events; blocked selling clubs from countering personal terms; capped `contract_years` to FIFA's 5-year max; validated `to_club_id == owning_club_id` on offer creation.
    - Exposed seller counter retraction ("Retract counter…") in `OfferDetailPage`/`OfferMoreMenu` when the seller made the last move.
    - Excluded `DealType.LOAN` from permanent transfer order-book rankings/tiers and blocked lowball probes (<25% of asking/top bid) from unlocking rival bid tiers.
    - Enforced listing exclusions on `create_enquiry`, `GET /sales`, and `GET /scouting/market-hits` with a neutral refusal message, and carried `open_sale_id` + `is_anonymous` from `EnquiryDetailPage` into `CreateOfferPage`.
- Tests: `test_p05_security_baseline.py` + AI/deal-room/auth/invitations suites (82 passed), `test_p1_1_offers_exclusions.py` + exclusions/enquiries/sales/offers suites (42 passed + 85 passed in `test_offers.py`), frontend `tsc -b` (0 errors), Vitest 68 passed (including `useWebSocket.test.tsx`, `AskPage.test.tsx`, `OfferDetailPage.test.tsx`, `OfferStatusCard.test.tsx`, `offerStatus.test.ts`, and `designSystem.test.ts` with 0 allowlist files).

**Important decisions (confirmed D1–D5):**
- **D1:** Make `/sales` and `/transfers/analytics` members-only; add an "Undisclosed fee" toggle on completed deals.
- **D2:** Personal terms (`wage_weekly`/`contract_years`) belong in the deal room (`PERSONAL_TERMS`), not club-to-club offers (implemented in P1.1).
- **D3:** Block unilateral club collapse once a deal reaches `CONFIRMED` (`PENDING_COMPLETION`); require mutual cancellation or staff override with a reason.
- **D4:** Skip the vestigial `AGREEMENT` stage for non-mandated deals (land directly in `PERSONAL_TERMS`).
- **D5:** Rename `MANAGER` display label to **Transfer Manager** and add a **Finance** role (budget/instalments/approvals, no bidding).

**Outstanding work:**
- Push `p0-5-security-and-p1-1`, open PR, and merge after review.
- Continue with **P1.2** (Bosman pre-contracts, free agents & release clauses), **P1.3–P1.5**, then **P2–P4** (including D1, D3, D4, D5).
- Railway ops items from P0.5 still to configure on Railway: S3/R2 uploads, transactional SMTP (after sanitizing seeded real-domain emails), DPA-backed AI provider, staging/production split.

**Risks:**
- Local Docker stack is rebuilt and running off `p0-5-security-and-p1-1`; no new Alembic migrations were added in P0.5 or P1.1 (head stays `0123`).

**Recommended next task:**
- Push/PR `p0-5-security-and-p1-1`, then implement **P1.2** (pre-contracts, free agents & release clauses).

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
