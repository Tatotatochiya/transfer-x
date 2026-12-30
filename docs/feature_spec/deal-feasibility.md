---
title: "Feature Spec: Deal feasibility (\"Can we sign him?\")"
last_updated: 2026-12-30
status: Ready to build, once D1 and D2 are confirmed
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Deal feasibility ("Can we sign him?")

## Purpose

Fair value answers "what is he worth?". This answers "how realistic is it for **our club** to sign him now?", with a band and the reasons for it.

It uses data the app already has. It doesn't wait for [`market-v4`](./valuation/market-v4.md); if that adds league tables, club strength here can use them later.

## Scope

- **First version:** players at clubs on TransferEx, and free agents.
- **Not yet:** players at other clubs. Only 86 of 9,429 have a contract date, and they can't be bought here until their club joins or they are brought in. Show nothing for them.
- **No result** for our own players.

## Rules

1. **Separate from fair value.** It never changes a valuation.
2. **A band with reasons, never a percentage.** There is no record of real approaches to base one on.
3. **Fixed rules decide.** The AI may later explain the result, never change it.
4. **It says when it doesn't know.** An unknown part is left out and its weight shared among the rest. With under 60 of 100 points known, show "Not enough information".

## Confidentiality

| May be used | Must never be used |
|---|---|
| What this club can already see: listing, asking price, contract end date, release clause | The selling club's budget, wages paid, `club_valuation` or notes |
| Public data: minutes, squad depth, league, European competition, transfer windows | Any other club's offers, enquiries, deals, shortlists or interest, including that they exist |
| Our own transfer budget | An auction's reserve price or bids |

- **Hidden listings.** A seller can shut a club out of a listing. That club gets the same result as if he weren't listed. Read listings only through `players.service.open_listing_terms` with the viewer's club: it applies this and leaves out auctions.
- **Contract dates and release clauses** are already visible to rival clubs (`test_contract_confidentiality.py`).
- **Our budget** is visible to everyone at our club already, as with wage fit, so everyone at the club sees the affordability reason. Agents, players and signed-out visitors get no result.

## How it is scored

Each part scores 0 to 1, in straight lines between the points given, and is multiplied by its weight.

| Part | Weight | Score |
|---|---|---|
| Contract and availability | 25 | Listed, free agent, or a release clause within our budget: 1. Otherwise by years left: 0 → 1, 0.5 → 0.9, 1 → 0.7, 2 → 0.4, 3 → 0.2, 4 or more → 0.1. No date: unknown |
| Importance to his club | 20 | By share of league minutes: 25% or less → 1, 50% → 0.6, 70% → 0.35, 85% or more → 0.1. Add 0.1 if three or more teammates in his position have 900 league minutes this season, take off 0.1 if none do. At least 0.7 if he is listed |
| Pull of our club | 20 | Our level minus his club's: −0.2 or less → 0, equal → 0.5, +0.2 or more → 1. At least 0.4 if he plays under 35% of minutes |
| Rivalry | 15 | Rival clubs 0, same league 0.6, different league 1 |
| Affordability | 15 | Expected cost ÷ our remaining transfer budget: 50% or less → 1, 100% → 0.4, 125% or more → 0 |
| Timing | 5 | 0.3 for a regular starter during a winter window, otherwise 1 |

**Band:** 70 or more is Feasible, 45–69 Challenging, 25–44 Unlikely, below 25 Very unlikely.

**Limits.** These override the total. Without them, a first trial called more than half of players Feasible.

| When | At best |
|---|---|
| Not listed, and a year or more left or no contract date | Challenging |
| As above, and a regular starter (70% of minutes or more) | Unlikely |
| At a rival club and not listed | Unlikely |
| Expected cost is over our remaining budget | Unlikely |
| Two or more of the last three | Very unlikely |

**Details**

- **Club level** is the league's coefficient (`LEAGUE_COEFFICIENTS`) plus 0.2 for the Champions League, 0.1 for the Europa League or 0.05 for the Conference League, from this season's `TeamSeasonFixtures`.
- **Share of minutes** uses the club he has played most for this season. After a move he has no minutes at the new club, and would look like a fringe player. Leave out matches missed injured. Before his club has played 5 league matches, use last season. No minutes in either: unknown.
- **Expected cost** is the lower of asking price and release clause, else fair value.
- **Free agents** have no selling club, so importance, rivalry and pull are left out, and cost is nil.
- **Matching our clubs to statistics teams:** `real_world.club_teams`, which matches 23 of 24 to a team with league minutes. No match: pull is unknown.
- **Rival pairs** start as a short list in code, by club. Staff editing can follow.

## Trial on production, 2026-12-30

Read-only, about 700 players for each of three buying clubs of different sizes. The trial used one season's minutes, didn't leave out injuries, and used a sample list of rivals.

| Buying club | Feasible | Challenging | Unlikely | Very unlikely |
|---|---|---|---|---|
| Champions League club | 10% | 60% | 27% | 1% |
| Mid-table club | 10% | 64% | 24% | 1% |
| Smaller club | 10% | 65% | 23% | 1% |

- Haaland came out Unlikely for all three.
- About 180 players had no contract date and about 180 no fair value; all still had enough for a band.
- Most players are Challenging, so the reasons matter more than the band. That is expected: most players aren't for sale.

## Decisions

> **TODO (D1): the rules.** They are judgement, not measured. Before release, two football people each band the same 30 cases without seeing the results. Aim for the same band, or the one next to it, in 27 of 30.

> **TODO (D2): rivals.** Confirm the list of rival clubs.

## API

- `GET /players/{player_id}/feasibility`: club members only (403 otherwise). Returns the band, any limit that applied, and each part with `known`, `helps` (`for`, `neutral`, `against`) and a plain reason. The total isn't returned, so it can't be shown as a percentage.
- `POST /players/feasibility/batch`: up to 50 players, for shortlists, in a fixed number of queries.
- Worked out on request and not stored, so it can't go stale.
- Code in `backend/app/feasibility/`: a pure engine, and a separate module that gathers inputs, as valuation does.

## Screens

- **Player page:** a "Can we sign him?" card directly above "AI squad fit" (`PlayerMarketDetailPage`). The band, then the two or three strongest reasons, limits first. "All reasons" opens the rest, with unknown parts listed as "Not known".
- **The same card** later holds the [club facts](./club-facts.md) that matter to this deal, and [headlines](./news-headlines.md) if they are built. One place, not three panels.
- **Shortlist review:** a column.
- **Example:** "Unlikely. Not listed, 3.5 years left. Plays 88% of league minutes. Within your budget."
- Read [`docs/design-system/`](../design-system/) first. The band must not rely on colour alone.

## Build steps

1. Engine, inputs, rival list and tests.
2. The two endpoints and the confidentiality tests.
3. The player page card, then the shortlist column.
4. Optional: an AI explanation of the reasons. It receives only what the card shows, and is cached per club.

One commit per step.

## Success criteria

- Another club's result is **identical** after: changing the seller's budget, wages, `club_valuation` or notes; adding a rival's offer, enquiry, deal or shortlist entry; listing the player while shutting that club out.
- Nothing in a reason is something the viewer couldn't already see.
- Each limit has a test, and so does a player who has just moved clubs.
- A batch of 50 makes no more queries than a batch of 5.
- No valuation changes.

## Related documents

- [Club facts](./club-facts.md)
- [News headlines](./news-headlines.md)
- [Valuation](./valuation/README.md)
- [Permissions model](../security-and-compliance/permissions-model.md)
