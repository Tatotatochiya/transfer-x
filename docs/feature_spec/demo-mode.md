---
title: "Demo Mode"
last_updated: 2026-11-30
status: Built (runs, journal, reset, play-as; demo and test deals kept out of shared figures; house clubs sell, buy and bid as rivals; "make them…" controls on offers and deals; house clubs answer enquiries and reminders; "When I say": the tester chooses every move)
owner: "TODO — assign a Product Owner"
---

# Demo Mode

## Purpose

Let a tester try TransferX end to end on the real data (bid on a player, take a deal to completion) without signing in as the other club, and then put everything back. Decided with the product owner on 2026-10-27: in the same app and database as everything else, not a separate demo copy ([ADR 0009](../architecture/decisions/0009-demo-runs-journal-changes-reset-plays-them-back.md)).

Not the same as the [demo scenario generator](./demo-scenario-generator.md), which seeds fixed deals at every stage from a script.

## How it works

- **A demo run.** A tester presses **Start demo** (bottom-right of every page, full app and Lite). Everything they change from then on, and everything that sets off, belongs to the run. The pill shows "Demo · N changes"; **Reset demo** puts it all back, **End, keep changes** keeps it. A run left open resets itself after 14 days.
- **The journal** records each change as it's saved: a new row (deleted on reset), a changed row (only the columns that changed, before and after), a deleted row (put back). A change made in the same database step as a demo change is demo too, so a job expiring a demo offer and releasing its budget is recorded without that job knowing about demos.
- **The safety check.** Reset sets a column back only if it still holds the value the demo left. A column something real changed since is left as it is and listed in the report (Admin → Demo), as is a row real data now depends on.
- **House clubs.** Clubs TransferX plays in demos. In a tester's own run, the other side of an offer, bid or enquiry must be a house club, so no real club is drawn into a demo; and nobody outside a demo can bid on a listing made in one. Only a club nobody uses (its owner has never been active, and it has no staff) can be a house club.
- **Play as a house club.** From the Demo pill, a tester opens a house club in its own tab and plays the other side by hand: accept, counter, sign. That tab belongs to the run, says so in a banner, and stops working when the run ends.

## Who can do what

| Who | Can |
|---|---|
| TransferX staff | Start a demo; choose house clubs and testers in Admin → Demo (with a reason, audited); reset anyone's demo |
| Testers (`users.can_demo`, set by staff) | Start, reset and keep their own demo; play house clubs in it |
| Everyone else | Nothing: no Demo pill |

The whole feature is off unless the server sets `DEMO_ENABLED=true`. Off, nobody can start a demo and nothing is journaled; open runs wait to be reset.

## House clubs answer on their own

Added 2026-11-02 (`backend/app/demo/house.py`, job `demo_house_clubs`, every 5 seconds with `DEMO_ENABLED`). When it's a house club's move on an offer or deal an open demo made, the club makes it, as its owner, through the same actions a person uses. Every move is journaled under the run (Reset undoes it) and says "Automated (demo): …" in the offer's messages or the deal's notes.

**An offer for one of its players.** Priced against the listing's asking price, else the model's value, else his last transfer fee, else his market value:

| Personality | Accepts at | Counters at | Turns down below |
|---|---|---|---|
| Hard-nosed | 110% | 120% | 80% |
| Fair (default) | 95% | 100% | 70% |
| Eager to sell | 85% | 95% | 60% |

A counter is always above the offer and rounded to £0.5m. After two counters the club takes anything above the midpoint and walks away otherwise. A loan offer is accepted. With no price to judge by, a hard or fair club counters once (130% / 115%), then accepts; an eager one accepts.

**Its side of the deal.** The player's agent proposes a 5% commission paid by the buying club; he accepts a counter within a point of that and meets a lower one halfway, then takes what's offered after two rounds. Once the clubs move on to personal terms, the agent asks for four years at 10% over the player's current wage, which the buying club answers ([ADR 0012](../product/decisions/0012-commission-and-personal-terms-are-negotiated.md)). The player's side takes a club's terms at 95% of its ask and meets lower ones halfway, again taking what's offered after two rounds; a player with no agent answers for himself. The club signs its side of the transfer agreement. The buying club's own steps (answering the commission and the terms, the medical, registration, completing) stay with the tester; so does proposing terms when the player has no agent.

**Agents and players someone is signed in as** answer for themselves. "Signed in" means the account was active in the last two hours (`house.SIGNED_IN`; a session refreshes at least hourly). Until 2026-11-13 it meant "has ever signed in", so one tester trying an agent's side once stalled every demo deal for all his clients.

