---
title: "Session Handover"
last_updated: 2026-12-27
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
- The 2026-12-23 product and design review, and its fixes: R-01 to R-10 (PRs #134 to #138), then R-11, R-12, R-14 and R-18 (PR #139), then R-16 and R-17 (PR #140). Migrations 0133 to 0135.
- Read-only production check after #140 (2026-12-25): migrations at 0135, budgets match open deals, two-factor off for everyone, no deal documents to copy, wage budgets sensible. Added the Winter 2027 window (1 January to 1 February 2027, 23:00 UTC).
- Shorter squad fit (PR #144). Production's `LLM_MODEL` is `deepseek/deepseek-flash` since 2026-12-25.
- Every AI feature reviewed against real answers and rebuilt where it was wrong: figures from code, short checked text, key figures in bold (PR #154, 2026-12-26). See the changelog. No migration.
- Review of messaging (2026-12-26), and its first step: two privacy leaks and the missing deal alerts (PR #155). Migration 0136.
- Messaging step 2: the Messages page (PR #156). No migration.
- Messaging step 3: emails for unread messages, enquiries closed by the offer that follows, who wrote each message, and deal notes moved into messages (PR #157). Migration 0137.
- Messaging step 4: Messages for agents and players, answers to a colleague's question, and selling clubs asking buyers (branch `messages-agents-questions-buyers`). Migration 0138.
- App refresh step 5, the Dashboard (PR #145), step 6, the offer page (PR #146), step 7, Browse players (PR #147), step 8, the player page (PR #148), step 9, the deal page (PR #149), step 10, My Club (PR #150), step 11, everything else (PR #151), and step 12, docs and a last check of every page (PR #152).
- Deadline day, Lite's progress screen, message drafts and Ask follow whose terms are on the table at the commission and personal-terms stages (branch `deadline-day-whose-move`). No migration.
- Production, 2026-12-26: the 18 made-up contract end dates of 31 January 2027 are now 30 June 2027, on the contracts and the player records (product owner's decision). No active contract there ends before March. No migration.
- App refresh steps 2 to 4 (PR #143): square corners and colours, the shared pieces, and the menu, top bar and tabs. No backend change.
- The [2026-12-25 review](./reviews/2026-12-25-post-pr140-code-and-product-gaps-review.md), checked against the code and corrected, and its fixes B-01, B-02, part of B-05, S-01 and S-03. No migration.

**Important decisions:**
- The AI stays on DeepSeek for everything (product owner, 2026-12-26). `ANTHROPIC_API_KEY` isn't needed.
- A contract ends the day after its last day, once any loan or agreed transfer is done ([ADR 0017](./product/decisions/0017-a-contract-ends-when-its-date-passes.md), 2026-12-25).
- "Last transfer" on a player's page follows a completed TransferEx transfer, without its fee when that fee is undisclosed or not counted. `transferx_deal_fees_enabled` keeps test deals out of real fee data (2026-12-25).
- Two-factor: optional for everyone. Asking owners, Sporting Directors, Finance and TransferEx staff, and requiring it 14 days later, waits for `TWO_FACTOR_REQUIRED_FOR_APPROVERS`, which stays off in production for now (product owner, 2026-12-22). Staff can reset a lost two-factor from Admin → Users. Rotating `JWT_SECRET_KEY` locks out everyone with two-factor on until staff reset theirs (S-02).
- The refresh-token cookie waits for a custom domain (the app and API are different `*.up.railway.app` sites).
- Deal documents are stored in Postgres, not object storage.
- Migration 0131 sets "Hide amounts" on for every existing user: nothing records who chose to show them.
- Stats batch endpoints stay open to signed-out visitors (the market and club pages use them) but return only players the viewer may see.
- Branch protection on `main` was declined (2026-12-21).

**Outstanding work:**
- The `deal_notes` table is unused since migration 0137 and can be dropped once that has settled in production.
- Messaging, left out on purpose: an agent and a player can write to each other only on a deal; agents and players aren't emailed; closing an ordinary enquiry by hand tells nobody; only club owners can be @mentioned.
- D1 to D5 confirmed 2026-12-22 ([ADR 0015](./product/decisions/0015-market-and-deal-rules-d1-to-d5.md)), with the low-bid threshold (half) and real-world loan wages.
- Waiting on the product owner: the business model (TX-37), terms, privacy policy and data agreement (TX-07), and the finance and governance items TX-12, 18, 19, 27.
- Waiting on a regulations expert: TX-09, 26, 29, 36.
- Agent commission isn't put through spending approval, and transfers completed before 2026-12-23 don't have it in "spent".
- The full app has no 10-second undo like Lite's (the rest of R-06).
- Personal terms proposed before migration 0134 have a number of years and no end date; those contracts still end on the anniversary of completion.
- Offers name no wage since 2026-12-22 (#132); it's set in personal terms.
- Still in memory, so still one API process: the WebSocket connection list and the AI assistant's history and cache.

**Risks:**
- 67 active production contracts end on 2027-06-30, probably most of them made-up dates from `backend/scripts/mock_contract_end_dates.py`. Unless clubs enter real ones, those players become free agents on 1 July. Running the script again would bring back dates of 31 January.
- The player data refresh has stopped before starting since 2026-12-22: the API-Football daily allowance fell to about 100 requests, probably a lapsed plan.
- The price filter and "Cheapest" on Browse players use a listing's asking price for every viewer (`_with_price`), so a club shut out of it could narrow the price down by filtering. The price itself isn't sent to them.
- Production sends no email, password resets included: no SMTP settings.
- PRs #128 and #129 were merged before every CI shard had finished. Both passed afterwards.

**Recommended next task:**
- The [app refresh](./feature_spec/app-refresh/README.md), approved by the product owner 2026-12-25: all 12 steps are built. Next is showing it to about five club people.
- Fix R-13, R-15 and R-19 (the rest are done, apart from the undo in R-06) from the [2026-12-23 review](./reviews/2026-12-23-product-design-and-workflow-review.md).
- From the 2026-12-25 review, decide the money rules first: who confirms a payment (B-04), whether a paid add-on moves budgets (B-03), and whether bonuses, commission and wages need approval (the rest of B-05). S-02 is a small fix, needed before two-factor is turned on.

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
