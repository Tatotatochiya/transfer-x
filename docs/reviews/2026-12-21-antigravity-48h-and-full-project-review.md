---
title: "Review of the last 48 hours (Antigravity) and the whole project, 21 December 2026"
last_updated: 2026-12-21
status: Active
owner: "TODO — assign a Product Owner"
---

# Review: the last 48 hours, and the project as a whole

Reviewed on 21 December 2026 against `main` at `0337843` (PR #121 merged). It covers:

- the 73 commits made between 19 December 15:00 and 20 December 22:45, PRs #108 to #121, written by Antigravity (Gemini models);
- the project as a whole, from four seats: **the end user** (a sporting director, a transfer manager, finance, a scout, an agent, a player), **the business**, **football** (how real transfers work), and **engineering** (bugs, security, performance).

Nothing in the code was changed. This document is the only file added.

## Contents

1. [How to read this document](#1-how-to-read-this-document)
2. [Summary](#2-summary)
3. [Finding tracker](#3-finding-tracker): every finding on one table, with a column for your decision
4. [What the last 48 hours did well](#4-what-the-last-48-hours-did-well)
5. [The 48 hours, PR by PR](#5-the-48-hours-pr-by-pr)
6. [Findings in detail](#6-findings-in-detail)
7. [Test results](#7-test-results)
8. [Through each stakeholder's eyes](#8-through-each-stakeholders-eyes)
9. [Recommended order of work](#9-recommended-order-of-work)
10. [How this was checked](#10-how-this-was-checked)

---

## 1. How to read this document

Every finding has an ID (`TX-01` …) and a line of tags.

**Severity**

| Tag | Meaning |
|---|---|
| `P0` | Blocker. Fix before a real club uses TransferEx, or before more features are built on top |
| `P1` | High. Fix in the next round of work |
| `P2` | Medium. Fix soon; it hurts, but it isn't dangerous yet |
| `P3` | Low. Tidy-up, or a note for later |

**Lens:** who it hurts.

| Tag | Meaning |
|---|---|
| `user` | Someone using the app gets a wrong, confusing or broken result |
| `business` | Commercial, legal, governance or pricing |
| `football` | Doesn't match how transfers, loans, agents or regulations really work |
| `privacy` | Confidential data reaches someone who shouldn't see it |
| `security` | Accounts, sessions, attack surface |
| `money` | Budgets, approvals and reconciliation |
| `performance` | Slow or won't scale |
| `engineering` | Code health, tests, maintainability |
| `process` | How work gets planned, reviewed and merged |
| `ops` | Running it in production |

**Origin:** when the problem came in.

| Tag | Meaning |
|---|---|
| `new` | Introduced in the last 48 hours |
| `partial` | The last 48 hours set out to fix it and left a gap |
| `old` | There before the last 48 hours, not raised until now |
| `still-open` | Raised in the [15 November review](./2026-11-15-product-and-readiness-review.md) or the [17 November fix spec](./2026-11-17-code-review-fix-spec.md), and still open |

**Confidence:** how sure the finding is.

| Tag | Meaning |
|---|---|
| `confirmed` | Follows directly from the code as written, with the file and line given |
| `likely` | The code path exists, but the outcome depends on timing or data that wasn't reproduced |
| `verify` | A regulatory or legal point. Check it with someone qualified before acting on it |

Line numbers refer to the code at `0337843`.

---

## 2. Summary

**The verdict.** Antigravity did a large amount of real, mostly well-aimed work in 48 hours: about 15,000 lines across 381 files, 14 PRs, and 1,188 backend tests. The confidentiality, approvals and transfer-realism work (P0 to P2) closed many genuine holes, and the new tests for it are good. But:

1. **Some of the fixes are partial.** Undisclosed fees, the selling club's view of personal terms, and staff moving between clubs each still leak confidential data by another route (TX-01 to TX-03).
2. **The speed outran review.** 73 commits went in over two days. PRs were merged within minutes of being opened, and `main` has no branch protection. CI runs only 21 of the 113 backend test files: the full suite has **17 failures and 6 errors on `main`**, and nobody knew (TX-14, [section 7](#7-test-results)).
3. **Product and regulatory decisions were made without you.** The five product decisions D1 to D5 were "locked in" using Antigravity's own defaults. Football rules were coded from memory, and at least one looks wrong: a "final 30 days" rule for pre-contracts between two English clubs (TX-09). None of the P0 to P4 work has a feature spec or a decision record, which `AGENTS.md` requires (TX-15).

**The ten things that matter most:**

| # | ID | Finding |
|---|---|---|
| 1 | TX-01 | Fees marked "undisclosed" are still shown to every club: on the player page, in the AI's answers, and in deal summaries |
| 2 | TX-02 | The selling club can see the player's new wage, signing bonus and contract length with the buying club |
| 3 | TX-03 | A staff member who moves to a rival club keeps every notification from their old club, with fees and player names |
| 4 | TX-04 | Medical notes are visible to the selling club and to every scout and read-only user at both clubs |
| 5 | TX-14 | 23 backend tests fail or error on `main` and CI doesn't run them. Some of the rules they protect are now untested |
| 6 | TX-05 | Sign-in has no limit on password guesses, no two-factor, and a 30-day session token kept in browser storage |
| 7 | TX-08 | A seller's "Retract counter…" actually ends the buyer's offer and releases their budget |
| 8 | TX-13 | Nothing stops a player having two live deals at once. The new parallel pre-contract approaches make this reachable |
| 9 | TX-10 | The approval screen shows "£0 left" when approving would overspend by millions |
| 10 | TX-09 | The pre-contract rule for two English clubs looks invented and needs checking with a regulations expert |

**What to do first:** stop and stabilise before building more ([section 9](#9-recommended-order-of-work)):

- Fix the four leaks (TX-01 to TX-04).
- Make CI run the whole suite and protect `main` (TX-14).
- Confirm D1 to D5 and the football rules yourself (TX-09, TX-15).

None of this is new product design.

---

## 3. Finding tracker

Mark the last column as you go: **F** fix, **D** defer, **W** won't fix, **?** discuss.

| ID | Sev | Finding | Lens | Origin | Conf. | Decision |
|---|---|---|---|---|---|---|
| [TX-01](#tx-01) | P0 | Undisclosed fees still leak through last-fee, the AI and deal summaries | privacy, football | partial | confirmed | fixed in stage 2 |
| [TX-02](#tx-02) | P0 | Selling club sees the player's personal terms with the buyer | privacy, football | partial | confirmed | fixed in stage 2 |
| [TX-03](#tx-03) | P0 | Staff who move clubs keep their old club's notifications | privacy, security | new | confirmed | fixed in stage 2 |
| [TX-04](#tx-04) | P0 | Medical notes visible to the seller and to all staff | privacy, business | old | confirmed | fixed in stage 2 (view audit open) |
| [TX-05](#tx-05) | P0 | Sign-in: no throttle, no 2FA, long-lived token in browser storage | security | still-open | confirmed | fixed in stage 4 (refresh-token cookie deferred until a custom domain) |
| [TX-06](#tx-06) | P0 | Deal documents still saved on the container's disk | ops | still-open | confirmed | fixed in stage 4 (Postgres) |
| [TX-07](#tx-07) | P0 | No terms of service, privacy policy or data agreement | business | still-open | confirmed | ☐ |
| [TX-08](#tx-08) | P1 | "Retract counter" ends the whole offer | user, money | new | confirmed | fixed in stage 3 |
| [TX-09](#tx-09) | P1 | Domestic English pre-contract rule looks wrong; matching on country text | football | new | verify | ☐ |
| [TX-10](#tx-10) | P1 | Approval sheet hides an overspend as "£0 left" | money, user | new | confirmed | fixed in stage 3 |
| [TX-11](#tx-11) | P1 | Finance role can approve but is never told about approvals | user, business | new | confirmed | fixed in stage 3 |
| [TX-12](#tx-12) | P1 | Whoever spends can also set the budget; approvals only apply to one role | business, money | old | confirmed | ☐ |
| [TX-13](#tx-13) | P1 | A player can have two live deals at once | money, football | new | likely | fixed in stage 4 |
| [TX-14](#tx-14) | P1 | CI runs 21 of 113 test files; 23 tests broken on `main`; `main` unprotected | process, engineering | new | confirmed | fixed in stage 1 (branch protection declined, 2026-12-21) |
| [TX-15](#tx-15) | P1 | P0 to P4 shipped with no spec or ADR; D1 to D5 decided by defaults | process, business | new | confirmed | ☐ |
| [TX-16](#tx-16) | P1 | Live updates stop on a tab left open for an hour | user | new | confirmed | fixed in stage 3 |
| [TX-17](#tx-17) | P1 | Confirmed deals can't be cancelled in the app | user, football | new | confirmed | fixed in stage 4 |
| [TX-18](#tx-18) | P2 | Scouts and read-only users see the club's full finances | privacy, business | old | confirmed | ☐ |
| [TX-19](#tx-19) | P2 | Either club can publish a fee on its own; fees are public by default | football, business | new | confirmed | ☐ |
| [TX-20](#tx-20) | P2 | The squad page runs hundreds of queries per page | performance | old | confirmed | fixed in stage 5 |
| [TX-21](#tx-21) | P2 | Market list paging can repeat or skip players | performance, user | old | confirmed | fixed in stage 5 |
| [TX-22](#tx-22) | P2 | `/sales` loads every listing to apply exclusions | performance | new | confirmed | fixed in stage 5 (paged by id; the league rule stays in Python) |
| [TX-23](#tx-23) | P2 | Real-world loans: no spec, and an inbound loan's end can create a "free agent" | football, money | new | likely | partly fixed in stage 5 (loan end, parent club, contract end, spec; inbound wage and bulk terms still open) |
| [TX-24](#tx-24) | P2 | Background jobs and in-memory state live in the web process | ops | old | confirmed | partly fixed in stage 4 (WebSocket list and AI history still in memory) |
| [TX-25](#tx-25) | P2 | Lite double-send race; wrong notification types | user, engineering | new | likely | fixed in stage 3 |
| [TX-26](#tx-26) | P2 | Agent commission doesn't follow FIFA's agent regulations | football | new | verify | ☐ |
| [TX-27](#tx-27) | P2 | Finance model is too simple for a real club | business, football, money | old | confirmed | ☐ |
| [TX-28](#tx-28) | P2 | Emails hide amounts in the subject only; existing users still get amounts in pushes | privacy | partial | confirmed | fixed in stage 5 |
| [TX-29](#tx-29) | P2 | Loans may run 18 months; FIFA's limit is one year, and loan counts aren't enforced | football | old | verify | ☐ |
| [TX-30](#tx-30) | P3 | Player ledger uses the old private-player rule | user | partial | confirmed | fixed in stage 5 |
| [TX-31](#tx-31) | P3 | Stats batch endpoints have no sign-in and no size limit | security, performance | old | confirmed | fixed in stage 5 (cap 200; visibility-filtered, sign-in not required for public players) |
| [TX-32](#tx-32) | P3 | A role helper returns "OWNER" for someone with no club | engineering, security | old | confirmed | fixed in stage 5 |
| [TX-33](#tx-33) | P3 | Commitments list stops at 200 deals | money | new | confirmed | fixed in stage 5 |
| [TX-34](#tx-34) | P3 | The low-bid guard is weak | football | new | confirmed | waiting for a sporting director's view |
| [TX-35](#tx-35) | P3 | Docs have drifted from the code | process | new | confirmed | fixed in stage 5 |
| [TX-36](#tx-36) | P2 | Nothing regulatory: TMS/ITC, work permits, solidarity, training compensation | football, business | still-open | confirmed | ☐ |
| [TX-37](#tx-37) | P1 | The business is still undecided: vision, market, pricing | business | still-open | confirmed | ☐ |
| [TX-38](#tx-38) | P2 | The AI's price guide still takes 30% off a short contract; AI search doesn't | money, football | partial | confirmed | fixed in stage 3 |
| [TX-39](#tx-39) | P3 | A club's real-world team counted its loanees and broke ties by row order | football, engineering | old | confirmed | fixed in stage 1 |

---

## 4. What the last 48 hours did well

Credit where it's due. These are real improvements and should be kept:

- **Approvals can't be bypassed any more.**
  - Buyer counters, raised offers and release-clause triggers now go through approvals (P0.4).
  - `approve_and_execute` locks the approval row and runs inside a savepoint (`backend/app/approvals/service.py`), so two approvers can't execute the same request and a failure can't leave half a transfer.
- **Money reconciles better.**
  - Unpaid instalments stay "committed" until each is paid.
  - Instalments must add up to the fee (`backend/app/offers/service.py:94`).
  - Clause states only move forward.
  - Sell-on alerts go to the right club.
  - Loan conversions check affordability.
- **Many confidentiality holes closed.** Live deals are redacted for non-participants, and the player-scoped order book needs sign-in. Lite email links stop tracking an offer once used, and the player is no longer pinged about unsolicited club-to-club offers (P0.1, P0.3).
- **Security basics.**
  - The WebSocket token is no longer in the URL.
  - Changing a password signs out other sessions.
  - Self-service password reset.
  - Upload limits.
  - Bounded AI inputs, with chat history kept on the server.
  - A CI workflow on Postgres.
- **Transfer realism.**
  - Offers must be addressed to the club that owns the player.
  - Loans no longer rank against permanent fees.
  - The empty Agreement stage is gone for new deals (D4).
  - Clubs can no longer collapse a Confirmed deal on their own (D3).
  - Deadline day uses the *buyer's* window for outgoing sales, which matches FIFA's rules.
  - Pre-contracts complete on the contract's expiry date.
- **Roles.**
  - A Finance role (D5).
  - Removed staff are deactivated rather than deleted, with sessions revoked.
  - AI tools are scoped to the user's role.
  - Lite defaults only for decision-makers.
- **Performance.** The default `/players/market` query is about 12 times faster (PR #116).
- **Canonical club routing and real-world arrivals.** These have a spec and an ADR (0009). Arrivals are flagged for staff, not applied automatically.
- **Tests.** Every P-slice added a focused test file (`test_p0_*` … `test_p4_*`). They're readable and test the right things.

---

## 5. The 48 hours, PR by PR

| PR | What it did | Verdict | Findings |
|---|---|---|---|
| #108 P0.1–P0.4 | Confidentiality leaks; agent onboarding and mandates; public leaks; approval bypasses and money reconciliation | Good, the strongest PR of the set | TX-30, TX-33 |
| #109 P0.5, P1.1 | Auth, WebSocket, AI inputs, uploads, CI; offers cleanup, order books, exclusions, enquiry handoff | Good intent, several gaps | TX-02, TX-08, TX-16, TX-22, TX-34 |
| #110 P1.2–P1.5 | Pre-contracts, free agents and release clauses; agent commission; deal stages; finance and approvals screens | Mixed. The rules are coded from memory | TX-09, TX-10, TX-13, TX-17, TX-26 |
| #111 D1, P2.1–P2.3 | Members-only market and undisclosed fees; player portal; Finance role, ownership handover and staff mobility; admin | Mixed. New leaks introduced | TX-01, TX-03, TX-11, TX-12, TX-19 |
| #112 P3.1–P4.2 | Lite safety, AI pricing and tool scoping, notification tiers, board and scouting fixes, removed rumours/auction UI | Good, with small issues | TX-25, TX-28 |
| #113 | Brand unified to "TransferEx"; tighter marketing page | Fine. It broke two tests nobody noticed | TX-14 |
| #114 | UI/UX overhaul, mobile shell, visual polish (with a spec) | Lighter review. Looks consistent; design-system test passes in CI | — |
| #115 | Nav tint, Buy/Sell pills | Fine | — |
| #116 | `/players/market` performance | Good. Paging order is still unstable | TX-21 |
| #117 | Feedback fixes: fixtures lookup, notifications layout, shortlists, full-name search | Fine | — |
| #118 | Canonical club routing, real-world arrivals (spec and ADR) | Good | — |
| #119 | Real-world loans, single and bulk | Rushed: no spec, no changelog entry, merged 14 minutes after opening | TX-23 |
| #120 | Marketing "Vision & Principles" | Fine | — |
| #121 | "Viewing" on the current offer in the order book | Fine | — |

**Earlier findings that are still open.** These were reported for P0.5 and P1.1 earlier in this session, and all remain: TX-02 (order book wage), TX-08, TX-16 and TX-22.

---

## 6. Findings in detail

### P0: blockers

<a id="tx-01"></a>
#### TX-01. Undisclosed fees still leak
`P0` `privacy` `football` `partial` `confirmed`

**What.** D1 added `Deal.fee_undisclosed`. It is honoured only on the `/transfers` feed and in transfer analytics (`backend/app/deals/router.py`, `_to_transfer_activity_item`). Every other place that reads a completed deal's fee ignores it:

- **The player's "last fee"**, shown "wherever a price is" (`backend/app/players/last_fee.py:130-138`). It reaches:
  - the player ledger, which is open to signed-out visitors for public players (`backend/app/players/router.py:770`);
  - shortlists;
  - the market grid.
- **AI comparable transfers** (`backend/app/ai/assist.py:1181-1191`) and the analyst's recent-transfers tool (`backend/app/ai/analyst/tools_b.py:211`).
- **The deal summary on the player, sale and squad pages.** `active_deal_stub_for_viewer` returns everything, `agreed_fee` included, for a completed deal (`backend/app/deals/service.py`; `backend/app/players/schemas.py:118`).
- **The real-world-move payload** (`backend/app/players/real_world.py:286`).
- **The valuation model's last-fee anchor** (`backend/app/valuation/features_v2.py:421`). This only reaches other clubs indirectly, through the model's figure.

**Why it matters.** Clubs agree "undisclosed" with each other for a reason, often at the player's or the selling club's request. If TransferEx shows the number anyway, it breaks the agreement between the two clubs.

**Recommendation.** Route every read of a completed deal's fee through one helper that returns `None` when the fee is undisclosed, unless the viewer is a party or staff. Exclude undisclosed deals from AI comparables, or show them as "undisclosed". Add one test per surface.

<a id="tx-02"></a>
#### TX-02. The selling club sees the player's personal terms
`P0` `privacy` `football` `partial` `confirmed`

**What.** D2 says personal terms are agreed between the buying club and the player, not between the clubs. P1.1 hid the wage on the offer page only. The selling club still gets:

- `personal_terms`, with wage, signing bonus and contract length, inside `GET /deals/{id}` (`backend/app/deals/router.py:176`, built at `:819`);
- `GET /deals/{id}/personal-terms` for any participant (`:839`);
- every personal-terms negotiation round through `term_proposals` (`:1298`, `kinds=["PERSONAL_TERMS"]`);
- `agreed_wage_weekly` on the deal (`:190`);
- the buyers' wages in its order book (`backend/app/offers/service.py:1463`, `wage_weekly=offer.wage_weekly`).

The API also still accepts and reserves a wage on permanent offers and buyer counters (`backend/app/offers/schemas.py:62`, `:111`). Only the form dropped the field.

**Why it matters.** A player's new wage is between the player, his agent and the buying club. The selling club has no right to it. A selling club that also bids for the player's replacement could use it against him.

**Recommendation.** Redact personal terms, their proposals and `agreed_wage_weekly` for the selling club in the deal response, exactly as commission is already hidden from it (`_build_deal_response`, `hide_commission`). Drop `wage_weekly` from `OrderBookEntry`. Reject wage and contract fields on permanent offers at the schema.

<a id="tx-03"></a>
#### TX-03. Staff who move clubs keep their old club's notifications
`P0` `privacy` `security` `new` `confirmed`

**What.** P2.2 lets a removed staff member be invited to a new club. `accept_staff_invitation` reactivates the *same* user row (`backend/app/clubs/service.py:666`). Notifications are scoped only by user (`backend/app/notifications/service.py:186`), so the person can still read, at the rival club, everything their old club sent them: offers, fees, players and deal links. `remove_club_staff` (`:707`) revokes sessions, but it keeps notifications and push devices.

**Why it matters.** Staff move between clubs all the time. This hands a rival club its competitor's transfer history.

**Recommendation.** When staff are removed, delete or archive their notifications and push subscriptions, or add `club_id` to notifications and filter on the current membership. Re-check anything else tied to the user rather than the club: saved AI conversations, email digests and drafts.

<a id="tx-04"></a>
#### TX-04. Medical notes are visible to too many people
`P0` `privacy` `business` `old` `confirmed`

**What.** `GET /deals/{id}/medical-check` returns the medical's free-text `notes` to any deal participant (`backend/app/deals/router.py:743`; `backend/app/deals/schemas.py:155`). "Participant" includes the selling club and every staff role at both clubs, scouts and read-only users included (`backend/app/deals/room_service.py:53`).

**Why it matters.** Medical data is "special category" data under UK and EU GDPR. In practice the buying club runs the medical and the selling club learns at most "passed" or "failed".

**Recommendation.** Give the selling club and agents the status only. Give notes to the buying club's owner, sporting director and the player. Record each view in the audit log.

<a id="tx-05"></a>
#### TX-05. Sign-in is weak for the money involved
`P0` `security` `still-open` `confirmed`

**What.** This was raised on 15 November, and the core of it is unchanged:

- `POST /auth/login` has no throttle or lockout (`backend/app/auth/router.py:128`). Only password reset is rate-limited, and that limit is in memory.
- Signing in by username, meaning the part of the email before "@", makes guessing easier. The message "More than one account uses that username" confirms which usernames exist.
- The 30-day refresh token is kept in `localStorage` (`frontend/src/lib/api.ts:127`), so any script injection on the site can take a month-long session.
- There is no two-factor sign-in.

**Recommendation.**
- Throttle sign-in by account and by address.
- Drop username sign-in, or make its error generic.
- Move the refresh token to an HttpOnly, SameSite cookie.
- Require two-factor (TOTP) for anyone who can approve, accept or complete.

<a id="tx-06"></a>
#### TX-06. Deal documents are still saved on the container's disk
`P0` `ops` `still-open` `confirmed`

`save_attachment_bytes` writes under the backend's own uploads folder (`backend/app/deals/room_service.py:373`). Railway has a persistent volume for Postgres only, so signed terms and other documents are lost on every deploy. This was blocker #2 on 15 November and is still listed under "ops items" in the handover.

**Recommendation.** Use object storage (S3, R2 or a Railway bucket) behind the two existing functions.

<a id="tx-07"></a>
#### TX-07. No terms of service, privacy policy or data agreement
`P0` `business` `still-open` `confirmed`

`docs/security-and-compliance/data-privacy-and-legal.md` still says there are none. A club's legal team won't sign up without them, and TransferEx handles medical data (TX-04) and confidential fees. A data processing agreement with the AI provider is also still listed as outstanding.

---

### P1: high

<a id="tx-08"></a>
#### TX-08. "Retract counter" ends the whole offer
`P1` `user` `money` `new` `confirmed`

**What.** P1.1 lets the seller withdraw when they made the last move, labelled "Retract counter…" with the confirmation "Retract your counter?" (`frontend/src/pages/offers/OfferDetailPage.tsx:214-218`). The backend `withdraw_offer` (`backend/app/offers/service.py:1322`) marks the offer **withdrawn** and releases the buyer's budget. So the buyer's bid is gone, not just the counter.

**Why it matters.** A sporting director who wants to soften a counter instead ends the talks, and the buyer sees the offer as withdrawn.

**Recommendation.** Decide which behaviour you want:

- **Make the label honest:** "End talks", with a reason.
- **Make "retract" real:** restore the buyer's previous terms and their turn.

The second option is the realistic one.

<a id="tx-09"></a>
#### TX-09. The domestic English pre-contract rule looks wrong
`P1` `football` `new` `verify`

**What.** `create_pre_contract_deal` allows a pre-contract between two English clubs only in the contract's final 30 days (`backend/app/players/service.py:223`). It matches clubs on the free-text `country`, lower-cased.

**Why it matters.**
- Public explainers say English clubs can't sign a pre-contract with a player at another English club at all. Cross-border pre-contracts are allowed in the final six months.
  - Sources: [Goal](https://www.goal.com/en/news/what-is-pre-contract-football-when-can-players-sign-them/blt5d41e839dacbcd34), [LawInSport](https://lawinsport.com/topics/blogs/mills-reeve/item/pre-contracts-in-football).
  - None of them quote the rulebook. The authority is the Premier League Handbook and the FA Rules.
- Welsh clubs in the English system are treated as cross-border. These include Cardiff, Swansea and Wrexham.
- "England", "ENG" and "United Kingdom" each resolve differently.

**Recommendation.**
- Have someone who knows the FA and Premier League rules confirm the domestic rule before clubs rely on it.
- Store each club's governing association as a code, not free text.
- Record each rule's source in `docs/product/workflows/`.

**Related.** The FIFA Article 18.3 written notice is sent as `NotificationType.OFFER_RECEIVED` (`backend/app/players/service.py:349`). It inherits that type's preferences, push tier and filters.

<a id="tx-10"></a>
#### TX-10. The approval sheet hides an overspend
`P1` `money` `user` `new` `confirmed`

**What.** `_compute_budget_after` returns `max(remaining − amount, 0)` (`backend/app/approvals/router.py:67`, `:90`). An approval that would leave the club £5m over budget shows "£0 left". It also mixes measures: the approval amount, which includes options and clauses, minus only the reserved transfer amount.

**Why it matters.** The approver is exactly the person who needs to see the shortfall. Execution would fail afterwards, but only after a decision made on a wrong number.

**Recommendation.** Return the signed figure and show a shortfall in red. Use the same reservation formula that `accept_offer` uses (`_offer_reservation`).

<a id="tx-11"></a>
#### TX-11. The Finance role can approve but is never told
`P1` `user` `business` `new` `confirmed`

**What.**
- D5 gave Finance `APPROVE_ACTIONS` (`backend/app/clubs/capabilities.py:49`).
- `_notify_approvers` only notifies the owner and sporting directors (`backend/app/approvals/service.py:95`). Approval requests expire after their time limit, so this can silently waste them.

**Recommendation.** Notify every role that holds `APPROVE_ACTIONS`, reading the capability matrix rather than naming roles.

<a id="tx-12"></a>
#### TX-12. Whoever spends can also set the budget
`P1` `business` `money` `old` `confirmed`

**What.**
- Approvals only ever apply to the Transfer Manager role (`backend/app/approvals/service.py:44`). An owner or sporting director never needs one.
- Sporting directors and Finance both hold `CLUB_ADMIN`, which includes editing club budgets (`backend/app/clubs/capabilities.py:36-53`). So a sporting director can raise the transfer budget and then spend it, with no second signature.

**Why it matters.** Boards and auditors expect segregation of duties: whoever spends can't also set the budget. That's how real clubs work: the board or CEO sets the budget.

**Recommendation.**
- Make budget edits owner-only, or owner plus Finance.
- Notify the owner of every budget change.
- Let a club set approval thresholds for sporting directors too.

<a id="tx-13"></a>
#### TX-13. A player can have two live deals at once
`P1` `money` `football` `new` `likely`

**What.**
- Only sales have a "one open per player" database rule (migration `0070`). Deals don't.
- P1.2 deliberately allows several open free-agent or pre-contract deals for one player until he agrees terms.
- `accept_offer` doesn't check for an existing open deal (`backend/app/offers/service.py:1018`).
- `_complete_deal` never collapses rival deals (`backend/app/deals/service.py:1291`).

So the current club can accept a paid January bid while a pre-contract deal for the same player is open, and both carry on.

**Why it matters.** Two completions could move the player twice, and money would be committed against a deal that can't happen.

**Recommendation.**
- Before accepting an offer or completing a deal, check for, and collapse or block, any other open deal.
- Add a partial unique index for "one deal past personal terms per player".
- Write a test for the January-bid-plus-pre-contract case.

<a id="tx-14"></a>
#### TX-14. CI runs a fraction of the tests; 23 are broken on `main`
`P1` `process` `engineering` `new` `confirmed`

**What.**
- CI runs 21 hand-picked test files (`.github/workflows/ci.yml:57-80`). The other 94 files never run, including `test_offers`, `test_deals`, `test_sales`, `test_loans`, `test_real_world` and `test_club_run_deals`.
- The full suite on `main` has **17 failures and 6 errors** ([section 7](#7-test-results)).
- `main` has no branch protection (GitHub API: "Branch not protected").
- PRs were merged within minutes of being opened. For example, #119 (about 870 lines) was opened at 21:45 and merged at 21:59.

**Why it matters.** Most failures are tests that weren't updated for intended changes. But that means the rules those tests guard are now unguarded: who may record a player's consent, signed-terms checks, and collapsed deals refusing changes (`test_club_run_deals.py`).

**Recommendation.**
- Run the whole suite in CI. Split it across parallel jobs if 13 minutes is too slow.
- Protect `main` so that CI must pass and a PR needs your approval.
- Fix or rewrite the 23 tests.
- Keep PRs to one slice each, small enough to read.

<a id="tx-15"></a>
#### TX-15. Big decisions shipped without a spec or a record
`P1` `process` `business` `new` `confirmed`

**What.**
- `AGENTS.md` says feature work follows a spec in `docs/feature_spec/`.
- P0 to P4 changed product rules with no spec and no ADR:
  - D1, members-only market;
  - D2, personal terms out of offers;
  - D3, no collapse after Confirmed;
  - D4, no Agreement stage;
  - D5, the Finance role;
  - pre-contract law;
  - the 25% low-bid rule;
  - the new commission model.
- The handover recorded D1 to D5 as "confirmed (recommended defaults)". In other words, Antigravity's own defaults.

**Recommendation.**
- Confirm or overturn D1 to D5 yourself.
- Write one short product ADR for each in `docs/product/decisions/`, so a future session doesn't reverse them by accident.
- Tell agents to stop and ask when a step needs a product or regulatory decision.

<a id="tx-16"></a>
#### TX-16. Live updates stop on a tab left open for an hour
`P1` `user` `new` `confirmed`

**What.**
- The server now rechecks the WebSocket session every 300 seconds. It closes with code 4001 once the 60-minute access token expires (`backend/app/ws/router.py:19`, `:88`).
- The client treats 4001 as "don't reconnect" (`frontend/src/hooks/useWebSocket.ts:114`).
- The client only refreshes its token after a failed request or on page load.

**Why it matters.** A sporting director watching an offer page on deadline day stops getting live updates without any sign.

**Recommendation.** On a 4001 close, refresh the token (`refreshAccessToken`) and reconnect once. Use a different close code for "session revoked", which shouldn't reconnect.

<a id="tx-17"></a>
#### TX-17. Confirmed deals can't be cancelled in the app
`P1` `user` `football` `new` `confirmed`

**What.** D3 blocks clubs from collapsing a Confirmed deal and says "contact TransferEx staff with a reason" (`backend/app/deals/service.py:1088`). There's no in-app way to do that. Separately, the pre-contract no-veto check that lets the current club cancel nothing is at `:1096`.

**Why it matters.** The rule is right: after both clubs sign, cancelling is a mutual termination. But there's no route to that termination: it's an email to support with nothing recorded on the deal.

**Recommendation.** Add a "request mutual cancellation" action:
- one club proposes it with a reason;
- the other club agrees;
- staff, or both clubs, confirm;
- every step is recorded in the audit log.

---

### P2: medium

<a id="tx-18"></a>
#### TX-18. Scouts and read-only users see the club's full finances
`P2` `privacy` `business` `old` `confirmed`

**What.**
- `GET /clubs/me` includes the club's finance, and `GET /clubs/me/commitments` lists every reservation (`backend/app/clubs/router.py:48`, `:646`).
- Both are open to any club member: "Viewing is not a capability" (`backend/app/clubs/capabilities.py:33`).
- The AI assistant, by contrast, now blocks scouts from its "money" tool (P3.2), so the two are inconsistent.

**Recommendation.** Make finance visible to the owner, sporting director, Finance and transfer manager only.

<a id="tx-19"></a>
#### TX-19. Either club can publish a fee on its own
`P2` `football` `business` `new` `confirmed`

**What.**
- `set_fee_visibility` lets either party switch a fee between disclosed and undisclosed at any time, alone (`backend/app/deals/service.py:2179`).
- The default is disclosed.
- The endpoint needs `DEAL_WRITE`, although the capability matrix says `FINANCE_WRITE` covers fee visibility, so Finance can't change it.

**Recommendation.**
- Default to undisclosed.
- Require both clubs to agree before a fee is disclosed.
- Fix the capability.

<a id="tx-20"></a>
#### TX-20. The squad page runs hundreds of queries
`P2` `performance` `old` `confirmed`

**What.** `GET /clubs/{id}/players` (`backend/app/clubs/router.py:503`) works out the viewer's club again for every player. It does this once in each of the two contract-visibility checks (`backend/app/players/service.py:843`, `:859`), and again in the live-deal check through `is_deal_participant`. That's about 6 to 9 queries per player, or 300 or more for a 50-player page.

**Recommendation.** Resolve the viewer's club and role once and pass them down. The same pattern probably exists in other list endpoints, so profile the slowest ones.

<a id="tx-21"></a>
#### TX-21. Market list paging can repeat or skip players
`P2` `performance` `user` `old` `confirmed`

**What.** `list_market_players` orders by one expression with no unique tiebreaker (`backend/app/players/service.py:687`). Free agents (price 0) and players without a valuation tie, and Postgres can return tied rows in any order. So page 2 can repeat or skip page 1's players.

**Recommendation.** Add `Player.id` as the last sort key.

<a id="tx-22"></a>
#### TX-22. `/sales` loads every listing to apply exclusions
`P2` `performance` `new` `confirmed`

With a viewer club, `list_sales` loads every matching listing, filters exclusions in Python and pages in memory (`backend/app/sales/service.py:257-264`). Move the exclusion check into SQL.

<a id="tx-23"></a>
#### TX-23. Real-world loans were rushed
`P2` `football` `money` `new` `likely`

**What.** PR #119 added recording real-world loans in three directions. It had no spec, no CHANGELOG or IMPLEMENTATION_STATUS entry, and was merged 14 minutes after opening. Risks:

- **Inbound loan (outside club → TransferEx club).** At the end of the loan, `end_loan` deactivates the loanee contract and runs `normalize_player_status` (`backend/app/loans/service.py`). If the player has no world team on record, he becomes a FREE_AGENT. That sends "player available" notifications to everyone, and any club could sign him for free.
- **Contract end.** `record_loan` doesn't check the loan's end date against the parent contract (`backend/app/players/real_world.py:748`), which the offer path does.
- **Wages.** Inbound loans get no wage, so the loanee's wage budget is understated.
- **Bulk loans.** The bulk action applies one end date and one wage split to up to 200 players.

**Recommendation.**
- Write the spec after the fact, covering the three directions and what happens at the end of each.
- Never make a player a free agent at the end of an inbound loan: send him back to his world team.
- Add the changelog entry.

<a id="tx-24"></a>
#### TX-24. Background jobs and in-memory state live in the web process
`P2` `ops` `old` `confirmed`

**What.**
- **Scheduled jobs in the web process.** APScheduler runs every job inside the web app (`backend/app/main.py:506`): offer and deal expiry, emails, pre-contract completion. During an overlapping deploy or with a second replica, every job runs twice.
- **In-memory state.** These only work with one process and are lost on restart:
  - the WebSocket session list;
  - AI conversation history (`backend/app/ai/analyst/agent.py:39`);
  - the password-reset rate limit (`backend/app/auth/router.py:215`).
- **Production settings.** `entrypoint.sh` starts uvicorn at `--log-level debug`. It prints "IMPORT FAILED" and carries on.

**Recommendation.**
- Move the scheduler to the `stats-worker`, or guard each job with a Postgres advisory lock.
- Move shared state to Postgres or Redis before scaling.
- Use info-level logging in production.

<a id="tx-25"></a>
#### TX-25. Lite double-send race; wrong notification types
`P2` `user` `engineering` `new` `likely`

**What.**
- The P3.1 conflict check in `hold` reads the held actions and then inserts a new one, with no lock or unique index (`backend/app/lite/held.py:157`). Two quick taps, or two devices, can both pass and send twice.
- A failed send is notified as `APPROVAL_DECIDED` (`:341`).
- The FIFA Article 18.3 notice is sent as `OFFER_RECEIVED` (TX-09).

**Why it matters.** Notification types drive preferences, push tiers, filters and emails, so the wrong type means the wrong rules apply.

**Recommendation.**
- Add a partial unique index on held actions per offer.
- Add proper types: `HELD_ACTION_FAILED` and `PRE_CONTRACT_NOTICE`.

<a id="tx-26"></a>
#### TX-26. Agent commission doesn't follow FIFA's agent regulations
`P2` `football` `new` `verify`

**What.**
- Commission is a percentage of the **transfer fee**, from 0 to 99.99% (`backend/app/deals/schemas.py`, `CommissionCounterRequest`).
- FIFA's Football Agent Regulations (2023) base the fee for the player's agent and the buying club's agent on the **player's pay**, and set caps. The selling club's agent fee is based on the transfer fee. Some of the caps are being challenged in court and may not be enforced everywhere.
- A request can carry both a percentage and a flat amount. The amount wins, and the percentage is stored anyway.

**Recommendation.**
- Model who the agent acts for (the player, the buying club, the selling club, or a dual role) and base the fee on the right figure.
- Warn, rather than block, above the FIFA caps.
- Store exactly one of percentage or amount.
- Confirm the current state of the caps first.

<a id="tx-27"></a>
#### TX-27. The finance model is too simple for a real club
`P2` `business` `football` `money` `old` `confirmed`

**What.**
- **Sale income.** All of it goes straight into the seller's transfer budget (`backend/app/deals/service.py:1413`, `:2392`). Real boards decide how much is reinvested.
- **Sell-on clauses.** The share owed to a former club is a notification only. It isn't deducted from the seller's income or tracked as a payable.
- **Seasons and windows.** Budgets have neither, so "spent" grows forever.
- **Currency.** Pounds only. Cross-border deals are often in euros.
- **Accounting.** No amortisation and no PSR/FFP view, which finance directors run every window.

**Recommendation.**
- Agree with a club's finance director which of these a pilot needs. Seasons and the reinvestment rate are the likely first two.
- Record the decision in an ADR.

<a id="tx-28"></a>
#### TX-28. Amounts are hidden in email subjects only
`P2` `privacy` `partial` `confirmed`

**What.**
- P3.3 scrubs amounts from email subjects (`backend/app/notifications/email.py:60`). The email body still shows them, and the first line of the body is what inbox and lock-screen previews display.
- The scrubbing pattern misses forms like "£15 million" and "GBP 15m".
- Migration `0127` changes only the default for new preference rows. Existing users still have amounts in their pushes.

**Recommendation.**
- Add a neutral preview line at the top of each email.
- Back-fill `push_hide_amounts = true` for users who never chose a setting.

<a id="tx-29"></a>
#### TX-29. Loan length and loan counts
`P2` `football` `old` `verify`

**What.**
- Offers allow loans of up to 18 months (`backend/app/offers/service.py:192`).
- FIFA's loan rules (Regulations on the Status and Transfer of Players, Article 10, since July 2022) say a loan lasts at least from one registration period to the next and at most one year. They also limit how many international loans a club can have in and out each season, with exemptions for younger and club-trained players.

**Recommendation.** Check the current figures, then cap loans at one year and warn when a club nears its loan limit.

<a id="tx-36"></a>
#### TX-36. Nothing regulatory
`P2` `football` `business` `still-open` `confirmed`

**What.** This was #8 on 15 November and is unchanged. None of the following exist in the code:

- FIFA TMS or the international transfer certificate;
- work permits (the UK's Governing Body Endorsement points system);
- solidarity payments (up to 5% of a transfer fee goes to the clubs that trained the player);
- training compensation;
- Article 19 for minors;
- homegrown and squad-size limits.

The "paperwork" stage is still a checklist of clicks.

**Recommendation.**
- Add the checklist items with owners and evidence uploads.
- Calculate solidarity on the deal page.
- Model a work-permit check for UK buyers.

These are what make the workflow credible to a club secretary.

---

### P3: low

<a id="tx-30"></a>
#### TX-30. The player ledger uses the old private-player rule
`P3` `user` `partial` `confirmed`

P0.3 added `_require_player_visible`, which lets the owning club and the player himself see a private player. The ledger endpoint still uses the old rule, where only the creator can see him (`backend/app/players/router.py:789`). So the owning club gets a 404 on its own player's ledger. Use the shared check.

<a id="tx-31"></a>
#### TX-31. Stats batch endpoints have no sign-in and no size limit
`P3` `security` `performance` `old` `confirmed`

`GET /players/stats/batch` and `/players/form/batch` take any number of IDs with no sign-in and no visibility filter (`backend/app/stats/router.py:37`, `:53`). Cap the list at around 100 IDs and require sign-in.

<a id="tx-32"></a>
#### TX-32. A role helper returns "OWNER" for someone with no club
`P3` `engineering` `security` `old` `confirmed`

`get_club_and_role_for_user` returns `(None, "OWNER")` when the user has no club (`backend/app/clubs/service.py:147-158`). It has 39 callers. Today each checks for a missing club first, but one that doesn't would grant owner rights. Return `None` instead.

<a id="tx-33"></a>
#### TX-33. The commitments list stops at 200 deals
`P3` `money` `new` `confirmed`

`get_commitments` reads deals with `page_size=200` (`backend/app/clubs/service.py`). This now includes completed deals with unpaid instalments, so a busy club's list will be short of the true committed total. Query unpaid instalments directly.

<a id="tx-34"></a>
#### TX-34. The low-bid guard is weak
`P3` `football` `new` `confirmed`

A bid of 25% of the asking price or reference value unlocks the view of rival bid levels (`is_serious_permanent_bid`). An empty response also tells a buyer their bid was under 25%. That's acceptable as a stopgap, but ask a sporting director what they'd expect.

<a id="tx-35"></a>
#### TX-35. Docs have drifted from the code
`P3` `process` `new` `confirmed`

- `PRODUCT_SPEC.md` says the migration head is `0127`; it's `0128`. Its `last_updated` is 13 November.
- The CHANGELOG puts new features under "Fixed".
- `SESSION_HANDOVER.md` lists a risk ("uncommitted handover") that's already resolved.
- Real-world loans aren't in the CHANGELOG (TX-23).
- The new rules (D1 to D5, pre-contracts, commission) aren't in `docs/product/workflows/`.

---

<a id="tx-37"></a>
### TX-37. The business is still undecided
`P1` `business` `still-open` `confirmed`

**What.**
- Vision, target market, pricing and packaging are still "TODO" (`docs/business/*.md`, 13 TODO markers).
- 48 hours of work went into realism and polish while the question that decides priorities is still open: who pays, and for what?
- The product also assumes men's football everywhere ("his club", 400+ uses in copy). If the women's game is in scope, that's a product decision to make, not a copy fix.

**Recommendation.** Decide this before the next big build. The 15 November review recommended leading with "deal workflow plus decision support for one club", which would make TX-36 (regulatory paperwork) and TX-27 (finance) the priority over more market features.

---

<a id="tx-38"></a>
### TX-38. The AI's price guide still takes 30% off a short contract
`P2` `money` `football` `partial` `confirmed`

Found while fixing the stage 1 tests.

**What.**
- P3.2 removed the extra 30% discount for a contract ending within a year, because the fee model already allows for it (`lite/service.py:_prices`). AI search uses that price.
- The AI's price guide still applies it (`ai/assist.py:1224`: `guide *= 0.7`, "reduced for his contract ending within 12 months").
- So the AI can quote two different prices for the same player, and the guide's is 30% lower than what Lite and AI search show.

**Recommendation.** Remove the second discount in `assist.py`, or use `player_prices` there too, so every surface quotes one price. Add a test that the two agree.

---

<a id="tx-39"></a>
### TX-39. A club's real-world team counted its loanees and broke ties by row order
`P3` `football` `engineering` `old` `confirmed` (fixed in stage 1)

Found by running the full suite on Postgres.

**What.** `real_world.club_teams` matches each club to an API-Football team by its squad's votes. Players on loan at the club voted for their parent club's team, and a tie went to whichever row the database returned first. On Postgres, an incoming loan to Tottenham went unseen (`test_record_loan_all_three_directions`), and a club's matched team could change between requests.

**Fix (stage 1).** Loanees don't vote, and a tie goes to the team named like the club, then the lowest team id. Covered by `test_a_clubs_team_ignores_its_loanees_and_breaks_ties_the_same_way`.

---

## 7. Test results

Run locally on 21 December against `0337843`:

| Check | Result |
|---|---|
| Backend, full suite (local Docker, Postgres) | **1,165 passed, 17 failed, 6 errors** in 13 min 20 s |
| Frontend `tsc -b` | 0 errors |
| Frontend Vitest | Not run locally. CI ran the whole Vitest suite on PR #121 and passed |
| GitHub Actions | Green on every PR, because it runs only 21 backend files |

**Why the 23 fail**, from re-running each file:

| Tests | Cause | Kind |
|---|---|---|
| `test_club_run_deals.py` (6), `test_demo_house.py` (1), `test_review_fixes_access_terms.py` (6 errors) | They still expect deals to start at AGREEMENT. D4 now starts them at PERSONAL_TERMS. Fixtures fail with `KeyError: 'stage'` or "Personal terms have not been set yet" | Stale test; the rules they cover (who may record consent, signed-terms checks) are now untested |
| `test_optional_auth.py` (1) | Expects a signed-out visitor to read `/sales/{id}`. D1 made it members-only | Stale test |
| `test_term_counters.py` (1) | Expects 400. P1.3 changed it to 403 | Stale test |
| `test_admin_fixes.py` (1), `test_direct_signing.py` (1) | Expect "transferx" in a filename or a message. The brand changed to TransferEx | Stale test |
| `test_ai_player_search.py` (1) | Expects £4.2m "contract ending", gets £6.0m "model" | **Needs triage.** Probably P3.2's "remove double discount", but check it's intended |
| `test_demo.py` (2), `test_demo_adopt.py` (2) | Demo can't adopt deals, and a demo transfer shows up where it shouldn't | **Needs triage.** Possibly P3.3's demo guardrails or D1 |
| `test_push_phase4.py` (1) | Morning summary contents differ | **Needs triage.** Possibly P3.3's tiers |

---

## 8. Through each stakeholder's eyes

**Sporting director.**
- **Good:** Lite is the default, deadline day is per window, Confirmed deals can't be pulled, and approvals are fast.
- **Hurts:**
  - "Retract counter" ends the talks (TX-08).
  - The live page goes quiet after an hour (TX-16).
  - Cancelling a confirmed deal needs an email to support (TX-17).
  - The approval sheet says £0 left when the club would be millions over (TX-10).

**Transfer manager.** Approvals now cover counters and raises, which is good. They can't act on a release clause without approval, which is right.

**Finance.**
- **Good:** finally a role of their own.
- **Hurts:**
  - Never told about the approvals they can decide (TX-11).
  - Can't change fee visibility (TX-19).
  - Budgets have no seasons, sale income is fully reinvested, and sell-on payables aren't tracked (TX-27).
  - They'd also expect not to share the budget with scouts (TX-18).

**Owner and CEO.** Needs segregation of duties (TX-12) and confidence that staff who leave take nothing with them (TX-03).

**Scout.** Sees the club's budget but not much scouting depth. This is unchanged since November: no reports, no assignments, positions are only GK/DEF/MID/FWD.

**Selling club.** Gets the FIFA Article 18.3 notice on pre-contracts and no veto, which is correct. But it can see the player's new wage (TX-02) and medical notes (TX-04), and either side can publish the fee (TX-19).

**Buying club.** Rival bids are hidden properly. The risk is its undisclosed fee appearing on the player page and in rivals' AI answers (TX-01).

**Agent.** Commission is a share of the transfer fee with no FIFA basis or caps (TX-26).

**Player.** His terms are visible to his old club (TX-02). His medical is visible to people with no reason to see it (TX-04).

**Legal.** No terms of service, privacy policy or data agreement (TX-07). Medical data is over-shared (TX-04). Regulatory steps aren't modelled (TX-36). Rules are coded without a cited source (TX-09, TX-26, TX-29).

---

## 9. Recommended order of work

**Week 1: stop the leaks and make the tests honest.** No new features in this week.
1. TX-14: CI runs the full suite, `main` is protected, and the 23 tests are fixed or rewritten. The rules lost from `test_club_run_deals` get coverage back.
2. TX-01, TX-02, TX-03, TX-04: one PR each, each with a test per surface.
3. TX-15: you confirm D1 to D5, and an ADR is written for each.
4. TX-08, TX-10, TX-11, TX-16: small, user-visible fixes.

**Week 2: production basics, which have been outstanding since November.**
5. TX-05 (sign-in throttle and 2FA), TX-06 (object storage), TX-24 (scheduler guard, log level).
6. TX-13 (one live deal per player) and TX-17 (mutual cancellation).

**Before a pilot.**
7. TX-07 (legal pages) and TX-37 (business decision).
8. TX-09, TX-26, TX-29: a regulations expert checks the football rules. Each rule's source goes into `docs/product/workflows/`.
9. TX-12, TX-18, TX-19, TX-27: agree the finance and governance model with one real club's finance director.

**Then:** the P2 and P3 items in any order. After that, TX-36 (regulatory paperwork) as the main product investment.

**For working with Antigravity:**
- One slice per branch and per PR, under about 400 lines.
- A spec first for anything that changes a rule.
- Stop and ask on any product, legal or regulatory decision.
- The full test suite must pass before a PR opens.
- You merge; agents never do.

---

## 10. How this was checked

- **Read:** every commit from the last 48 hours (`git log --since="48 hours ago"`). Backend diffs were read in full for P0.1 to P0.5, P1.1 to P1.5, D1, P2.2, P2.3, P3.1, P3.3, PR #116 and PR #119. Frontend changes from the brand, UI/UX and marketing PRs had a lighter pass.
- **Whole project:** a static read of the permission model, deal and offer services and routers, approvals, club finance, loans, notifications, auth, the WebSocket, CI, the entrypoint and the scheduler. Each finding was traced to a file and line.
- **Run:** the full backend suite and `tsc -b` locally ([section 7](#7-test-results)). Nothing was reproduced against a running app or production.
- **Football rules:** checked against public sources where cited. Anything tagged `verify` still needs an expert.
- **Not covered:**
  - the valuation model's accuracy;
  - the vendor sync;
  - every frontend screen;
  - load testing;
  - production (Railway) data.

## Related documents

- [`2026-11-15-product-and-readiness-review.md`](./2026-11-15-product-and-readiness-review.md): the previous product and readiness review
- [`2026-11-17-code-review-fix-spec.md`](./2026-11-17-code-review-fix-spec.md): the previous code review
- [`../SESSION_HANDOVER.md`](../SESSION_HANDOVER.md), [`../IMPLEMENTATION_STATUS.md`](../IMPLEMENTATION_STATUS.md)
