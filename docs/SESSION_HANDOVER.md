---
title: "Session Handover"
last_updated: 2026-12-25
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

## Session Summary — 2026-12-22 (2026-12-21 review: stages 1 to 5)

**Completed work:**
- Reviewed Antigravity's last 48 hours and the whole project: [`reviews/2026-12-21-antigravity-48h-and-full-project-review.md`](./reviews/2026-12-21-antigravity-48h-and-full-project-review.md) (TX-01 to TX-39; the tracker's last column says what's fixed).
- Stage 1 (PR #122): CI runs every backend test on Postgres in eight shards.
- Stage 2 (PRs #123 to #127): the leaks TX-01 to TX-04.
- Stage 3 (PR #128): user-visible fixes TX-08, 10, 11, 16, 25, 38.
- Stage 4 (PR #129): sign-in throttle and two-factor sign-in (TX-05), documents in Postgres (TX-06), one deal per player past personal terms (TX-13), mutual cancellation (TX-17), job locks and entrypoint (TX-24). Migration 0130.
- Stage 5 (this branch): TX-20, 21, 22, 23 (partly), 28, 30, 31, 32, 33, 35, and audit of medical-note reads. Migration 0131.
- The 2026-12-23 product and design review, and its fixes: R-01 to R-10 (PRs #134 to #138), then R-11, R-12, R-14 and R-18 (PR #139), then R-16 and R-17. Migrations 0133 to 0135.

**Important decisions:**
- "Last transfer" on a player's page follows a completed TransferEx transfer, without its fee when that fee is undisclosed or not counted. `transferx_deal_fees_enabled` keeps test deals out of real fee data (2026-12-25).
- Two-factor: optional for everyone. Asking owners, Sporting Directors, Finance and TransferEx staff, and requiring it 14 days later, waits for `TWO_FACTOR_REQUIRED_FOR_APPROVERS`, which stays off in production for now (product owner, 2026-12-22). Staff can reset a lost two-factor from Admin → Users. Rotating `JWT_SECRET_KEY` resets everyone's two-factor.
- The refresh-token cookie waits for a custom domain (the app and API are different `*.up.railway.app` sites).
- Deal documents are stored in Postgres, not object storage.
- Migration 0131 sets "Hide amounts" on for every existing user: nothing records who chose to show them.
- Stats batch endpoints stay open to signed-out visitors (the market and club pages use them) but return only players the viewer may see.
- Branch protection on `main` was declined (2026-12-21).

**Outstanding work:**
- D1 to D5 confirmed 2026-12-22 ([ADR 0015](./product/decisions/0015-market-and-deal-rules-d1-to-d5.md)), with the low-bid threshold (half) and real-world loan wages.
- Waiting on the product owner: the business model (TX-37), terms, privacy policy and data agreement (TX-07), and the finance and governance items TX-12, 18, 19, 27.
- Waiting on a regulations expert: TX-09, 26, 29, 36.
- Agent commission isn't put through spending approval, and transfers completed before 2026-12-23 don't have it in "spent".
- The full app has no 10-second undo like Lite's (the rest of R-06).
- Personal terms proposed before migration 0134 have a number of years and no end date; those contracts still end on the anniversary of completion.
- Offers name no wage since 2026-12-22 (#132); it's set in personal terms.
- Still in memory, so still one API process: the WebSocket connection list and the AI assistant's history and cache.

**Risks:**
- PRs #128 and #129 were merged before every CI shard had finished. Both passed afterwards.

**Recommended next task:**
- Fix R-13, R-15 and R-19 (the rest are done, apart from the undo in R-06) from the [2026-12-23 review](./reviews/2026-12-23-product-design-and-workflow-review.md).
- Run the read-only production check (migrations 0130 to 0135, two-factor off, documents copied into Postgres), and look for wage budgets that are really yearly figures: locally Arsenal, Liverpool and Chelsea hold £100M to £230M a week. Staff can correct them on Admin → Clubs.

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
