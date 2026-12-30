---
title: "Valuation: the fair-value model and its data"
last_updated: 2026-12-30
status: market-v2 live; market-v3 (last-fee anchor) built and switched off after its production backtest; market-v4 in draft
owner: "TODO — assign a Product Owner"
---

# Valuation

## Purpose

Everything about TransferX's fair value in one folder: the model, the signal it feeds, the data it could draw on, and the plan and log of the `market-v3` work.

## Where things stand

- **Live:** `market-v2`. Each player's last transfer fee is shown beside the value, with its source. Staff can record a fee by hand from Admin → player → Transfer fees.
- **Built, switched off:** the `market-v3` last-fee anchor, behind `VALUATION_FEE_ANCHOR_ENABLED` (default `false`). In the production backtest of 2026-11-22 it did worse than `market-v2` on the 12 repeat transfers it applied to (33% within ±25%, against 42%). Run it again once there are at least 15 ([the switch](../../operations/environments-and-deployment.md#the-last-fee-anchor-switch)).
- **Draft:** [`market-v4`](./market-v4.md). The fix for duplicate statistics rows is built (migration `0139`); the model changes are to be tried one at a time behind a switch. The first set of numbers tried did not beat `market-v2` on real fees, and neither did a playing-time factor.
- **Running out:** recent transfer fees. API-Football has published almost none since January 2025, and the model compares with the last three years only ([options](./market-data.md#where-recent-fees-could-come-from-2026-12-30)).
- **Not built:** licensed market values from a provider. PlayerElo is the recommended pilot.

## Documents

| Document | What it is |
|---|---|
| [`model.md`](./model.md) | The model: `market-v2` stage by stage, the `market-v3` last-fee anchor, calibration and backtests |
| [`market-v4.md`](./market-v4.md) | Draft: the duplicate statistics fix, and the `market-v4` experiment with its first trial results |
| [`fair-value-vs-asking-signal.md`](./fair-value-vs-asking-signal.md) | The signal the model feeds: endpoints, permissions and UI |
| [`market-data.md`](./market-data.md) | Licensed market data and the last-fee anchor: the design, and how what was built differs from it |
| [`report-sample.md`](./report-sample.md) | A sample "valuation stack" report with worked cases |
| [`brief.md`](./brief.md) | The product owner's request of 2026-11-10 |
| [`execution-plan.md`](./execution-plan.md) | The plan for `market-v3` and staff-entered fees, with its three addenda |
| [`execution-log.md`](./execution-log.md) | What was built and verified, round by round; §11 is current |

## Code

| Path | Role |
|---|---|
| `backend/app/valuation/` | Engine (`engine_v2.py`), constants, features, service, API |
| `backend/app/players/last_fee.py` | A player's last fee: vendor rows, staff rows and completed TransferX deals |
| `backend/scripts/valuation_backtest.py`, `valuation_outcome_report.py` | Read-only backtest and before/after report |
| `frontend/src/components/players/ValuationBreakdownPopover.tsx` | The value build-up shown to clubs |

## Related

- [Injury-availability risk profile](../injury-availability-risk-profile.md): availability terms the model shares
- [Scheduled data refresh](../scheduled-data-refresh.md): the daily recompute
- [Deal feasibility](../deal-feasibility.md) and [news headlines](../news-headlines.md): drafts split out of the first v4 spec
