---
title: "Post-PR #140 code, security and product gaps review, 2026-12-25"
last_updated: 2026-12-25
status: Active
owner: "TODO — assign a Product Owner"
---

# Post-PR #140 code, security and product gaps review, 2026-12-25

## Purpose

A code-grounded review of `main` at commit `6e6162f` (PRs #122–#140, migrations `0129`–`0135`), following the [2026-12-21 review](./2026-12-21-antigravity-48h-and-full-project-review.md) and the [2026-12-23 product, design and workflow review](./2026-12-23-product-design-and-workflow-review.md).

It captures:
1. What changed across PRs #122–#140.
2. Concrete bugs, money/state loopholes, and security/ops gaps verified in the current code.
3. Overall product gaps from an enterprise football club perspective.
4. A prioritized action order and tracker.

Each finding in part 1 was then checked by reading and running the code, and by a read-only look at production. The "Checked" lines give the result, and correct the finding where it was wrong. In part 2, only G-03 was checked.

---

## Summary of PRs #122–#140

- **CI and test coverage (#122, #138):** All 115 backend test files now run across 8 parallel Postgres shards, alongside Alembic migration checks, React hooks lint, `tsc`, Vitest, and a Playwright desktop + phone E2E transfer test (`e2e/tests/transfer.spec.ts`).
- **Security and privacy (#123–#127, #129, #131):** Fixed undisclosed fee leaks (TX-01), seller visibility of personal terms (TX-02), moved staff retaining old club access/notifications (TX-03), medical notes visibility and read audit (TX-04), and email/push amount hiding (TX-28). Added Postgres-backed rate limits (`rate_limit_hits`), optional TOTP 2FA behind `TWO_FACTOR_REQUIRED_FOR_APPROVERS`, and Postgres file storage (`stored_files`) for deal documents.
- **Money, deals and product rules (#128, #129, #132–#137):** Settled permanent-offer wage rules and the 50% low-bid threshold ([ADR 0015](../product/decisions/0015-market-and-deal-rules-d1-to-d5.md)) and seller-chosen `bidder_visibility` ([ADR 0016](../product/decisions/0016-the-seller-chooses-what-bidders-see.md)). Added a partial unique index for one committed deal per player past personal terms (TX-13), mutual cancellation for confirmed deals (TX-17), buyer-paid agent commission holds (R-04), explicit `contract_end_date` in personal terms (R-07), and forced audience selection on deal messages and documents (R-08).
- **Reliability and UX (#128–#130, #134, #139–#140):** Fixed the Lite offer card crash (R-01), phantom rival bids from seller counters (R-02), `BudgetImpactCard` double deduction (R-03), WS 4001 refresh/reconnect (TX-16), squad N+1 queries (TX-20), `/sales` exclusion loading (TX-22), commitments 200-row cap (TX-33), and Postgres advisory locks for scheduled jobs (TX-24). Added offer pricing context (R-12), grouped agent alerts (R-16), and sanity warnings on odd wage budgets (R-17).

---

## Part 1: Concrete bugs and loopholes in the current code

### Money, contract and deal state bugs

#### B-01: Expired contracts never expire automatically
- **Where:** `backend/app/main.py` (lines 399–502), `backend/app/players/service.py` (lines 256–257, 313–314)
- **What happens:** None of the 25 scheduled jobs deactivate contracts whose `Contract.end_date < today`. After 30 June, players with expired contracts remain `Contract.is_active = True` and `Player.status = CONTRACTED`, and their `wage_weekly` stays locked in `ClubFinance.wage_reserved_weekly` indefinitely until staff manually edit the squad.
- **Dead-end side effect:** `create_pre_contract_deal` refuses an expired contract (`"contract has already expired — use free-agent signing instead"`), while `create_free_agent_deal` also refuses the player because `player.status != FREE_AGENT`. Neither signing path works.
- **Fix:** Add a daily `expire_contracts` scheduled job that marks expired active contracts `is_active = False`, releases their `wage_weekly` from `wage_reserved_weekly`, normalizes player status (skipping players with an active inbound/outbound loan or a due pre-contract completing the same day), and audits the transition.
- **Checked 2026-12-25:** confirmed, and sooner than 30 June: 18 production contracts end on 31 January 2027 (made-up dates from `scripts/mock_contract_end_dates.py`). A paid offer could still be made for such a player; only the two free routes were closed. **Fixed** ([ADR 0017](../product/decisions/0017-a-contract-ends-when-its-date-passes.md)).

#### B-02: Uncommitted pre-contract talks wrongly block rival paid offers
- **Where:** `backend/app/offers/actions.py` (lines 183–188), `backend/app/approvals/service.py` (lines 291–294)
- **What happens:** By design (`players/service.py` lines 266–270, TX-13), rival paid offers stay open until the player actually consents to personal terms (`PAPERWORK`), enforced by `require_no_committed_deal`. However, `offers/actions.py` and approval replay still check `get_active_deal_for_player` + `is_open(active_deal)`, which matches *any* open deal — including an uncommitted `PRE_CONTRACT` still at `PERSONAL_TERMS`.
- **Impact:** Club B opening Bosman talks in January blocks Club C with `409 Conflict` from submitting a paid January bid to the selling club, even though the player has not agreed terms.
- **Fix:** Replace the `is_open(active_deal)` check on offer creation and approval replay with `committed_deal_for_player` (or block only when a committed deal or non-pre-contract/non-free-agent deal is open).
- **Checked 2026-12-25:** confirmed, and wider: it also blocked the player's own club from listing him, release clauses, and Lite, and it told rival clubs that talks were open. **Fixed** in all of them.

#### B-03: Post-completion add-ons and sell-on clauses never reconcile with club finances
- **Where:** `backend/app/deals/service.py` (lines 1638–1639, 1680–1710, 2557–2582)
- **What happens:**
  - At completion, contingent add-ons are released from `transfer_committed` without being added to `transfer_spent` (correct, as they are not yet triggered). When a clause is later marked `PAID` in `update_clause_status`, **no money moves in `ClubFinance`** — buyer `transfer_spent` and seller `transfer_budget_total` are unchanged.
  - On resale, a prior `sell_on_pct` **only sends a notification** (`"You are owed 15.0% (≈£7.5M)"`). It does not deduct from the reselling club's proceeds, credit the prior seller, track settlement status, or distinguish gross-fee vs. profit-only sell-on clauses (most real sell-on clauses are a percentage of profit above the prior fee).
- **Fix:** Update `ClubFinance` when a clause is settled (`PAID`), and model sell-on obligations as trackable post-completion payables (with gross vs. profit basis chosen on the offer).
- **Checked 2026-12-25:** confirmed for clauses. "Marking an add-on paid moves no money" is documented behaviour (`IMPLEMENTATION_STATUS.md`), so changing it is a product decision.

#### B-04: One party alone can mark money settled or flip fee disclosure
- **Where:** `backend/app/deals/service.py` (lines 2455–2481, 2557–2582, 2624–2676)
- **What happens:**
  - `mark_instalment_paid` and `update_clause_status` only check `_require_party`. The **buyer alone** can mark an instalment paid (clearing their commitment and crediting the seller's budget without seller confirmation), or the **seller alone** can mark a contingent add-on `TRIGGERED` or `PAID`.
  - `set_fee_visibility` lets **either club unilaterally** flip `fee_undisclosed` from `True` to `False` after completion, breaking mutual confidentiality if the other club intended to keep the fee private.
- **Fix:** Require seller confirmation to mark instalments/clauses paid (or a two-step "marked sent" → "confirmed received" flow), and make `fee_undisclosed = False` require both clubs' agreement whenever either side has requested nondisclosure.
- **Checked 2026-12-25:** confirmed. The seller isn't told when the buyer marks an instalment paid.

#### B-05: Spending-authority approval loopholes and stale-approval execution
- **Where:** `backend/app/approvals/service.py` (lines 236–263, 446–470), `backend/app/deals/router.py` (line 1038), `backend/app/deals/service.py` (lines 966–970), `backend/app/main.py` (line 462)
- **What happens:**
  - `approval_threshold` only inspects transfer fees + add-ons on offers, counters, release clauses, and loan options. A `MANAGER` bypasses approval completely on **signing bonuses** and **weekly wages** in personal terms (e.g., £0 free transfer with a £12M signing bonus and £250k/wk wage) and on **buyer-paid agent commission** (e.g., £4.9M fee + £3M commission under a £5M cap).
  - `approve_and_execute` **never checks `approval.expires_at <= now`**. Because `approval_expiry` runs every 24 hours on a 24-hour TTL, an expired approval can still be executed up to ~48 hours after creation.
  - `approve_and_execute` only catches `ValueError` to record `APPROVED_FAILED`; `PermissionError` bubbles up unhandled on every action type except `EXERCISE_OPTION`.
- **Fix:** Check `expires_at <= now` inside `approve_and_execute`, catch `PermissionError` alongside `ValueError` on replay, and route signing bonuses, agent commissions, and total commitment (or a separate wage threshold) through `maybe_capture`.
- **Checked 2026-12-25:** the expiry and threshold gaps are confirmed. The `PermissionError` wasn't unhandled: it gave a 409 with the reason, and the request stayed open. **Fixed:** expiry, and a refusal is now recorded as failed. **Open:** bonuses, commission and wages, which is a product decision.

#### B-06: Failed medical deadlocks the deal with no renegotiation path
- **Where:** `backend/app/deals/service.py` (lines 1020–1021, 1898–1940, 2490–2515)
- **What happens:** Recording `MedicalStatus.FAILED` prevents `PAPERWORK` from completing, while `update_deal` forbids editing the fee, payment schedule, or deal type on an active deal. In real transfers, a flagged medical frequently leads to renegotiating the fee, shifting to appearance-weighted add-ons, or converting to a loan with option — today the only way forward is collapsing the deal and restarting from scratch.
- **Fix:** Add an explicit post-medical-failure renegotiation flow (requiring both clubs' agreement and budget/approval re-checks) or a "conditional pass" outcome.
- **Checked 2026-12-25:** overstated. The buying club can change a failed medical to passed, so the deal isn't stuck. There is still no way to renegotiate.

---

### Security, reliability and ops hardening (Stage 4 primitives)

#### S-01: Unthrottled 2FA management endpoints and event-loop-blocking bcrypt loop
- **Where:** `backend/app/auth/router.py` (lines 229–287), `backend/app/auth/two_factor.py` (lines 88–96)
- **What happens:**
  - `/auth/2fa/enable`, `/auth/2fa/recovery-codes`, and `/auth/2fa/disable` have **no rate limiting** (only `/login` and `/login/2fa` are throttled). A stolen active session can brute-force password + TOTP on `/2fa/disable` or codes on `/2fa/recovery-codes`.
  - `use_recovery_code` runs up to 10 synchronous `bcrypt.checkpw` calls sequentially on the async event loop. Every invalid code stalls the Python worker thread for ~0.5–1.0s — an easy event-loop DoS for any authenticated user.
- **Fix:** Rate-limit all three `/2fa/*` endpoints via `rate_limit.allow`, and run recovery-code verification in `asyncio.to_thread` (or use high-entropy codes hashed with HMAC-SHA256 + `hmac.compare_digest`).
- **Checked 2026-12-25:** confirmed, and slower than stated: a wrong code took about 3 seconds on a development machine and held up every other request. **Fixed.**

#### S-02: TOTP secrets are encrypted with a key derived from `JWT_SECRET_KEY`
- **Where:** `backend/app/auth/two_factor.py` (lines 35–37)
- **What happens:** Rotating `JWT_SECRET_KEY` (routine rotation or incident response) silently invalidates every user's stored TOTP secret and locks them out of 2FA.
- **Fix:** Read a dedicated `TOTP_ENCRYPTION_KEY` environment variable (falling back to `jwt_secret_key` only if unset).
- **Checked 2026-12-25:** confirmed, and worse: recovery codes stop working too, so people are locked out until staff reset them. Nobody has two-factor on in production.

#### S-03: `rate_limit_hits` grows unboundedly under spray attacks
- **Where:** `backend/app/common/rate_limit.py` (lines 37–41)
- **What happens:** `hit()` only deletes expired rows **for the exact `key` being written**. Spraying `/login` or `/password-reset/request` across random emails or rotating IPs leaves keys that are never hit again, so their rows accumulate forever.
- **Fix:** Add a global `DELETE FROM rate_limit_hits WHERE created_at < now - interval '1 day'` step to `monitoring_retention`.
- **Checked 2026-12-25:** confirmed. **Fixed.**

#### S-04: Orphaned rows in `stored_files`
- **Where:** `backend/app/common/stored_files.py` (lines 1–69)
- **What happens:** `stored_files` has `save` and `read`, but no `delete`, and no foreign key to `deal_attachments`. Deleting attachments or running GDPR/test cleanup leaves multi-MB `LargeBinary` rows orphaned in Postgres.
- **Fix:** Add `stored_files.delete(db, path)` and invoke it whenever attachments are deleted or purged; plan migration to S3/R2 before real club file volume grows.
- **Checked 2026-12-25:** overstated. The app has no way to delete an attachment or a deal, so nothing is orphaned today. It matters once one is added.

#### S-05: `SingleInstanceScheduler` pins DB pool connections for full job runtimes
- **Where:** `backend/app/common/jobs.py` (lines 209–226)
- **What happens:** `single_instance` holds an open SQLAlchemy pool connection for the entire duration of each running job (`enrichment_sync`, `daily_digest`, `real_world_alerts`). Overlapping slow jobs consume web request pool slots, and advisory locks prevent overlap rather than consecutive runs across skewed replicas on sub-second jobs.
- **Fix:** Monitor pool utilisation, ensure every scheduled job is strictly idempotent via DB state, and move slow batch jobs (`enrichment_sync`, digests) to a dedicated worker/cron before scaling to multiple API replicas.
- **Checked 2026-12-25:** real but minor at today's size.

---

## Part 2: Overall product gaps (enterprise football lens)

1. **G-01: Deals with non-member clubs (highest adoption blocker)**
   - Today a club cannot send an offer to or run a deal room with a club outside TransferEx. In real football, most counterparties won't be onboarded on day one.
   - Supporting a secure external reply link (or club-logged offline counterparty mode) makes TransferEx useful to a single club immediately and turns each transfer into an organic onboarding channel.

2. **G-02: Rigid linear stages vs. parallel workflows and "permission to speak"**
   - Real transfers rarely run strictly in sequence (`AGREEMENT` → `AGENT_NEGOTIATION` → `PERSONAL_TERMS` → `PAPERWORK`), especially on deadline day.
   - There is no formal **permission to speak** step — a dated, scoped written consent from the selling club before the buyer talks to the player or agent (required under FA/FIFA anti-tapping-up rules).

3. **G-03: Role confidentiality boundary — scouts can see club finances**
   - In `backend/app/clubs/capabilities.py` (lines 33–56), *"Viewing is not a capability — club data visibility comes from membership itself."* A `SCOUT` can inspect the club's transfer budget, confidential squad payroll, commitments, and approval queue. Conversely, `FINANCE` is granted `CLUB_ADMIN` (profile and verification controls) just to edit budgets.
   - Split read visibility for sensitive finance/payroll endpoints and separate `BUDGET_WRITE` from `CLUB_ADMIN`.
   - **Checked 2026-12-25:** scouts and read-only staff do see the budget and commitments. That was chosen in the [club roles spec](../feature_spec/club-team-roles-and-onboarding.md), so it's a decision to revisit rather than a fault. They don't see the approval queue, only their own requests.

4. **G-04: Single-pot, single-currency budgeting instead of seasonal football accounting**
   - `ClubFinance` models one flat GBP (`£`) transfer pot and weekly wage pot with no season rollover, no fee amortisation across contract years, and no multi-currency/FX support (GBP/EUR/USD).
   - Finance directors and CEOs need a **per-season total deal cost view** (amortised fee + wages + signing bonus + agent fee + employer costs) measured against Premier League (85%) and UEFA (70%) squad cost rules.

5. **G-05: Missing real-world deal structures and regulatory guardrails**
   - **Deal structures:** No player swaps / part-exchange deals, no buy-back clauses or matching rights, no linked/contingent transfers ("sign B only if A is sold"), and no structured condition-trigger flow for loan obligations-to-buy.
   - **Regulatory checks:** No squad registration limits (25-man / homegrown / non-EU slots), no loan caps (FIFA's 6-loan international cap, Premier League domestic loan limits), no dual-representation disclosure/consent for agents acting for both club and player, and no non-blocking guidance warning on FIFA agent fee caps.

6. **G-06: Self-declared paperwork and unrepresented player consent**
   - Agreement signing and registration submission are self-declared checkboxes without required signed PDFs (R-13), generated transfer agreements from agreed terms, or structured registration tracking (FIFA TMS, ITC, work permit / GBE, league registration).
   - Unrepresented players without a TransferEx account have no lightweight one-time secure consent link to review and sign personal terms directly.

---

## Part 3: Recommended order

1. **Production read-only verification first (done 2026-12-25: migrations at `0135`, two-factor off, no documents to migrate, wage budgets sensible):** Confirm Railway has migrations `0130`–`0135` applied, `TWO_FACTOR_REQUIRED_FOR_APPROVERS=false`, existing disk uploads migrated into `stored_files`, and check for any annual-entered-as-weekly wage budgets (R-17).
2. **Quick-win bug and hardening pass (1–2 small PRs):** Fix `B-01` through `B-05` and `S-01` through `S-04`, plus finish remaining 2026-12-23 items (`R-13`, `R-15`, `R-19`).
3. **Role visibility and legal gates before real pilot clubs:** Fix `G-03` (hide budgets/payroll from `SCOUT`, split `FINANCE` from `CLUB_ADMIN`), publish ToS/Privacy/DPA (TX-07), and move refresh tokens to `HttpOnly` cookies on a custom domain.
4. **Validate before building large features:** Interview 4–5 sporting directors or heads of recruitment using the current app, fill in `vision.md`, `target-users-and-market.md` and `business-model.md`, then prioritize `G-01` (non-member clubs), `G-04` (seasonal deal cost view), and `G-02` (permission to speak).

---

## Tracker

| ID | Area | Status |
|---|---|---|
| B-01 | Scheduled contract expiry job + release `wage_reserved_weekly` | ☑ Fixed |
| B-02 | Allow rival paid offers while pre-contract is uncommitted (`offers/actions.py`, `approvals/service.py`) | ☑ Fixed |
| B-03 | Reconcile paid add-on clauses and sell-on obligations in `ClubFinance` | ☐ Needs a decision |
| B-04 | Counterparty confirmation for instalments, clauses, and `fee_undisclosed` reveal | ☐ Needs a decision |
| B-05 | Approval `expires_at` check, `PermissionError` soft-fail, and bonus/commission/wage coverage | ◐ Expiry and refusals fixed; bonus, commission and wages need a decision |
| B-06 | Post-failed-medical renegotiation path | ☐ |
| S-01 | Rate-limit `/2fa/enable`, `/2fa/recovery-codes`, `/2fa/disable` + offload recovery-code hashing | ☑ Fixed |
| S-02 | Separate `TOTP_ENCRYPTION_KEY` from `JWT_SECRET_KEY` | ☐ |
| S-03 | Global `rate_limit_hits` pruning in `monitoring_retention` | ☑ Fixed |
| S-04 | Add `stored_files.delete` on attachment removal / cleanup | ☐ Not needed until something can be deleted |
| S-05 | Scheduler DB pool monitoring / separate worker before multi-replica | ☐ |
| G-01 | Deals with non-member clubs (external link / offline counterparty) | ☐ |
| G-02 | Written permission to speak + parallel deal workflows | ☐ |
| G-03 | Restrict finance/payroll visibility from `SCOUT`; separate `FINANCE` from `CLUB_ADMIN` | ☐ |
| G-04 | Seasonal deal cost / amortisation / squad cost rules + multi-currency | ☐ |
| G-05 | Swaps, buy-back clauses, linked deals, loan/squad caps, dual representation | ☐ |
| G-06 | Generated/required signed deal documents (R-13), registration steps, one-time player consent link | ☐ |

## Related documents

- [2026-12-21 review](./2026-12-21-antigravity-48h-and-full-project-review.md)
- [2026-12-23 product, design and workflow review](./2026-12-23-product-design-and-workflow-review.md)
- [Session handover](../SESSION_HANDOVER.md)