**A player the tester lists** (added 2026-11-03). Two house clubs make offers, each at its opening share of his price (asking price, model value, last fee or market value), a little apart: hard-nosed 85%, fair 95%, eager 105%, give or take 4%. On a fixed-price listing they offer the asking price. A tester's counter is accepted up to the club's top (95% / 105% / 115%), met halfway otherwise ("Our best is £…"), and after two counters the club walks away. Once a deal starts, the buying house club does every buyer's step: moves it on, agrees the agent's commission, proposes personal terms (four years, 10% over his current wage), signs, records a passed medical, submits the registration and completes. The tester signs their side as the seller.

**Auctions** (2026-11-04 to 2026-11-08): house clubs bid in a tester's auction. Removed when auctions were retired ([product ADR 0011](../product/decisions/0011-auctions-retired.md)).

**Rival bidders** (added 2026-11-03). When the tester bids for a house club's player, another house club bids too, at 95–115% of his price: **sometimes** (about one offer in three, the default), **always** or **never**, set in the Demo pill (`PATCH /demo/run {"rivals": …}`, migration `0107`). The seller weighs the best offer. If the rival's is higher it says only "We have a better offer on the table. Can you improve?" (never naming the club or the figure) and counters just above it; after two counters it takes the rival's and tells the tester "We've accepted another club's offer." If the tester's offer wins, the rival's is turned down.

