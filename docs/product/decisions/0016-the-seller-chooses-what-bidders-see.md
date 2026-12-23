---
title: "ADR 0016: The Seller Chooses What Bidders See About Other Offers"
last_updated: 2026-12-23
status: Accepted
owner: "TODO — assign a Product Owner"
---

# ADR 0016: The Seller Chooses What Bidders See About Other Offers

## Context

Any club opening a listing saw how many clubs had made offers, including "0". A lone bidder was told "Yours is the only offer", which tells it not to raise, at the seller's expense. The ranking on the offer page was deliberate, but what it costs the seller was never weighed ([2026-12-23 review](../../reviews/2026-12-23-product-design-and-workflow-review.md), R-05).

## Decision

1. **The seller chooses, per listing**, what bidders learn about the other offers (`sales.bidder_visibility`, migration `0135`):
   - **Nothing** (the default).
   - **That there is other interest**: not how many, or how much.
   - **Where their offer ranks**: their place, the number of offers and the others' price ranges. Low bids still don't rank ([ADR 0015](./0015-market-and-deal-rules-d1-to-d5.md), rule 6); they see only that there is other interest.
2. **A bidder is never told it's alone.** A count is sent only with a rank, so never 0 or 1. With nothing to show, the answer is the same whatever the reason, and the buyer can't see the setting.
3. **Notifications follow the same choice.** "There is other interest" at the second level, places at the third, none at the first.
4. **A player who isn't listed shares nothing**, because his club was never asked.
5. The seller can change it while the listing is open. The change is audited.

## Alternatives considered

- **Hide only counts of 0 and 1.** Rejected: "nothing to show" would then mean "you're alone".
- **Keep ranking as the default.** Rejected: most sellers wouldn't notice the setting, and it's their leverage that is given away.

## Consequences

- Listings open when migration `0135` runs become "Nothing". Their bidders stop seeing a ranking until the seller turns it on.
- With ranking on, a bidder who had a rank and loses it can work out that the rival left. That comes with sharing a ranking.

## Related documents

- [`../workflows/negotiation-and-offers.md`](../workflows/negotiation-and-offers.md)
