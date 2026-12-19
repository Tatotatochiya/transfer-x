---
title: "Implementation Status"
last_updated: 2026-12-19
status: Active
owner: "TODO — assign a Documentation Owner"
---

# Implementation Status

## Purpose

What's actually built in TransferX right now, **verified against the code**: not what tickets claim, and not a history. [`CHANGELOG.md`](./CHANGELOG.md) has the history, including the detail this page used to carry.

## Scope

In scope: current build state by area, known gaps, test totals.
Out of scope: the plan ([`product/roadmap.md`](./product/roadmap.md)), ticket detail (Linear), change history (the CHANGELOG).

Maintained by the [`documentation-standards`](../.claude/skills/documentation-standards/SKILL.md) skill. When you change an area, re-check the code and update its row and date; don't copy a ticket's status.

## Status by area

Rewritten on 2026-10-11 from the code, the CHANGELOG and read-only checks of the Railway database. "Verified" is the date the row was last checked against the code.

| Area | Status | Verified | What's there |
|---|---|---|---|
| Listings | Built | 2026-12-19 | Members-only listings (`GET /sales`, `/sales/{id}`, `/sales/{id}/order-book` require auth, D1); Open to Offers, with an optional guide price and "Offers by" date; fixed price for existing listings only; auctions retired (product ADR 0011, migration `0109`). Transfer, loan or either. One open listing per player (unique index). Listed means available (product ADR 0005). List from the squad, the player page or the dashboard |
| Enquiries | Built | 2026-12-19 | Pre-offer threads, open or anonymous, one per club per player, "your move" everywhere; listing exclusions enforced with neutral refusal; enquiry detail carries `open_sale_id` and `is_anonymous` into offer creation. Swaps deferred |
| Offers | Built | 2026-12-19 | Permanent and loan offers with transfer fee, payment schedule, add-ons, sell-on and expiry (personal terms — wage and contract length — are agreed with the player in the deal room, never exposed to or countered by the selling club; FIFA 5-year cap). Fee reserved; `to_club_id` validated against owning club; counters validated like new offers; anonymous buyers masked server-side (ADR 0004); rivals released on acceptance; no offers for players at clubs outside TransferX; loan offers excluded from permanent order-book rankings and lowball probes blocked from revealing rival bid tiers. Logic in `offers/actions.py`. The offer page is answer first (2026-11-09, [spec](./feature_spec/offer-room-focus/README.md)): status card with the deadline and changes, counter in a sheet or in place, "Where it stands", Raise your offer, seller counter retraction, sections as tabs below 1024px or a rail above; the buyer's ranking in its tab and status card (2026-11-11). Since 2026-11-09 it also shows an acceptance waiting for approval, measures a bid against the seller's asking price, and counts unread messages |
| Deals | Built | 2026-12-19 | (AGENT_NEGOTIATION with a mandate) → PERSONAL_TERMS → PAPERWORK → CONFIRMED → COMPLETED (new non-mandated deals start directly at PERSONAL_TERMS, D4; legacy AGREEMENT rows still advance). Terms fixed from the offer; consented personal terms become the contract; club-run paperwork checklist with buyer-recorded medical; unilateral club collapse blocked once CONFIRMED (D3) and seller has no veto on free agents, pre-contracts, or release-clause buyouts (migration `0124`); pre-contracts store `effective_date` and auto-execute on expiry; collapsing a loan-conversion deal clears `conversion_deal_id`; row locks on every money path. Completed deals expose "Mark paid" on unpaid instalments (moving buyer committed → spent and crediting the seller), forward-only status controls on add-on clauses (marking an add-on paid moves no money), and an "Undisclosed fee" toggle (migration `0125`, D1) that hides fees on the members-only `/transfers` feed and excludes them from `/transfers/analytics` totals. The deal room is answer first (2026-11-08, [spec](./feature_spec/deal-room-focus/README.md)): header, one status card with the next action, progress, and sections as tabs below 1024px or a messages rail above. Move reminders include invited agents via `AgentDealInvitation` ([`move-reminders`](./feature_spec/move-reminders/README.md)). Commission and personal terms are negotiated with counters (buying club only, with flat-fee support for £0 deals), and every answer that ends a transfer is confirmed ([ADR 0012](./product/decisions/0012-commission-and-personal-terms-are-negotiated.md)) |
| Loans | Built | 2026-09-28 | Registration separate from ownership (ADR 0005), wage split, recall, expiry job, option and obligation, conditional obligations confirmed by both clubs with staff settling disputes, approval-gated loan fees and options |
| Transfers board and conversation | Built | 2026-11-14 | `/board`: every player bought or sold, once, at its furthest point, with Buying and Selling lanes from 1280px, and a list grouped by whose move it is below ([spec](./feature_spec/transfers-board-mobile/README.md)). One conversation per transfer across the message stores (ADR 0008). The classic list pages are retired and redirect to the board |
| Clubs, roles and approvals | Built | 2026-12-19 | Owner and five staff roles (Sporting Director, Transfer Manager, Finance — migration `0126` / D5, Scout, Read-only) with one capability matrix including `FINANCE_WRITE`; saved search views gated behind `SCOUTING_WRITE`; invitations for clubs, staff (with detached-user career mobility), and players; audited admin club-ownership transfer; spending approvals above a threshold covering offers, acceptances, buyer counter-offers, offer improvements, release-clause triggers and loan options (with row locks, savepoints, and server-computed delta-aware `budget_after` excluding incoming seller acceptances); `FinancePage` commitments table backed by `GET /clubs/me/commitments`; "Check your squad" (syncing wage reservations); people's names; "in play" status on the squad |
| Agents and mandates | Built | 2026-12-19 | Invitation-only agent onboarding (`allow_agent_self_registration=false` by default); mandates start `PENDING` (migration `0122`) and activate only once confirmed by the player, holding club admin, or staff; agent negotiation of commission with buying-club counters and flat-fee support on £0 deals (hidden from selling club; buying-club staff enabled in negotiation messages; deal invitations auto-resolve on first proposal); agent proposing and answering personal terms (ADRs 0007, 0012); commissions display player & club names, cancel on deal collapse (migration `0123`), and only the paying club or staff can mark an invoiced commission `PAID`; Pipeline start page; client alerts (without leaking private club shortlist names) |
| Players | Built | 2026-12-19 | Profile v2 season ledger, career and injuries (P1–P4); player accounts by club invitation only; free agents invited by staff or their agent. Player portal (`/players/me`, `/players/me/deals`) shows active contract/loan, active transfer with deal-room link, personal-terms consent/counters, and mandates with agent/agency names; contracted players cannot set `PRIVATE` visibility, and club edits/contracts check club ownership + `MARKET_WRITE`. Browse Players is players first (2026-11-09, [spec](./feature_spec/browse-players-focus/README.md)): one search box with "✦ Describe", a sticky toolbar and filter chips, filters in a sheet below 1024px, a compact phone list, every sort on the server (including Cheapest, `sort_by=price`). The player page has one blue button chosen by his situation (2026-11-10, [spec](./feature_spec/player-actions/README.md)) |
| Lite mode | Built | 2026-10-18 | L1–L8: home, Buy page (search by name, and the club's shortlist and players of interest, with a Shortlist button on each row; the guided position/budget path was removed 2026-10-18), action cards with the money effect, Ask anything, held sends with a 10-second undo (ADR 0007), team contact, decisions from email. The default for club members since 2026-10-13, with a visible "Switch to full app" button; the choice is remembered. Loans in the Buy flow are a to-do |
| Notifications | Built | 2026-10-04 | In-app with live refresh; email per type and the daily digest; Web Push with tiers, quiet hours, the morning summary, decision sheets and a 30-minute email fallback. Railway has push keys but no SMTP (gap below) |
| AI assistant | Built | 2026-10-06 | Advises, never acts (ADR 0006): offer advisor, terms checks, summaries, deal steps, briefing, pricing, "Who might want him?", drafts, Ask TransferX (⌘K). The analyst (`/ask`): 17 read-only, club-scoped tools, tables, charts, Excel, "Ask about this"; eval 71/72. Cache and rate limit are in memory |
| Valuation | Built, calibrated | 2026-10-17 | `market-v2` (multi-season, age and potential, form, contract, availability, comparables). Recomputed daily by the `stats-worker`. Calibrated on 2026-10-17 against production fees: within ±25% of the fee for 31% of transfers (was 12%), median bias −9% (was −64%); the market-rate ceiling binds for 33% of players (was 53%) ([calibration](./feature_spec/valuation/model.md#calibration-archetypes-not-a-backtest)). `market-v3` (built 2026-11-10, **switched off**: `VALUATION_FEE_ANCHOR_ENABLED=false`, so rows are still computed and labelled `market-v2`) adds the last-fee anchor: the player's own last fee, restated to today and adjusted, as a visible driver bounded to ×0.70–1.60 ([model](./feature_spec/valuation/model.md#last-fee-anchor--stage-g2-market-v3)). Staff-entered fees are `player_transfers` rows with `vendor = 'manual'` (migration `0114`), managed from Admin → player → Transfer fees, audited and recomputed at once; within 60 days of the vendor's figure for the same move the staff row wins, and it survives the vendor refresh. The last-fee backtest and outcome report are written but **not yet run against production**, so `market-v3` has no production calibration numbers yet; players without a fee are valued as `market-v2`. Each player's last transfer fee has shown beside the value since 2026-11-02 (player page, market rows, Lite). |
| Data from API-Football | Built | 2026-10-12 | Admin-triggered syncs plus the scheduled refresh (17:00 and 22:00 UK): stats (with each competition's name and logos, fixed 2026-10-12), injuries, ratings for new matches, form; follows each competition's current season. Production refreshes all 11 competitions in `world_leagues` |
| Transfer windows | Built | 2026-11-07 | Per country (`TransferWindow.country`; none means every club), each with a source link and the date it was checked. Offers, listings, bids and signings run all year; a transfer between two clubs completes only while the buying club's window is open (free agents and pre-contracts don't wait); both clubs are told when it opens; the completion deadline restarts then. Admin → Transfer Windows warns about countries with nothing set up for six months. No official feed: admins enter the dates (product ADR 0010) |
| Deadline day | Built | 2026-12-19 | `/deadline` (Lite or full app, by the person's mode): every open offer and deal against the buying club's country window close (including outgoing sales against the buyer's window), with the next step, whose move, steps left and an "at risk" flag (under 6 hours per step). Banner on the Lite home and dashboard in the last 72 hours; pushes at 24, 6 and 2 hours |
| Real-world moves | Built | 2026-10-21 | Contracted players whose API-Football club differs from their TransferX registration: a "Moved in real life" note on the player page, and Admin → Real-world moves to apply (bulk, with a reason; offers and listings close, contract moves, no money) or dismiss; the club gets one notification listing its moved players. Transfer histories refresh nightly. Never automatic ([product ADR 0009](./product/decisions/0009-real-world-moves-flagged-applied-by-staff.md)). Since 2026-10-21 TransferX's own deals count: games before a TransferX move are ignored, a player playing on for the club TransferX moved him from is shown to staff only and can't be applied, and an open deal for a player who has moved can't complete until staff confirm his registration or collapse the deal and apply the move in one step. On dev data: 204 of 680 contracted players |
| Monitoring and admin | Built | 2026-12-19 | Admin panel with every change audited and a reason; staff sidebar includes Bring them in and Contact requests; club staff management supports all five roles and soft-deactivates removed staff; audited club ownership transfer; deals pipeline and health checks cover `AGENT_NEGOTIATION` and `PERSONAL_TERMS`; staff tools for a stuck deal (move on, record paperwork or the medical, move the completion deadline, complete, collapse; each with a reason both clubs see); audit log page; read-only "view as this club"; Admin Jobs (runs, steps, live logs, Run refresh now), Errors (grouped issues from API, worker and browsers), Health (services, requests, jobs, integrity). Slack alerts once the webhook is set |
| Accounts and privacy | Built | 2026-12-19 | Sign-in by email or username; unified password policy (8 chars, <=72 UTF-8 bytes) across all paths; sessions and signed-in devices with "sign out everywhere" and automatic revocation on password change; self-service forgot-password flow and one-time reset links; first-message WebSocket auth (no tokens in URLs) with session-end disconnect; GDPR export and account deletion; invitation-only accounts |
| Money display | Built | 2026-10-04 | Amounts in pounds; a chosen EUR or USD adds an estimate at the ECB rate |
| Marketing page | Built | 2026-12-12 | TransferEx's public page at `/` (signed out) and `/welcome`, with a demo and contact form stored in `contact_requests`, an admin list, a yearly purge and a placeholder `/privacy`. For internal demos: the copy lines ahead of the product are in [its spec's §16](./feature_spec/marketing-page/README.md) |
| Frontend | Built | 2026-11-11 | The design system ([`design-system/`](./design-system/README.md)) across every screen, light and dark, responsive to 375px; one type scale (seven roles, 13px floor) and colour roles, enforced by `designSystem.test.ts` with an empty allowlist ([`type-and-colour`](./feature_spec/type-and-colour/README.md)); compact sidebar and squad table; `tsc -b` at 0 errors; browser errors reported to Admin → Errors |
| Demo data | Built | 2026-10-11 | 20 Premier League clubs, agents for every contracted player, deals at every stage (`seed_demo.py`, phase 1), mock contract end dates. Railway checked by read-only queries: every repair script applied |
| Demo mode | Built | 2026-11-13 | Demo runs with a change journal and reset (with the "changed since" safety check), house clubs (unused clubs only), play-as tabs, Admin → Demo, 14-day auto-reset; an open run's deals and test transfers (`deals.is_test`, marked in Admin → Deals) are left out of valuations, comparable transfers and Recent Transfers. Off unless `DEMO_ENABLED` ([spec](./feature_spec/demo-mode.md)). House clubs answer offers and do their side of a deal on their own, by personality, straight away or after a few minutes. They also bid for players a tester lists and buy them through to completion, and sometimes bid as rivals when the tester buys. A tester can make a house club accept, counter or reject now from the offer page, and make the other side's next move on a deal ("Make them move now"). The player's agent negotiates commission counters and asks for personal terms, and the player's side answers the club's terms; agents and players answer unless someone is signed in as them (last two hours). House clubs answer enquiries and reminders; automatic reminders skip demo transactions. A deal outside a demo can be adopted into one (2026-11-14). |
| Deployment | Built | 2026-10-11 | Railway (`backend`, `frontend`, `Postgres`, `stats-worker`), deploying `main` automatically, at migration `0100`. A demo environment, not production ([operations](./operations/environments-and-deployment.md)) |

## Known gaps

Each item was checked against the code on 2026-10-11 unless it says otherwise.

**Security and trust**
- **Two-factor sign-in** isn't built (deferred in the Q4 plan).
- **Verification:** unverified agents cannot create players via CSV roster import or auto-verify invited players, and club invitations mark clubs verified, but club verification still doesn't gate trading actions.
- **Shared password on Railway:** every Railway account shares one password. Acceptable for a demo, not for real clubs.

**Operations**
- **No email on Railway:** there's no SMTP, so invitations, digests and reset links aren't emailed there.
- **Slack:** `SLACK_WEBHOOK_URL` isn't set yet, so there are no run messages or alerts.
- **Phone test:** the real-phone notification test (Phase 0) hasn't been done.
- **AI state in memory:** the assistant's cache and rate limit live in memory. They need a shared store before running more than one API process.

**Product and data**
- **Valuation, after calibration:** small fees (under £5m) are over-predicted and £25m+ fees still under; smaller leagues' coefficients look low but rest on 2–4 transfers each. Needs more fees to fit.
- **`market-v3` is off until it is backtested:** the last-fee anchor ships behind `VALUATION_FEE_ANCHOR_ENABLED` (default `false`) because no production `DATABASE_URL` was available to the build, so it has never been checked against a real fee. Turn it on only after the run below has been reviewed. `scripts/valuation_backtest.py` and `scripts/valuation_outcome_report.py` are written and read-only; run them against production and fill the comparison table in the [model spec](./feature_spec/valuation/model.md#calibration-archetypes-not-a-backtest).
- **Contract end dates are mock data** for demos.
- **Money not moved:** add-on and clause payments are tracked by status only. Present-value figures on instalments aren't shown (no discount rate).
- **Not built:**
  - the injury risk score (`injury-availability-risk-profile.md`);
  - demo scenarios M1–M4 and S1–S2;
  - analyst Phase C (reminders and saved questions);
  - the rest of Phase 2 of the Q4 plan (registration, the medical), and Phases 4 and 5.
- **Anti-sniping** settings exist but aren't used.
- **Lite can't make loan offers** (a to-do, [Lite spec](./feature_spec/lite-mode/README.md#to-do)). Its bid card is permanent only, so a player listed for loan only gets a permanent bid from Lite, which is refused.

**Left over from the August demo audit** (the audit was removed on 2026-10-11; these were still open)
- A "Rumors coming soon" placeholder on the public transfers page.
- `console.log` / `console.error` at sign-in and in the API client.
- **Not re-checked since August:**
  - list pages showing an empty state when the backend is down;
  - no WebSocket reconnect indicator;
  - the player profile save giving no error feedback.

## Test totals

As of 2026-11-11:

- **Backend:** 951 passed (full suite, SQLite; run 2026-11-12, with move reminders).
- **Frontend:** vitest 484 passed (66 files), including the design-system guard and contrast tests.
- **Lint:** not run; the repo has no eslint.

- **Type check:** `tsc -b` has 0 errors.

## Related documents

- [`CHANGELOG.md`](./CHANGELOG.md): history
- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): master index
- [`product/roadmap.md`](./product/roadmap.md): the plan