**Make them answer now** (added 2026-11-04; rules and rivals added 2026-11-30). On an offer in your own demo where it's the house club's move, a "Demo: make {club} answer now" panel on the offer page (full app and Lite) shows what its rules would do ("Its rules say: counter at £10m").
- **Its answer:** you make it **accept**, **counter** (at the fee you type, or its own price) or **reject** (**walk away**, if it's buying) straight away.
- **With a rival's offer on the table:** the panel lists the rival offers, and **Sell to the rival** has it take the best one and turn yours down.
- **The message:** "Automated (demo, the tester's choice): …".
- `GET /demo/offers/{id}` (`rules`, `rivals`, `rival_clubs`), `POST /demo/offers/{id}/make` (`sell_to_rival` too).

**One player, one demo.** A tester can't bid for a player who is in another tester's open demo: "He's in another tester's demo right now."

**Speed.** In the Demo pill, house clubs answer:
- **Straight away** (the default): the next tick.
- **After a few minutes:** 3 minutes after the tester's last move, as a real club would take its time. On a deal, "the tester's last move" is their latest audit event on it, so the house's own steps in a row follow each other at once instead of waiting 3 minutes each.
- **When I say** (added 2026-11-30, opt-in):
  - **Nothing moves on its own:** house clubs, agents and players stay put. That covers answering an offer or enquiry, bidding for a listed player, rival bids, and every deal step.
  - **What moves them:** the tester's own controls (below, and the waiting list), or a reminder.
  - **Why:** for presenting a demo one step at a time.
- `PATCH /demo/run {"speed": "instant" | "realistic" | "manual"}`, migration `0106`. `speed` is a free string column, so no migration for `manual`.

**Make them move now on a deal** (added 2026-11-13; choosing the move added 2026-11-30). On a deal in your own demo where the house has the next move (the house club's, the agent's or the player's), a panel under the status card says who and what its rules would do. It acts at once, even for an agent or player someone is signed in as.
- **Make them move now:** follows its rules.
- **Or choose the move and its figures:**

| The house's move | Choices | Figures you can set |
|---|---|---|
| The agent proposes his commission | propose | commission % |
| The agent answers the club's counter | accept, counter | commission % |
| The agent (or a buying house club) proposes personal terms | propose | wage a week, years (1–5) |
| The player's side answers the club's terms | accept, counter | wage a week |
| A buying house club answers the player's terms | accept, counter | wage a week |
| A buying house club's medical | pass, fail | — |
| Moving on, signing, registering, completing | go | — |

- **The deal's note:** "Automated (demo, the tester's choice): …".
- **How it's built:** `house._plan_deal_move` works out the move without changing anything, and `_deal_step` makes it, with the house's rules or the tester's choice.
- `GET /demo/deals/{id}` (`move`: `kind`, `who`, `rules`, `choices`, `default`, `values`), `POST /demo/deals/{id}/make` (`{"choice", "values"}`, both optional; 409 when it's your move or the choice or a figure isn't allowed).

**Get an offer for a listed player** (added 2026-11-30). On a listing in your own demo, a "Demo: get an offer for him" panel has the house club you pick make an offer now. It's at the fee you type, or its rules' opening bid (the asking price on a fixed-price listing). Each house club bids once. `GET /demo/sales/{id}`, `POST /demo/sales/{id}/house-offer`.

**Add a rival offer** (added 2026-11-30). On your offer for a house club's player, "Demo: another club bids for him" has another house club bid now, at the fee you type or 95–115% of his price. The selling club then weighs it, by its rules or your choice ("Sell to the rival"). `POST /demo/offers/{id}/rival`.

**Waiting on the house** (added 2026-11-30). The Demo pill lists everything in your demo where the house owes a move: offers it hasn't answered (with what its rules say), deal steps, enquiries it hasn't replied to, and listings no house club has bid on yet.
- **Each item:** a link to the page, and **Let them move** (**Get its offers** on a listing), which makes the move its rules say now.
- `GET /demo/waiting`, `POST /demo/waiting/{offer|deal|enquiry|listing}/{id}/move`.

**Adopt a deal into your demo** (added 2026-11-14). A deal your club is part of that no demo made (one of the seeded scenario deals, or one from before your demo) can be added to your open demo from its page: "Demo: play the other side of this deal" → **Add to my demo**. From then on it behaves like a deal your demo made: TransferX plays its agent and its player (and a house club, if one is party; never a club people use), "Make them move now" and reminders work, nobody outside the demo can act on it, and **Reset puts it back as it was when you adopted it**. The journal records the adoption as an `adopt` entry (`journal.RUN_ROW_OPS`), so every check that asks "is this a demo's row?" counts it. It can't be adopted when another tester's demo has the player, or when it's no longer in progress. `GET /demo/deals/{id}` (`can_adopt`, `adopt_reason`), `POST /demo/deals/{id}/adopt`; audited as `DEMO_ADOPTED`.

**Enquiries** (added 2026-11-13). A house club answers an enquiry about one of its players: the first time with roughly what it would take (its counter level: hard-nosed 120% of his price, fair 100%, eager 95%), after that "Our position hasn't changed. Send us an offer…". It never closes one.

**Reminders** ([move reminders](./move-reminders/README.md), added 2026-11-13). In a demo, "Send a reminder" is there straight away (one minute between reminders, not 24 and 48 hours), and the house answers it at once, skipping "After a few minutes". It doesn't make an agent or player someone is signed in as move. The automatic 3- and 7-day reminders leave demo transactions alone.

## Kept out of shared figures

Added 2026-10-29. While a run is open, the deals it made don't count in what everyone sees: valuations (including the 22:00 refresh), Ask TransferX's comparable transfers and recent-transfers answers, Recent Transfers and its analytics. A player in an open demo's deal isn't checked for real-world moves either: the demo moved him, not real football. Keeping a run makes its deals count; resetting removes them. All of these use one filter, `demo.service.shared_deals`.

**Test transfers.** Transfers made while trying TransferX before demo mode existed can't be reset, but staff can mark one as a test in Admin → Deals (with a reason, audited: `deals.is_test`, migration `0105`). A test transfer is left out of the same figures. Nothing else changes: the player, the money and the clubs' records stay as they are. On 2026-10-29 production had four completed transfers, all between the clubs the team tests with: Saka and Rice (Arsenal → Liverpool), Havertz (Arsenal → Chelsea) and Acheampong (Chelsea → Liverpool).

## What reset can't undo

- Emails and pushes already delivered.
- Audit log entries, monitoring and analytics: append-only, so they keep what happened.
- Model calls already made.

## API

| Endpoint | What |
|---|---|
| `GET /demo/run` | Your active run (changes, auto-reset date) and whether you may start one |
| `POST /demo/run`, `/demo/run/reset`, `/demo/run/keep` | Start, reset, keep |
| `GET /demo/offers/{id}`, `POST /demo/offers/{id}/make` | Make the house club accept, counter or reject an offer now |
| `GET /demo/deals/{id}`, `POST /demo/deals/{id}/make` | The house's next move on a deal (who, its rules, the choices), and make it now, its way or yours; whether the deal can be adopted |
| `GET /demo/sales/{id}`, `POST /demo/sales/{id}/house-offer` | House clubs that could bid for your listed player; have one bid now |
| `POST /demo/offers/{id}/rival` | Another house club bids against your offer now |
| `GET /demo/waiting`, `POST /demo/waiting/{kind}/{id}/move` | What the house owes in your demo; let it make that move now |
| `POST /demo/deals/{id}/adopt` | Add a deal your club is part of to your demo |
| `GET /demo/house-clubs`, `POST /demo/house-clubs/{id}/play-as` | House clubs; a two-hour token to play one inside your run |
| `GET /admin/demo` | Runs with their reports, testers, every club and whether it's in use |
| `PATCH /admin/demo/clubs/{id}`, `PATCH /admin/demo/testers/{id}` | House club on or off (and personality); tester on or off. Reason required |
| `POST /admin/demo/runs/{id}/reset` | Reset anyone's run |
| `POST /admin/deals/{id}/test` | Mark a deal as a test transfer, or not. Reason required |

Code: `backend/app/demo/` (`journal.py`, `service.py`, `router.py`), migration `0104`.

## Not built yet

Nothing planned. Ideas: house clubs making the first approach for a tester's unlisted players; house clubs replying to messages on offers and deals.

> **TODO:** a real club can still make an offer *to a tester's club* during a demo, outside it; only bids on demo listings are refused. Fine while testers' clubs aren't used by anyone else.
