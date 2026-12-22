---
title: "ADR 0015: Market and Deal Rules D1 to D5, and the Offer Wage"
last_updated: 2026-12-22
status: Accepted
owner: "TODO — assign a Product Owner"
---

# ADR 0015: Market and Deal Rules D1 to D5, and the Offer Wage

## Context

Five product rules, D1 to D5, shipped in P1 and P2 (December 2026) on Antigravity's defaults, with no decision record. The 2026-12-21 review flagged this (TX-15). On 2026-12-22 the product owner went through each rule as built and confirmed it. They also decided the offer wage question (D2) and three smaller rules.

## Decision

1. **D1, market visibility.** `/sales` and `/transfers` are for signed-in members only. The two clubs can mark a completed fee undisclosed. Then only they and TransferEx staff see it, wherever a completed fee shows.
2. **D2, personal terms.** The wage, signing bonus and contract length are agreed between the buying club and the player's side. The selling club sees where the terms stand, never the figures. **An offer names no wage**: it is set first in personal terms, and the buyer's wage budget is held then. This replaces the opening wage that offers carried before.
3. **D3, confirmed deals.** Neither club can call off a `CONFIRMED` deal alone. One club asks the other to cancel; if the other agrees, the deal collapses. TransferEx staff can also cancel it. Before `CONFIRMED`, either club can walk away.
4. **D4, where a deal starts.** Accepting an offer opens the deal at agent negotiation (if the player has a mandated agent) or personal terms. The fee and its structure were agreed on the offer, so there's no separate agreement step. Moving a deal needs `DEAL_WRITE`, so scouts and read-only staff can follow a deal but not move it.
5. **D5, the Finance role.** Finance approves spending, records instalments and clauses, edits club details, confirms squad contract data and requests club verification (`APPROVE_ACTIONS`, `FINANCE_WRITE`, `CLUB_ADMIN`). It doesn't make offers or move deals.
6. **Rival bid levels.** A buyer sees where their bid stands against rivals only if it's at least **half** the asking price or reference value. Before, a quarter was enough.
7. **Real-world loans.** When staff record a loan into a TransferEx club from an outside club, they can enter the weekly wage the borrowing club pays. It is held against that club's wage budget until the loan ends. Recording several loans at once shows each player and his terms for checking first.

## Consequences

- An offer holds only the fee and its add-ons. The wage check happens at personal terms ("your budget does not cover the personal terms"). Offers already open with a wage carry on unchanged.
- A lowball bid between a quarter and half the asking price no longer learns where rival bids stand.
- These rules are no longer provisional. Changing one needs a new ADR.

## Related documents

- [`transfer-lifecycle.md`](../workflows/transfer-lifecycle.md): the rules in the deal stages
- [`negotiation-and-offers.md`](../workflows/negotiation-and-offers.md): what an offer carries
- [Real-world loans spec](../../feature_spec/real-world-loans.md)
- [Review TX-15, TX-23, TX-34](../../reviews/2026-12-21-antigravity-48h-and-full-project-review.md)
