---
title: "Product, design and workflow review, 2026-12-23"
last_updated: 2026-12-23
status: Active
owner: "TODO — assign a Product Owner"
---

# Product, design and workflow review, 2026-12-23

## Purpose

An independent look at what TransferEx is trying to be, what has been built against the plan, how it feels to use, and what to do next. It follows the [2026-12-21 review](./2026-12-21-antigravity-48h-and-full-project-review.md), which covered code and security.

## How it was done

- Read the business, product, workflow, design-system and plan documents.
- Ran `main` (after PR #133) against a throwaway copy of the local database, with email, push and AI switched off.
- Took one transfer from listing to completion: Arsenal buying W. Fofana from Chelsea, with offer, counter, acceptance, agent commission, personal terms, paperwork and completion. Seen as the buyer, the seller and the agent.
- Ran a second listing with two bidders to test the rival ranking.
- Looked at 22 club screens on desktop (1440px) and phone (390px), plus the agent, player and admin sides.

**Not covered:** AI answers, real phone notifications, dark mode, loans, enquiries, staff roles other than owner, production, and any test with real club users.

## Verdict

The engineering and the visual system are ahead of the product decisions. A permanent transfer runs from listing to completion with the right people involved, and the seller never sees the player's wage. The 44 page loads checked had no sideways scrolling and no script errors.

Three things hold it back:
1. **Some of the most important moments are wrong or broken**: the Lite offer card crashes, a rival can be shown a bid nobody made, and the budget card is wrong.
2. **It only works when both clubs are on it.** Most of a real club's transfers are with clubs that won't be.
3. **It stops where club finance and legal start**: cost by season, league spending rules, real documents, registration.

## Built against the plan

Against the [Q4 plan](../feature_spec/phased-plan-2026-q4/README.md) and its own "done when" tests.

| Phase | Built | Does it meet "done when"? |
|---|---|---|
| 0. Ship what's in flight | All but one | **No.** Nobody has tested notifications on a real iPhone and Android phone |
| 1. Trust basics | All, including two-factor | **No.** "Every approver uses two-factor" isn't met: it's switched off by decision (2026-12-22) |
| 2. Compliance and completion | 2 of 5 (windows by country, deadline day) | **No.** Registration, work permits and a real medical step aren't built |
| 3. Simplify the core | All | **Mostly.** The board works; Lite, half of the "Lite decides" design, crashes on received offers (R-01) |
| 4. Money and documents | 0 of 5 | **No** |
| 5. Planning, agents, players | 0 of 5; a basic player view exists | **No** |

Since Phase 3, most work has gone into polish, the marketing page, demo tools and fixes. Those were worth doing, but phases 2 and 4 are what a club would pay for.

## Findings

P0: fix now. P1: fix before showing a club. P2: soon. "Seen" means it happened in the running app; "code" means read in the source.

| ID | Priority | Finding | Evidence |
|---|---|---|---|
| R-01 | P0 | Opening an offer in Lite crashes | seen (dev and production builds) |
| R-02 | P0 | A seller's counter shows rivals a bid nobody made | seen |
| R-03 | P1 | The offer page's budget card deducts the bid twice | seen, code |
| R-04 | P1 | Agent commission the buyer agrees to pay never reaches its budget | seen, code |
| R-05 | P1 | Buyers are told when they're the only bidder, or when nobody has bid | seen, code |
| R-06 | P1 | Multi-million-pound actions have weak or no confirmation | seen, code |
| R-07 | P1 | New contracts end on the signing date, not 30 June | seen, code |
| R-08 | P1 | Deal messages go to everyone by default | seen |
| R-09 | P1 | "Start demo" covers the Club and Ask tabs on a phone | seen |
| R-10 | P1 | Nothing in CI opens a page in a browser, and there's no ESLint | code |
| R-11 | P2 | The seller's ask is labelled "Your offer… awaiting response" on the buyer's page | seen |
| R-12 | P2 | The offer form leaves out what a buyer needs to set a price | seen |
| R-13 | P2 | Paperwork is self-declared and can be done in any order | seen |
| R-14 | P2 | A completed transfer doesn't update "Last transfer" | seen |
| R-15 | P2 | Form fields aren't tied to their labels, including the transfer fee | seen, lint |
| R-16 | P2 | The agent's home lists 100 equal alerts | seen |
| R-17 | P2 | Wage budgets can be nonsense and nothing says so | seen |
| R-18 | P2 | Small wording and display faults | seen |
| R-19 | P2 | Documents have drifted again | code |

### R-01: Opening an offer in Lite crashes

A director taps "Answer offers", then the offer, and gets "Oops, something went wrong". Lite is the default for owners, sporting directors and managers. The push notification's decision sheet uses the same page.

`frontend/src/pages/lite/LiteOfferCardPage.tsx:121` calls `useState` after two early returns, so React throws as soon as the offer loads. It arrived in `d84b4b9` (2026-12-19), and the 21 December review missed it. The page's test passes because it hands the page an offer that's already loaded. It's the only such mistake in the app (checked with the React hooks lint rule).

**Fix:** move the line up with the other hooks, and add a test that starts in the loading state.

### R-02: A seller's counter shows rivals a bid nobody made

Tested on a £16M listing. Arsenal bid £10M and Newcastle £12M, so Newcastle led. Chelsea then countered **Arsenal** at £15M. Newcastle's view changed to 2nd, with a rival at "£14M–£16M". Arsenal, still at £10M, was told it was leading. The seller's own page said "Best £15M".

A counter overwrites `offer.fee_amount`, and the order book (`sales/service.get_order_book`, `offers/service.order_book_entries`) ranks on that field. So a seller can make a rival believe it has been outbid. For something that calls itself an exchange, that's a phantom bid. It breaks trust and may be a legal problem.

**Fix:** rank on the last figure the *buyer* put forward (the offer's rounds hold it). Show a counter as "you asked £15M", never as a bid. Check the player-scoped competition view too, which shares the code.

### R-03: The budget card deducts the bid twice

Arsenal had £320M and bid £22M. The finance record says £298M free, which is right. The offer page says "£298M → £276M".

`OfferDetailPage.tsx:285` reads `reserved_transfer_amount`, but the API never returns it, and a type cast hides that. So the card always assumes nothing is reserved. After a £28M counter, it shows £28M more to find instead of £6M.

**Fix:** return the amount to the buying club only, and remove the cast.

### R-04: Agent commission never reaches the budget

Arsenal agreed to pay £1.4M commission. Committed, then spent, was £30M: the fee and signing bonus. The commission is tracked for the agent, but isn't checked against the budget, held, or put through spending approval. Agent fees also count towards the Premier League's squad cost limit.

**Fix:** treat commission paid by the buying club like the signing bonus: check, commit, then spend or release.

### R-05: Buyers learn when they have no competition

Any club opening a listing sees "0 clubs have made offers". A lone bidder is told "Yours is the only offer". That tells the buyer not to raise, at the seller's expense, on a page the seller invited them to. The ranking on the offer page is deliberate ([offer-room-focus, R11](../feature_spec/offer-room-focus/README.md)). What it costs the seller isn't discussed there.

**Suggest:** the seller chooses per listing what bidders see: nothing (the default), "there is other interest", or ranking. Never show a count of zero or one.

### R-06: Weak confirmation on big decisions

- A £22M offer goes out on one click, with no confirmation and no undo. So does a counter.
- Accepting £28M asks "Accept this offer and create a deal?" It names neither the player nor the amount.
- Lite does this better: it names both, and gives 10 seconds to undo.

**Fix:** one confirmation for offer, counter and accept, with the player, the club, the amount, the payment terms and the effect on the budget. Give the full app the same 10-second undo.

### R-07: Contracts end on the wrong date

A four-year deal completed on 23 December 2026 gave a contract to 23 December 2030 (`deals/service.py:1631`). Football contracts normally end on 30 June. The wrong date also feeds the pre-contract rule, contract alerts and valuation.

**Fix:** agree an end date ("until 30 June 2031") in personal terms, not a number of years.

### R-08: Deal messages go to everyone by default

"Who can read it" starts on "Both clubs, the agent and the player". A note meant for a colleague would reach the other club.

**Fix:** make people choose the first time in each deal, and put the audience on the Send button ("Send to both clubs and the agent").

### R-09: "Start demo" covers the phone tabs

The floating button sits on top of Club and Ask in the bottom bar. It shows only to accounts allowed to run demos, so the people showing the product are the ones who hit it. **Fix:** move it into the menu on phones, or above the bar.

### R-10: Nothing opens the app in CI

1,800 or so tests pass while a main screen crashes. Component tests replace the data hooks, so they never see loading.

**Fix:** add ESLint with the React hooks rules, and one browser test that signs in as buyer, seller and agent and takes a transfer to completion on desktop and phone, Lite included. This review's walkthrough is that test's script.

### R-11 to R-19

- **R-11, labels:** after a counter, the buyer sees "Your offer £28,000,000, Countered, awaiting response" beside "Your move". It should read "You offered £22M. They ask £28M." The amount appears seven times on that page.
- **R-12, offer form:** there's no model value, asking price, last fee, expiry date or player photo beside the fee field. All are on the pages just before it.
- **R-13, paperwork:** "Mark the agreement signed" needs no document. The registration was marked submitted before the seller had signed.
- **R-14, last transfer:** after a £28M sale, the player's page still says "Last transfer £70.5M, 2022", under a banner about the £28M move.
- **R-15, labels:** the transfer fee has no linked label, so a screen reader can't name it. Lint flags about 75 likely cases; `CreateOfferPage` has the most.
- **R-16, agent alerts:** 100 contract alerts, all "leverage window open". Group them by urgency and value, with the ones to act on this month first. The commission panel also says "Awaiting club agreement" when it's the agent's move.
- **R-17, wage budgets:** Arsenal's local wage budget is £230M a **week**, probably a yearly figure. Ask for a yearly figure, show both, and question anything far from the current wage bill.
- **R-18, wording and display:** "is a Arsenal player"; "1 club have made offers"; "W. agreed £150,000/wk"; "Good morning, Arsenal" rather than the person's name; form score 36 amber at the top of the player page and green below; "Open", "Open to Offers" and "Open to offers" on one listing card; an empty `/compare` page with no way to search.
- **R-19, documents:** `PRODUCT_SPEC.md` and the glossary still say offers carry a wage. `IMPLEMENTATION_STATUS.md` says two-factor isn't built and Railway is at migration 0100. The plan talks about PSR, which the Premier League replaced for 2026/27.

## Design and workflow

**What works, and should stay:**
- "Whose move" on every row, computed once on the server.
- The answer-first cards on offers and deals: status, what changed, what to do.
- Lite's plain sentences, and the effect on the club's money beside every decision.
- One calm visual system, held in place by tests.

**What to change:**

1. **Make a transfer one page.** It currently moves through listing, offer and deal pages, each with its own layout. One page from first enquiry to completion, with the stage changing on it, matches how the board already describes it.
2. **Cut the menu.** Twelve items, with "Transfers" next to "Recent Transfers", and "Listings" next to "Browse Players". Listings can be a filter on Browse Players. Approvals can be part of Transfers.
3. **Give a quiet dashboard something to do.** With nothing in progress, most of the screen is empty, even though the club has five players missing contract details and a striker 39 days from the end of his contract. Lead with those.
4. **Shorten the long phone pages.** Account settings is 9,600px tall and Check your squad about 10,000px. Split settings into sections, and review a squad a few players at a time.
5. **Say it once.** The offer page repeats the figure and the model comparison in up to four cards. Keep the status card and the range chart, and drop the ranking card's copy.

## What we're trying to achieve

`vision.md`, `target-users-and-market.md` and `business-model.md` are still TODO, while the public site describes a vision: "the leading global digital sports transfer exchange… expanding into other professional sports". The product needs a narrower first answer.

**The market.** TransferRoom reports about 800 clubs, 130 leagues, 600 agencies and 10,000 deals, and charges for access rather than commission ([10,000 deals](https://blog.transferroom.com/transferroom-reaches-10000-deals-and-marks-a-new-era-for-football-decision-intelligence), [ESPN](https://global.espn.com/football/story/_/id/44399539/inside-secret-soccer-transfer-market-transferroom-rob-dawson-premier-league)). A listings exchange starting from zero competes where it is strongest.

**Where TransferEx is different** is after interest exists: offer, approval, terms, agent, paperwork, with budgets and an audit trail.

> **Recommended position:** TransferEx is where a club runs and controls its transfers, from first approach to registration, whoever is on the other side.

That's useful to one club on its own. An exchange isn't.

**Who first.** Start with clubs that do many deals with small staffs, such as the Championship and similar European leagues, rather than the 20 Premier League clubs in the demo data. This is a judgement to test, not a finding. Interview five sporting directors or heads of recruitment before building the bigger ideas below.

## Ideas, in the order I'd build them

| # | Idea | Why it matters | Size |
|---|---|---|---|
| 1 | **Deals with clubs that aren't members.** Send an offer by secure link; the other club answers without an account, or your staff record the answer. Offers to clubs outside TransferEx are refused today | Makes it useful to a single club from day one, and each deal introduces a new one | L |
| 2 | **The real cost of a deal, by season.** Fee spread over the contract, wages, bonus, commission and employer costs, against the squad cost limit. Fofana's £28M fee is about £62.6M over four years, before employer costs | The Premier League's [squad cost rules](https://www.premierleague.com/en/news/4467022/new-premier-league-financial-system-explained) apply from 2026/27: 85% of revenue, counting wages, amortised fees and agent fees. UEFA's limit is 70% | M |
| 3 | **Permission to speak.** The selling club grants written permission, dated and scoped, before the buyer talks to the player or agent | English rules need the club's prior written consent. A clean record is something email can't give | S–M |
| 4 | **Negotiating limits.** The director sets a ceiling, structure and walk-away; staff negotiate inside it, and only what goes past it needs approval | Closer to how clubs delegate than one spending threshold; also answers TX-12 | M |
| 5 | **Work in parallel.** Once permission is given, personal terms, commission and the medical can run beside the fee, with nothing binding until all agree | Transfers rarely run one step at a time, least of all on deadline day | L |
| 6 | **Real documents.** Produce the transfer agreement from the agreed terms; a step is done only when the signed copy is attached | Turns self-declared steps into evidence. E-signature can follow | M, then L |
| 7 | **Linked transfers.** "Sign B only if A is sold", with a budget view for each outcome | Clubs plan windows as chains; nothing in the app shows them | M |
| 8 | **Registration steps.** TMS, transfer certificate, work permit and league registration, each with an owner and a deadline | Phase 2's main item; needs the regulations expert already on the list | L |

FIFA's agent fee cap needs a decision too. In July 2026 the EU's top court [supported its key elements](https://inside.fifa.com/transfer-system/agents/news/welcomes-court-of-justice-european-union-decision-football-agent-regulations) but left proportionality to national courts. Take advice, then show the cap as guidance before enforcing anything (TX-26).

## Recommended order

1. **Repair:** R-01 and R-02 at once, then R-03 to R-10.
2. **Decide:** the position and first customer, and fill in the three business documents.
3. **Listen:** put the repaired app in front of five club people, with one complete transfer to try.
4. **Build:** ideas 1 to 3, unless the interviews say otherwise.
5. **Pause:** new demo tools, marketing sections and AI features until a pilot club asks for them.

## Tracker

| ID | Decision |
|---|---|
| R-01 | fixed 2026-12-23 |
| R-02 | fixed 2026-12-23 |
| R-03 | fixed 2026-12-23 |
| R-04 | fixed 2026-12-23: checked, held, then spent or released; not put through spending approval |
| R-05 | fixed 2026-12-23: the seller chooses per listing, "Nothing" by default ([ADR 0016](../product/decisions/0016-the-seller-chooses-what-bidders-see.md)) |
| R-06 | confirmations fixed 2026-12-23; ☐ 10-second undo in the full app |
| R-07 | fixed 2026-12-23: terms agree an end date; those already under way keep their number of years |
| R-08 | fixed 2026-12-23, for messages and documents |
| R-09 | fixed 2026-12-23: above the tabs, as are the player page's buttons, which the tabs covered |
| R-10 | fixed 2026-12-23: React hooks lint, and a browser test of one transfer on desktop and phone ([testing strategy](../engineering/testing-strategy.md#browser-test)) |
| R-11 | fixed 2026-12-25: the seller's figure is always an ask or a counter on the buyer's page |
| R-12 | fixed 2026-12-25: photo, asking price, model value, last fee and contract end on the offer form |
| R-13 | ☐ |
| R-14 | fixed 2026-12-25: the player page shows the TransferEx move, without its fee, and the older fee as "Last fee on record" |
| R-15 | ☐ (the offer and commission forms' labels were tied to their fields with R-10) |
| R-16 | fixed 2026-12-25: clients to act on, once each, by contract end and value; the commission panel says whose move it is |
| R-17 | fixed 2026-12-25: wage budgets typed as a year, shown both ways, and questioned when far from the club's wages. Budgets already wrong still need correcting by staff |
| R-18 | fixed 2026-12-25 |
| R-19 | ☐ |

## Related documents

- [2026-12-21 review](./2026-12-21-antigravity-48h-and-full-project-review.md): code, security and readiness
- [Q4 phased plan](../feature_spec/phased-plan-2026-q4/README.md)
- [Transfer lifecycle](../product/workflows/transfer-lifecycle.md)
