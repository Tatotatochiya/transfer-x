---
title: "Session Handover"
last_updated: 2026-12-30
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

## Session Summary — 2026-12-30 (since the 2026-12-21 review)

**Completed work** (PRs #122 to #178; the [changelog](./CHANGELOG.md) has the detail)
- **2026-12-21 review, stages 1 to 5** (#122 to #130): CI on Postgres, privacy leaks, two-factor sign-in, documents in Postgres, cancellation, performance. The [review's](./reviews/2026-12-21-antigravity-48h-and-full-project-review.md) tracker says what's fixed.
- **Product decisions D1 to D5** (#131 to #133), and the [2026-12-23](./reviews/2026-12-23-product-design-and-workflow-review.md) and [2026-12-25](./reviews/2026-12-25-post-pr140-code-and-product-gaps-review.md) reviews' main fixes (#134 to #141).
- **App refresh** (#142 to #152): all 12 [steps](./feature_spec/app-refresh/README.md).
- **AI answers** checked against our own figures (#154), and shortlist notes with invented figures dropped (#178).
- **Messages** for clubs, agents and players, with emails for unread ones (#155 to #158).
- **Demo video** scripts (#159). A slower cut and a product tour are on the branch `demo-video-pace`, not committed.
- **Emails** in the app's style, naming the player and club (#161, #162).
- **Statistics:** each season stored once (#167), API-Football's wrong ratings no longer used (#171), last five games played (#174).
- **"Can we sign him?"** on the player page and in shortlists (#169, #170), and **club facts** (#175, #177).
- **Contract filter** counts calendar months, and Team page names show in full (#176).
- **Specs:** valuation v4 and where transfer fees could come from (#166, #172), news headlines (#168), nightly QA (#173).
- Production is at migration 0140.

**Important decisions**
- The AI stays on DeepSeek for everything (2026-12-26). `ANTHROPIC_API_KEY` isn't needed.
- Two-factor is optional for everyone. `TWO_FACTOR_REQUIRED_FOR_APPROVERS` stays off in production (2026-12-22).
- No wage on an offer until personal terms (2026-12-22).
- A contract ends the day after its last day ([ADR 0017](./product/decisions/0017-a-contract-ends-when-its-date-passes.md)).
- `transferx_deal_fees_enabled` stays off: it keeps test deals out of real fee data and out of club facts.
- "Can we sign him?" is decided by fixed rules, shown as a band and never as a percentage.
- Club facts take who joined and left from players' transfer histories, not from TransferEx deals.
- Valuation stays on `market-v2`: the v4 trial and a playing-time change didn't beat it.
- The product owner reads the nightly QA failures (D3, 2026-12-30).
- The refresh-token cookie waits for a custom domain. Branch protection on `main` was declined (2026-12-21).

**Outstanding work**
- **Parked by the product owner (2026-12-30):** real contract dates, entering 243 missing transfer fees, asking Enetpulse or Sportmonks for a quote, and the video.
- **Waiting on the product owner:** an email provider; two football people to check the rules of "Can we sign him?", and the rival list; about five club people to try the app; decisions on [news headlines](./feature_spec/news-headlines.md) and [nightly QA](./feature_spec/daily-qa-agent/README.md) (D1 and D2, needed by step 4); the business model (TX-37), terms and privacy (TX-07), and TX-12, 18, 19, 27.
- **Waiting on a regulations expert:** TX-09, 26, 29, 36.
- **Money rules to decide:** who confirms a payment (B-04), whether a paid add-on moves budgets (B-03), and whether bonuses, commission and wages need approval (the rest of B-05).
- **Not built:** R-13, R-15, R-19 and the undo in R-06; S-02, needed before two-factor is turned on; dropping the unused `deal_notes` table; the short downtime on every deploy.
- **Two old test deals** still have D. Rice and J. Acheampong at Liverpool in production.
- Still one API process: the WebSocket connection list and the AI assistant's history are in memory.

**Risks**
- **Every contract end date in production is made up.** On 2026-12-30 all 544 were traced to `mock_contract_end_dates.py` (479, and the 524 imported dates) and `backfill_demo_squad_contracts.py` (65, at Liverpool, Chelsea and Arsenal). The contract facts, "Can we sign him?", the contract filter and the valuation's contract factor all rest on them. Players whose date passes become free agents: 67 at the other 20 clubs on 1 July 2027. Contract wages are from a script too.
- **Some player values jump overnight.** About 1% move by more than 10% in a day (38 of 3,492 on 2027-01-01), because one comparable transfer dropping in or out moves the whole market adjustment. M. van Ewijk went from £12.4M to £19.0M on 2026-12-31 after one assist and one comparable. The refresh itself has worked every night since 2026-12-30.
- **Production sends no email,** password resets included.
- **A merge restarts the worker** that runs the refresh at 17:00 and 22:00 UK time. Don't merge while it runs.
- The price filter on Browse players uses a listing's asking price for every viewer, so a club shut out of it could narrow the price down by filtering.
- Rotating `JWT_SECRET_KEY` locks out everyone with two-factor on until staff reset theirs (S-02).

**Recommended next task**
- Decide what production should show until there are real contract dates: clear the made-up ones, so the app says "not known", or enter real ones.
- Then [nightly QA](./feature_spec/daily-qa-agent/README.md), step 3: the approval, loan and player's-own-terms workflows. Steps 1 and 2, the test data and the crawler, are built. Five passing runs in a row on `main` are still to be shown.

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
