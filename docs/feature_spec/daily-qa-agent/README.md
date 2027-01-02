---
title: "Feature Spec: Nightly QA"
last_updated: 2027-01-02
status: Draft
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Nightly QA

## Purpose

Find crashes, dead buttons, broken phone layouts and broken workflows overnight, before a club does.

It comes in two parts:

- **Part 1, the nightly run.** Playwright visits every page as every kind of user and takes three workflows from start to finish. No AI and no running cost.
- **Part 2, an AI tester.** A model explores the app looking for what Part 1 doesn't know to check. Build it only when Part 1 has [earned it](#when-to-start-part-2).

## Scope

**In scope:** what a signed-in person sees and presses, on desktop (1440×900) and phone (390×844), in Chromium.

**Out of scope:**

- **Production.** Every run uses the throwaway browser-test stack.
- **Rules the backend tests already hold:** the role matrix, approvals, and who can read wages, terms and commission (`test_capabilities.py`, `test_approvals.py`, `test_p0_confidentiality.py`, `test_deal_room_privacy.py` and others). They run on every pull request and say more precisely what broke. This run checks the screen, not the rule again.
- Opinions about style, other browsers, load testing and live vendor data.

## Decisions needed

| # | Decision | Recommendation |
|---|---|---|
| **D1** | Where do findings go? | A **private** repository that holds only the nightly workflow. [Why](#findings-stay-private) |
| **D2** | Which Slack channel hears about failures? | A new private channel, with its own webhook |
| **D3** | Who reads a failure each morning and decides what happens? | **Decided 2026-12-30: the product owner** |
| **D4** | Part 2 only: which model, and how much a month? | DeepSeek, as for the rest of the product, capped at $1 a run. Decide after the first runs by hand |

## Rules

1. **Never production.** The seed refuses any database not named `transferx_browser_test`. The stack reads no `.env`, and the API container has no email, API-Football, AI or Slack settings.
2. **Findings stay private.**
3. **Only facts fail a run:** a crash, a server error, a dead button, sideways scrolling, a broken image, or a workflow that doesn't finish. Never an opinion.
4. **Pull requests don't get slower.** The nightly tests have their own folder, config and seed, and the pull request check never runs them.
5. **No retries.** A failure that goes away by itself is still read. A test that fails without a cause is fixed or removed that week.

### Findings stay private

`transfer-x` is a public repository, so its issues and Actions logs can be read by anyone, and its artifacts downloaded by anyone signed in to GitHub. A finding such as "a scout can open this page", with steps and a trace, would be a published security hole.

So the workflow lives in a separate private repository. It checks out `transfer-x` at `main` and runs the scripts there. Logs, traces and, later, issues all belong to the private repository, and it needs no access to write to the public one. The tests themselves stay in `transfer-x`, where they are reviewed with the code they test.

Private repositories have a monthly allowance of free Actions minutes. Check the account's before the schedule is switched on.

## Part 1: the nightly run

### Where it lives

| What | Where |
|---|---|
| Tests | `e2e/nightly/`, **not** `e2e/tests/`: the pull request check runs everything in there |
| Config | `e2e/playwright.nightly.config.ts`, with `testDir: "./nightly"` |
| Seed | `backend/scripts/seed_nightly.py` |
| Script | `scripts/nightly-qa.sh`, a sibling of `scripts/browser-test.sh` using the same compose file under its own project name |
| Workflow | `nightly-qa.yml` in the private repository (D1) |

The nightly tests reuse `e2e/tests/people.ts`, so `watch()` is exported and `signIn()` takes any seeded person. The compose file mounts the new folder and config, and `tsconfig.json` includes them.

### Test data

Playwright runs test files side by side. Two files sharing a club would break each other: one cancels a deal while the other is reading it. So **each test file has its own clubs, people and players, once per screen size**, and no test reads another's.

| Set | Who and what |
|---|---|
| **Crawl** | A buying club with an owner, sporting director, manager, finance, scout and read-only member; a selling club; an agent; a player with an account; an admin. Something on every page: a listing, sent and received offers, deals at each stage, a completed deal with an instalment and an add-on, a loan, a shortlist, conversations, notifications, fixtures. Nothing here is ever changed |
| **Approval** | A buying club with a £10M approval threshold, a manager and a finance member; a selling club and its player |
| **Loan** | Two clubs and a player with a contract wage |
| **Player** | Two clubs, a player with an account and no agent, and a player with neither |

Dates are worked out from today, so the data never goes stale. Clubs and people are invented, and use no outside images.

### The crawler

It signs in as each person in the Crawl set and visits every page they can reach.

**On every page** it fails on:

- an uncaught error, the error screen or a console error
- a 5xx answer
- a 4xx answer that isn't on the list of expected ones. Some are normal, so the list starts from what the first runs find, and each entry says why it's there
- a visible image that didn't load
- on the phone, a page more than 2px wider than the 390px screen. Not compared with `innerWidth`: a phone browser widens that to fit the page, so the fault never shows

**Then** it opens every tab, filter, sort menu and drawer, and checks the page again.

**No page is forgotten.** The list of pages is compared with the routes in `frontend/src/App.tsx`. A new route fails the run until it's added, or excluded with a reason (such as the invitation and password links, which need a token).

### Dead buttons

The crawler presses almost everything: each different control once, not every row. Nothing is changed, because every write is stopped in the browser before it reaches the server and answered with a refusal. That covers more than a reviewed list of safe buttons would, needs no upkeep, and shows what the app does when it's refused. Only signing out is never pressed.

Who presses what is in `e2e/nightly/crawl.spec.ts`: the owner and a visitor press everything, and the others the pages only they have. Everyone visits every page listed for them.

A press worked if, within 1.5 seconds, at least one of these happened:

- the address changed, or a new tab or download opened
- a dialog, sheet, menu or drawer opened or closed
- the control's own state changed (expanded, selected, pressed or checked)
- the focus moved to another field
- the press itself caused a request, or changed the text on the page

**The last one needs care.** The app refreshes itself on more than 20 timers and a WebSocket, so counting any request, or any change on the page, would let a dead button pass. The crawler therefore pauses the page's clock (`page.clock`), blocks the WebSocket (`routeWebSocket`), waits for requests to finish, and only then presses. Time is moved on by hand afterwards, so a control that waits a moment still works.

A control that looks dead is tried again on a freshly loaded page before it's reported.

### Three workflows

These are the paths the pull request browser test leaves out. Each runs on both screen sizes.

1. **Spending approval.** A manager offers exactly £10M (the rule is the threshold **or more**). They're told it needs approval, and the seller sees no offer. Finance is alerted and approves, and the offer reaches the seller.
2. **Loan.** An offer with a loan fee, a wage split and an option to buy, accepted and completed. Both clubs' squads show him as on loan. The selling club **does** see his wage and the split here, because the clubs share it.
3. **A player agrees his own terms.** A permanent deal for the player with an account: he reads the terms and agrees them himself. Then one for the player with no account or agent: the buying club can't record his agreement until it uploads the signed terms.
   - The wage is an unusual figure (£87,650). On this permanent deal it must not appear on the selling club's screen, or in any answer their browser receives.

Not covered yet: free agents, pre-contracts, agreed cancellations and shortlists. Add one when it breaks, or when someone changes it.

### When it runs

- Every night at 03:00 UTC, and by hand.
- It's skipped if `main` hasn't changed since the last passing run.
- A failure sends one Slack message: how many problems, the first three, and a link to the private run. Traces and screenshots are kept for 14 days.
- A passing run is silent, except for one line on Mondays saying how many runs passed that week. Otherwise a schedule that stopped would look the same as good news.

The pull request browser test takes about 3 minutes. The nightly job is stopped at 30.

## Part 2: the AI tester

### When to start Part 2

All three, or not at all:

- Part 1 has run for 14 nights with no false alarm
- it has found at least one real problem, and that problem was fixed
- whoever reads the failures (D3) wants more of them

### How it works

A model is given one goal and a small set of tools: sign in, open a page, read it, click, fill, choose, press a key, take a screenshot, and report a finding. It reads the page as text (Playwright's `ariaSnapshot`). Screenshots are for the people reading the report, so the model doesn't need to understand images.

- **One goal a run,** small enough to finish. "Try to break the offer form as a manager" is one goal. "Offers, approvals and budgets" is three.
- **The model proposes, code decides.** A finding counts only if the watchers saw a crash, server error, dead button or overflow. Anything else goes in the report as a note, and alerts nobody.
- **It must happen twice.** The steps are recorded and played back without the model on a fresh stack. If the problem doesn't come back, it's a note.

First goals: the offer form with odd values and double clicks; Lite on a phone; browser Back and refresh in the middle of a form; a scout trying to do what a manager can; the deal room as a player.

### Limits

| Limit | Value | Why |
|---|---|---|
| Spend | **$1 a run**, added up from the token counts the provider returns | Steps and minutes don't cap cost. The run stops when it reaches this |
| Steps | 120 | One ordinary transfer takes more than 50 actions in the browser test |
| Time | 20 minutes | |
| Memory | The last 3 pages in full; older ones cut to a line | Otherwise every step pays again for every page before it |

> **TODO (D4):** measure the real cost over the first five runs by hand, before any schedule.

### Reporting

- **Duplicates.** Each finding has a key made by code from the kind of problem, the route with its ids removed, and the request or control involved. The model's wording is never part of it, or one bug would be filed under several names.
- **One issue per key,** in the private repository. If it's open, it gets a comment at most once a week.
- **Keys stay apart.** The model's API key is given only to the tester's container, never to the app's. The tester can't write to GitHub: a separate step reads its report and files the issues.

## Build steps

One commit per step. Steps 1 to 4 are Part 1.

1. **Seed** (built 2026-12-30). `seed_nightly.py`, with a test that it fills an empty database and refuses any other name.
2. **Crawler** (built 2027-01-02). The config, script, watchers, page list and dead-button check.
3. **Workflows.** Approval, loan, and the player's own terms.
4. **Schedule.** The private repository's workflow and Slack messages. Needs D1, D2 and D3. A full run took 19 minutes here with three browsers at once, and about 1 GB of memory for them; a smaller machine needs desktop and phone as two jobs to stay under 30.
5. **AI tester, by hand.** The tools, limits, replay and report. Needs [Part 2 to be earned](#when-to-start-part-2), and D4.
6. **AI tester, on a schedule.** Issues and duplicate checks, weekly at first.

**With step 2,** update [Testing strategy](../../engineering/testing-strategy.md). It says the browser test should stay one test of the main path. That stays true for pull requests, and the nightly run is described beside it.

## Done when

**Part 1**

- The pull request browser test still runs its two tests and nothing else.
- Each fault, added on purpose, is caught: a dead button on a page that refreshes itself, a crash, a 5xx answer, a page too wide for the phone, and a route missing from the list.
- Five runs in a row pass on an unchanged `main`.
- It runs with no `.env`, and leaves no containers or volumes behind.
- Nothing about a failure can be seen without access to the private repository or the Slack channel.

**Part 2**

- A run stops at its spending limit, shown by setting a very low one.
- A bug added on purpose is found, played back and filed once, however many times the run is repeated.
- An invented finding is never filed.

## Risks

| Risk | What we do |
|---|---|
| False alarms, and people stop reading them | No opinions, a second try for dead buttons, and unreliable tests fixed or removed that week |
| The page list and seed need work with every new page | The route check says so the next morning. If that becomes a burden, visit fewer roles, not fewer pages |
| Pausing the clock changes how a page behaves | Prove it in step 2 on the pages that refresh most: messages, the order book and the dashboard |
| The schedule stops without anyone noticing | The Monday line |

## Related documents

- [Testing strategy](../../engineering/testing-strategy.md)
- [Deal completion](../../product/workflows/deal-completion.md)
- [Loan transfers](../loan-transfers.md)
- [Browser test script](../../../scripts/browser-test.sh)
