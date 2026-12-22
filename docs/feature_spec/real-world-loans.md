---
title: "Feature Spec: Recording real-world loans"
last_updated: 2026-12-22
status: Implemented 2026-12-20 (PR #119); written after the fact and completed 2026-12-22 (review TX-23)
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Recording real-world loans

## Purpose

When the data feed shows a player out on loan in real life, TransferEx staff record it (Admin → Real-world moves). It becomes a `PlayerLoan` with no deal (`players/real_world.record_loan`, `loans/service.start_real_world_loan`), so the squads on TransferEx match real life. This spec was written after the code shipped, to set out what happens in each direction and at the end of a loan.

## Directions

| Direction | While the loan runs | When it ends (`loans/service.end_loan`) |
|---|---|---|
| **TransferEx → TransferEx** | The parent's contract is paused. The loanee gets a loan contract ending on the loan's end date, with the parent's wage × the wage split. Each club's wage budget moves by that share. | The loan contract ends. The parent's contract comes back if it hasn't expired, and the share goes back to the parent. |
| **TransferEx → outside club** | The parent's contract stays active, and it can still sell him. The outside team is stored as `loanee_world_team_id`. | Nothing changes on TransferEx. |
| **Outside club → TransferEx** | The loanee gets a registration contract with no ownership: it can't sell him (`parent_club_id` is empty). Its wage is the one staff enter, if any, held against its wage budget. The outside team is stored as `parent_world_team_id`. | The registration ends and **he goes back to the outside club**: his world team is set back from the loan record, so he is external, never a free agent. |

## Rules

- **The end date** must be in the future. When there's a TransferEx parent, it can't be after his contract there ends, as with loan offers. Otherwise he'd come back to no contract and become a free agent.
- **Inbound loans need a parent club on record.** With none, recording is refused ("Set his club first"), because there would be nowhere to send him back to. An older inbound loan without one ends with him external, for staff to fix.
- **Not recorded:** a player in an open TransferEx deal, one already on a TransferEx loan, or a move the feed doesn't show as a loan.
- **Every recording is audited** (`real_world_loan.recorded`, with its reason). The TransferEx clubs involved are notified.

- **An inbound loan's wage** (decided 2026-12-22): staff can enter the weekly wage the borrowing club pays (`loanee_wage_weekly`, single loans only). It's held against that club's wage budget and released when the loan ends. It's refused for other directions, where the wage comes from his contract.
- **Recording several at once** (decided 2026-12-22): up to 200, with one end date, wage split and reason. Staff first see each player, where he's going and on what terms, then confirm. Inbound loans recorded this way have no wage; to add one, record the loan on its own.

## Related documents

- [`loan-transfers.md`](./loan-transfers.md): loans agreed on TransferEx
- [Product ADR 0009](../product/decisions/0009-real-world-moves-flagged-applied-by-staff.md): real-world moves are flagged and applied by staff
