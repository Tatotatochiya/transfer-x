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

## Session Summary — 2026-12-19 (P3 & P4 — Lite, AI, Notifications, Demo Safety, Board & Cleanup)

**Completed work (branch `p3-p4-hardening-and-polish`, branched from `origin/main` after PR #111):**
- **P3.1 — Lite Mode Defaults, Terms Visibility & Held-Send Safety (`d84b4b9`):**
  - Role-aware Lite default (`OWNER`, `SPORTING_DIRECTOR`, `MANAGER` of playable clubs only; `SCOUT`, `FINANCE`, `READONLY`, and non-playable clubs default to the full app).
  - Blocked conflicting concurrent `HELD` sends (`409`), executed immediately when `<60s` remain before expiry, emitted high-priority failure notifications in `_fail()`, and replaced premature green `"Sent"` with honest `"Sending shortly…"` UI on `LiteSentPage`.
  - Mounted `NotPlayableBanner` and `PushSoftAsk` in `LiteLayout` (fixing `/account` → `/notifications`), added mandatory non-plain terms acknowledgement (`ackNonPlain`) before Accept on `LiteOfferCardPage`, unblocked over-budget actions that route to approval, fixed buyer-side loan wage label, lowered `FeeStepper` floor to £50k, persisted `lite_mode: false` on `"Open the full app"`, and routed approval rows in `LiteOffersPage` to `/lite/approvals/:id`.
- **P3.2 — AI Pricing Integrity, Valuation Colours & Role Scoping (`6cbd31b`):**
  - Removed double `0.7` contract discount in Lite pricing, anchored `suggested_counter_fee` on model fair value (returning `None` when ask ≤ model value), and softened `OFFER_ADVISOR_USER` prompt guidance.
  - Added `TOOL_CAPABILITIES` (`team_activity`, `money`, `conversation`) in `app/ai/analyst/tools.py` & `agent.py`, enforced both in LLM tool schemas and inside `run_tool()`.
  - Added buyer/seller `side` awareness to `FairValueBadge` (`DealTermsCard`, `SaleDetailPage`), removed 1-second voice `autoSend` on `LiteAskPage`, and added external-LLM disclosure notices on `AskPage` and `LiteAskPage`.
- **P3.3 — Notification Tiers, Quiet Hours, Timezones & Demo Safety (`25eb459`, migration `0127`):**
  - Migration `0127_push_hide_amounts_default_true.py`: defaults `user_preferences.push_hide_amounts` to `true` (hiding amounts on lock-screen pushes until opted out).
  - Promoted `DEAL_AGENT_INVITED` → `YOUR_MOVE` and `DEAL_PAPERWORK`, `PERSONAL_TERMS_DECISION`, `DEAL_COMPLETED`, `APPROVAL_DECIDED` → `HEADS_UP`; allowed `DEADLINE_DAY`, `OFFER_EXPIRING`, and `RELEASE_CLAUSE_TRIGGERED` to break through quiet hours; fixed `role_default` fallback in push delivery.
  - HTML-escaped notification emails and scrubbed monetary figures from email subjects; skipped `house_club` and non-`playable` clubs in daily digests; added IANA timezone selector to `PushSettingsCard` and filtered `NotificationTypesTable` by `user_type` (removing retired Auction/vendor copy).
  - Guarded `POST /demo/run/keep` behind `DEMO_ALLOW_KEEP` (`False` by default, `403`), and restricted `adoption()`/`adopt_deal()` to deals whose counterparty is a `house_club`.
- **P4.1 — Transfers Board, Navigation & Permission Guards (`d8f274e`):**
  - Renamed board column 1 to `"Enquiries & listed"`, surfaced cross-column open enquiries in `other_items` and `counts.your_move` (matching `boardList.ts` grouping), and blocked clubs from shortlisting their own contracted/owned players (`400`).
  - Wrapped `/scouting/shortlists` routes in `ClubRoute`, gated `+ New listing` / `"Sell a player"` by `MARKET_WRITE` and `club.playable`, gated shortlist create/add/delete/remove by `SCOUTING_WRITE`, fixed nested `<button>` and `EXTERNAL` status labels on shortlist pages, passed `canAdmin` to `glanceFigures` (`"No budget set"` for non-admins), hid `PlayerFitCard` for non-club accounts, linked the sidebar logo to `/`, made `GlobalSearch` `Enter` open the top matched player/club before falling back to Ask TransferX, fixed `ClubDetailPage` Fixtures tab loading, and replaced the stray `"Your club"` pill on `WorldTeamDetailPage` with a `"Not on TransferX"` badge.
- **P4.2 — Zombie UI Removal, Copy Alignment & CI (`e04457c`):**
  - Added `deal_type` to `TransferActivityItem`, `?deal_type=` filter on `GET /transfers`, and `by_deal_type` to `GET /transfers/analytics`; removed `"Transfer Rumors — Rumors coming soon"` and retired Auction filter/chart on `TransferActivityPage` and humanized all ongoing deal stage labels.
  - Hid `"Make Offer"` on closed `OPEN_TO_OFFERS` listings and removed duplicate asking-price rendering on `SaleDetailPage`, updated retired listing copy in `marketing/content.ts`, and added `test_p3_1`–`test_p4_1` backend test suites to `.github/workflows/ci.yml`.
- **Verification:**
  - Backend pytest: all P3.1–P4.2 suites + related existing suites (`test_lite_held`, `test_lite_preferences`, `test_lite_actions`, `test_push`, `test_notifications`, `test_board`, `test_scouting`, `test_d1_members_only_and_undisclosed`) passing 100%.
  - Frontend: `tsc -b` 0 errors; full Vitest suite **650 passed across 101 files** (including `designSystem.test.ts` with `0 files {}`).
  - Local Docker stack rebuilt and restarted with Alembic at `0127 (head)`.

**Completed plan status:**
- **P0, P0.5, P1.1–P1.5, D1–D5, P2.1–P2.3, P3.1–P3.3, P4.1–P4.2** — all implemented and verified!

**Outstanding work:**
- Push `p3-p4-hardening-and-polish` and open a PR for review & merge to `main`.
- Railway ops items from P0.5 still to configure on Railway: S3/R2 uploads, transactional SMTP, DPA-backed AI provider, staging/production split.

**Recommended next task:**
- Push `p3-p4-hardening-and-polish` and open a PR, verify green Postgres 16 CI, and merge to `main`.

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
