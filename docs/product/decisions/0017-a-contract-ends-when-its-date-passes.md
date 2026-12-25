---
title: "ADR 0017: A Contract Ends When Its Date Passes"
last_updated: 2026-12-25
status: Accepted
owner: "TODO — assign a Product Owner"
---

# ADR 0017: A Contract Ends When Its Date Passes

## Context

Nothing ended a contract that had run out. The player stayed in the squad and his wage stayed on the club's bill. Nobody could sign him either: the pre-contract route refused an expired contract, and the free-agent route refused a contracted player ([2026-12-25 review](../../reviews/2026-12-25-post-pr140-code-and-product-gaps-review.md), B-01).

## Decision

1. **A contract runs through its end date.** The day after, a daily job (`expire_contracts`) ends it: the player becomes a free agent and his wage comes off the club's bill.
2. **What was open closes with it:** offers for him expire and release the money they held, his listing is withdrawn and enquiries close. His club and the clubs that made offers are told, and it's audited (`CONTRACT_EXPIRED`).
3. **Three things finish first:** a loan, an agreed permanent or loan transfer, and a pre-contract waiting to complete. His contract stays until that ends or completes.
4. **His old club has no further claim,** including the club that first added him to TransferEx. The data refresh doesn't put him back there.
5. **A contract with no end date never ends by itself.**

## Alternatives considered

- **Ask staff to confirm each one.** Safer against wrong dates, but it leaves the player unsignable until somebody acts, which is the fault being fixed.
- **Collapse an agreed transfer when the contract ends.** Both clubs have agreed it, and it already runs out at the window's close (ADR 0014).

## Consequences

- **End dates matter more.** A wrong date now makes a player a free agent. Clubs and agents already see contracts that end soon.
- **A paid transfer can complete a little after the contract's date.** In real football the player would be free by then. We accept that rather than undo an agreed deal.
- **Undoing one is manual:** staff bring the player back into the squad with a new contract.
- **Code:** `players/contract_expiry.py`, `offers/service.close_offers_for_ended_contract`, `players/service.get_owning_club_id`, `vendor/sync._clubs_he_left`. No migration.
