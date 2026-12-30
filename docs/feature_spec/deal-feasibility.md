---
title: "Feature Spec: Deal feasibility"
last_updated: 2026-12-30
status: Draft
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Deal feasibility

## Purpose

Fair value answers "what is he worth?". Deal feasibility answers "how realistic is it for **our club** to sign him now?", with a band and the reasons for it.

It uses club strength and starter share from [`market-v4`](./valuation/market-v4.md). Don't start until that work has settled both, even if `market-v4` itself isn't released.

## Rules

1. **Separate from fair value.** It never changes a valuation.
2. **A band with reasons, never a percentage:** Feasible, Challenging, Unlikely or Very unlikely.
3. **Deterministic.** The AI may explain the result but can't change it.
4. **Says when it doesn't know.** A missing input is shown as unknown and its weight is shared among the rest. With under 60 of 100 points known, show "Not enough information" and no band.

## Confidentiality

| May be used | Must never be used |
|---|---|
| What this viewer can already see: listing, asking price, contract end date, release clause | The selling club's budget, wages paid, `club_valuation` or notes |
| Public data: minutes, squad depth, league position, European level, transfer windows | Any other club's offers, enquiries, shortlists or interest, including that they exist |
| The viewing club's own budget | An auction's reserve price or bids |

- **Hidden listings.** A seller can shut a club out of a listing. That club must get the same result as if he weren't listed. Read listings only through `players.service.open_listing_terms` with the viewer's club, which already applies this and leaves out auctions.
- **Release clauses and end dates** are already visible to rival clubs on the player page (`test_contract_confidentiality.py`).
- **Budget.** The result reveals something about the club's own transfer budget. Wage fit already does this for everyone at the club, scouts included.

> **TODO (D1):** product owner to decide whether scouts see the affordability reason, or only the band. Suggested: the same as wage fit.

## How it is scored

Six parts, 0–100 in total: 70 or more is Feasible, 45–69 Challenging, 25–44 Unlikely, below 25 Very unlikely.

| Part | Weight | Signals |
|---|---|---|
| Availability and contract | 25 | Free agent or listed; a release clause exists; under 12 months left is easier, 3 or more years and unlisted is harder |
| Importance to his club | 20 | Starter share; how many others at his position have 900 or more minutes |
| Pull of our club | 20 | Our club strength against his club's, including Europe |
| Rivalry | 15 | A list of rival pairs, kept by staff; same division and close in the table |
| Affordability | 15 | Expected cost against our remaining transfer budget |
| Timing | 5 | A January move for a regular starter is harder |

- **Expected cost** is the release clause if it is lower than the asking price, else the asking price, else fair value. No hidden mark-up for rivals: rivalry already has its own part.
- **A release clause counts once for availability** (it exists) and once for affordability (we can pay it).
- **Free agents** have no selling club: importance, rivalry and timing are left out and their weight shared.
- **Our own players** get no result.
- **Matching clubs to statistics teams:** use the existing map in `world/service.py` (`{vendor_team_id: club_id}`). If our club isn't in it, the pull part is unknown.

> **TODO (D2):** the weights and bands are judgement, not measured. Before release, have two football people band 30 real cases without seeing the results, and compare.

## API and screens

- `GET /players/{player_id}/feasibility`: club members only. Returns the band, each part with its reason, and which inputs were unknown. The score is returned to staff only, so it isn't read as a percentage.
- **Player page:** a compact line beside AI squad fit, opening to the reasons.
- **Shortlist review:** a column, with a batch endpoint so a list isn't one request per player.
- Follow [`docs/design-system/`](../design-system/). The band must not rely on colour alone.

## AI explanation (optional, second)

Three short points from the existing AI client: why, the likely route, and what to watch. It receives only the parts and reasons above, already filtered for this viewer. It is cached per club and player, and never shared between clubs. If the AI fails, the band and reasons still show.

## Build steps

1. The engine, rival pairs and tests, with no screen.
2. The endpoint, the batch endpoint and the confidentiality tests.
3. The player page and shortlist review.
4. The AI explanation.

One commit per step.

## Success criteria

- These leave another club's result and AI input **identical**: changing the seller's budget, wages, `club_valuation` or notes; adding a rival's offer, enquiry or shortlist entry; listing the player while shutting that club out.
- A viewer never sees a reason based on something they couldn't already see.
- Every reason names its input. Unknown inputs are shown as unknown.
- No valuation changes.

## Related documents

- [Valuation v4](./valuation/market-v4.md)
- [Player news](./player-news.md)
- [Permissions model](../security-and-compliance/permissions-model.md)
