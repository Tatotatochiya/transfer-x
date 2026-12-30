---
title: "Feature Spec: Valuation Model v2 (market-v2)"
last_updated: 2026-12-30
status: Implemented and shipped 2026-10-07; calibrated against production 2026-10-17 (see Calibration); market-v3 (last-fee anchor) built 2026-11-10 and switched off, as it did worse in the 2026-11-22 production backtest
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Valuation Model v2 (`market-v2`)

## Purpose

Replaces the fair-value engine behind the [Fair-Value-vs-Asking Signal](./fair-value-vs-asking-signal.md) (`boxscore-v1`) with a model that prices what a transfer market actually pays for: multi-season evidence, position-specific ageing, youth potential, trajectory, recent form, contract length, availability, and the fees comparable profiles have really fetched. Everything else in that spec still stands: endpoints, permissions (D6), auction rules (D7), divergence bands, append-only history and the "estimate, never a verdict" tone (D5).

`market-v2` remains deterministic and fully explainable (no trained model). Every factor is persisted as a *driver*, so any number can be rebuilt by hand, and every stored row replays exactly from its own `inputs_json`.

`market-v3` is this model plus one stage: the player's own last fee, restated to today and bounded (see [Last-fee anchor](#last-fee-anchor--stage-g2-market-v3)). Players without a usable fee are valued exactly as before. **`market-v3` is switched off:** `VALUATION_FEE_ANCHOR_ENABLED` defaults to `false`, and while it is off the fee is not loaded into the features, so every row is computed, labelled and replayed as `market-v2` (`test_fee_anchor_switched_off_stores_a_market_v2_row`). It stays off because it did worse than `market-v2` in the [production backtest](#calibration-archetypes-not-a-backtest) of 2026-11-22.

## Why v1 needed replacing

| v1 behaviour | Effect |
|---|---|
| One season, one stats row (the biggest-minutes row of the latest season) | A 500-minute hot streak priced like a full season; history and mid-season moves ignored |
| Step age table with no potential: ≤18 → ×0.80, 24–27 → ×1.00 | An elite 18-year-old was worth *less* than the same output at 26, the opposite of the market |
| `(score/50)^2.2` curve | The box-score score compresses the top end (elite ≈ 72, average ≈ 48) while fees differ ~10× across that gap. v1 priced Example A (24 PL goals at 25) at £66.5m |
| Three league tiers | Ligue 1 priced the same as the Premier League |
| No contract, injury, form or market inputs | A player with 6 months left was valued the same as one with 5 years; data already in the DB went unused |

## The model

```
fair_value = anchor[position]
           × league_coefficient
           × curve(performance)        multi-season, shrunk for sample size
           × age_factor × potential    position-specific peak; youth premium
           × trajectory × form
           × contract × availability
           × market_rate               comparable transfers, leave-own-out
           × fee_anchor                market-v3: his own last fee, restated
           (capped at a published release clause)
```

All tunables are in `backend/app/valuation/constants_v2.py`. The engine (`engine_v2.py`) is pure; DB access lives in `features_v2.py`.

| Stage | Input (all already in the DB) | Rule |
|---|---|---|
| A. Performance | `PlayerStats`, up to 3 seasons | v1's per-position feature tables score each season. Rows within a season are aggregated (counts summed, rates minutes-weighted), so a mid-season move or a European run counts in full. Seasons blend by minutes × recency (1.0 / 0.55 / 0.30), then shrink toward a prior of 40 with 600 minutes' weight |
| B. Intrinsic | League id of each season used | Per-league coefficient (PL 1.00, La Liga 0.80, Serie A/Bundesliga 0.75, Ligue 1 0.62, Championship 0.21, League One 0.08, League Two 0.04, …, unknown 0.13). A player whose seasons were in different leagues gets a weighted geometric mean of their coefficients: weighted by minutes × recency squared (1.0 / 0.30 / 0.09), so a promoted player isn't priced as Premier League on Championship form. Score → value multiple is log-linear between knots (50 → ×1.0, 60 → ×2.3, 70 → ×4.8, 80 → ×7.8, 90 → ×10.5). In League One and League Two a value may go below £100k: a £25k floor, rounded to £25k under £1m. Under £250k with under a year on his contract, the value is flagged "free transfer likely" |
| C. Age | `Player.birth_date` / `age` | No discount before peak end (GK 31, DEF 29, MID/FWD 28); then `exp(−0.08y − 0.015y²)`, floored at 0.18 |
| C. Potential | Age, score, minutes | `1 + 1.2 × youth × quality × evidence`: youth fades from 1 at ≤19 to 0 at peak start; quality needs a score above 35; evidence needs ~2,000 weighted minutes. An unproven teenager earns little of it |
| C. Trajectory | Latest vs previous season score | ±10% for a ±20-point swing (half for players over 23); needs 900+ minutes in both seasons |
| D. Form | `PlayerFixtureRating` (last 5 games, 20+ min) | Recency-weighted rating vs season average, ×0.08 per rating point, capped at ±8%. Deliberately small. From 2026/27 the season average is checked against his matches, and a 0 isn't a rating (`app/vendor/ratings.py`) |
| E. Contract | Active TransferX `Contract.end_date`, else vendor `Player.contract_expiry` ([ADR 0001](../../architecture/decisions/0001-vendor-data-never-overrides-transferx-contract.md) precedence) | Knots: 0y → 0.30, 0.5y → 0.50, 1y → 0.70, 2y → 0.88, 3y+ → 1.00. Unknown → neutral |
| F. Availability | `PlayerInjuryFixture` vs `TeamSeasonFixtures`, last 2 seasons | No discount at ≥90% available, up to −20% at ≤50%. Suspensions excluded using the [risk profile](../injury-availability-risk-profile.md)'s D4 terms. Any team-season count unknown → neutral (no guessing). A season with any League One or League Two football is left out, because API-Football records no matches missed there (`vendor/history.NO_INJURY_COVERAGE`) |
| G. Market rate | Completed TransferX deals (agreed fee) + vendor-reported fees ("€ 42M"), last 3 years | Each comparable is restated as *fee in today's £ ÷ the model's intrinsic value at the time*, using the stats the buyer had (pre-transfer seasons). Similarity-weighted median of that ratio, shrunk toward 1 by the effective number of comps, bounded to ×0.65–1.60. Needs ≥3 similar comps. A player's own transfers never price him. TransferX deals outweigh reported fees (×1.5) and win when both describe the same move |
| G2. Last-fee anchor (**`market-v3`**) | His own last permanent fee (`PlayerTransfer`, including staff-entered `vendor = 'manual'` rows), its date and basis, and the pre-move season's stats | The fee is inflated to today, adjusted by age, performance, league, contract and availability, and blended into the value in proportion to how informative it still is. Bounded to ×0.70–1.60; skipped below weight 0.25 and when he has outgrown the fee. See below |
| H. Confidence | — | Levels use v1's rules on the latest season (shared code). Band widens +10 pts at ≤21 (potential is uncertain) and narrows 3 pts when the market rate applied |

The release clause cap applies last: no buyer pays more than a published clause.

### Last-fee anchor — Stage G2, `market-v3`

The last fee is the strongest single piece of evidence about how clubs priced a player, but it is not his current value: time, age, form, contract and availability all move it. The anchor applies a bounded, visible adjustment after the comparable-market stage and before the release-clause cap. Players without a usable fee are valued exactly as `market-v2`; a test asserts it (`test_use_fee_anchor_false_reproduces_v2`).

```text
fee_today    = last_fee_gbp × (1 + 0.06) ^ years_since_fee
anchor_value = fee_today × age_ratio × performance_ratio × league_ratio
             × contract_factor × availability_factor

weight = source_credibility × basis_weight × recency_weight × evidence_weight
factor = exp(clamp(weight × ln(anchor_value / value_before), ln 0.70, ln 1.60))
```

| Input | Value |
|---|---|
| `source_credibility` | TransferX completed deal 1.00; staff-entered 0.80; API-Football report 0.65 |
| `basis_weight` | Permanent disclosed 1.00; release clause 0.40; any other basis 0 |
| `recency_weight` | `1 / (1 + years / 3)` |
| `evidence_weight` | `min(1, pre-move minutes / 1800)`; no pre-move stats on record → 0.60; fewer than 450 minutes on record → no anchor |
| Minimum weight | 0.25; below it the anchor is not applied and says so |
| `age_ratio` | Current position-specific age factor ÷ the factor at the transfer; 1.0 when either age is unknown |
| `performance_ratio` | `clamp((score / score_then) ^ 0.5, 0.80, 1.60)` |
| `league_ratio` | `clamp((coefficient / coefficient_then) ^ 0.25, 0.90, 1.10)` |
| Contract and availability | The player's current factors; both at the transfer date are assumed neutral (1.00), because historical contract and availability state is not stored |

The anchor is skipped, with the reason exposed as `fee_anchor.reason`, when:

- there is no fee, or it is zero/unparseable — free, loan, undisclosed;
- fewer than 450 minutes were on record before the move (the fee was for potential);
- he has moved on a permanent free transfer since the fee (`later_free_move`): the old fee no longer describes his market. A loan or an undisclosed ("N/A") move reported by API-Football does not trigger this;
- his newest move is a TransferEx deal whose fee the clubs kept undisclosed (D1): `last_transfer_fees` returns no fee for him, so neither that fee nor an older one anchors. A fee reported publicly after that move still counts. Undisclosed TransferEx deals are also left out of the comparables index;
- the weight falls below 0.25. The reason names the weakest multiplier, so a recent fee is never called "too old":
  - release-clause basis — "The {year} fee was a release clause, which says little about his market price";
  - evidence weight — "The {year} fee was paid on little playing time on record";
  - recency weight — "The {year} fee is too old to anchor on";
  - source credibility of zero (unknown source key) — "The {year} fee is too weakly sourced to anchor on";
- he has outgrown the fee: age ≤ 24, at least 2 years since the transfer, and a score improvement of at least 15 points. The fee described a different player; this is the Cole Palmer case in the [sample report](./report-sample.md#case-2--cole-palmer-when-the-last-fee-should-not-anchor).

The applied factor is a visible driver ("Last fee anchor ×1.16"), and the result is persisted as `inputs_json["fee_anchor"]` so the row replays exactly. Staff-entered fees are ordinary `player_transfers` rows with `vendor = 'manual'`; see [Licensed Market Data](./market-data.md#what-was-built-and-how-it-differs-from-this-spec).

### Confidentiality

Only contract fields already visible to rival clubs are read: end date and release clause (see `test_contract_confidentiality.py`). Wage, signing date, notes and the holding club's own `club_valuation` are never inputs; a test asserts the latter never appears in `inputs_json`.

### Auditability

`inputs_json` stores the full `FeatureSetV2` snapshot (every season's features, recent games, contract, availability), the driver waterfall, and the market-rate result. `compute_valuation_v2(features_from_snapshot(...), market=MarketRate(**...))` reproduces the stored row exactly. The whole comparables index is too large to store, so it is replayed from the stored market result.

## Calibration (archetypes, not a backtest)

`backend/scripts/valuation_archetypes.py` runs realistic full-season profiles through both models. The "market" column is a rough public consensus range: it shows direction and scale, and is **not** ground truth.

| Archetype | Market £m | v1 £m | v2 £m |
|---|---|---|---|
| Elite PL striker, 25, 4y contract | 90–130 | 50.3 | **103.3** |
| Wonderkid winger, 18, La Liga | 130–200 | 32.2 | **103.7** |
| Elite PL midfielder, 26 | 80–110 | 35.4 | **81.4** |
| Elite striker, 33, La Liga, 1y left | 12–25 | 18.3 | **18.1** |
| Solid PL centre-back, 28 | 30–45 | 21.8 | **41.4** |
| Average PL full-back, 30 | 6–14 | 9.1 | **9.3** |
| Championship striker, 24, 18 goals | 8–18 | 9.5 | **8.9** |
| Eredivisie attacking mid, 20 | 25–45 | 14.0 | **48.5** |
| Elite PL goalkeeper, 30 | 25–40 | 12.3 | **29.6** |
| Danish league striker, 22 | 3–9 | 4.4 | **6.2** |
| Elite winger, 29, 6 months left | 25–45 | 39.2 | **41.5** |
| Same winger, 29, 4 years left | 55–80 | 39.2 | **83.1** |
| PL midfielder, 26, 60% available | 20–35 | 29.4 | **38.0** |
| Teen breakout, 19, 600 PL minutes | 15–35 | 32.0 | **32.8** |

v2 lands in range for 10 of 14 (v1: 3), and the rest are within ~10% of the range, except the elite teenager. That superstar premium is out of reach for any box-score model without comparables; the market-rate stage is the mechanism that closes it once similar transfers are in the data.

**First backtest, on the dev database (2026-10-07).** The dev database has 83 reported fees, all from API-Football, mostly from 2024. Pre-transfer stats cover about 650 players a season for 2022–2024.

| | within ±25% | within ±50% | median bias |
|---|---|---|---|
| v1 | 8.4% | 16.9% | −64% |
| v2 intrinsic | 9.6% | 18.1% | −65% |
| v2 + market | 20.5% | 24.1% | −49% |

- v2 + market beats v1 on every overall measure. Both models still sit well below the fees paid, and most of all above £25m (−67%).
- v2's intrinsic value alone is no closer than v1's.
- After a dev recompute, the market rate sits at its ×1.60 ceiling for 1,276 of 2,425 players (53%), and the median factor is the ceiling itself. So for most players the bound, not the comparables, sets the final number. The intrinsic scale (`BASE_ANCHORS_V2`, `VALUE_CURVE_KNOTS`) runs low against real fees.

The production backtest below is what should set those constants.

**Calibrated against production (2026-10-17).** Production holds 84 fee-bearing transfers with pre-transfer stats (81 reported by API-Football, 3 TransferX deals), much like dev. The fees ran 3–5× the model at scores 35–45 and about right at 60–65: the curve fell too fast below 60, rather than sitting too low at the top. Players sold for a fee are rarely as weak as their box score makes them.

A robust fit of the gap against the score gave ×2.16 at 50, falling 5.9% a point. It was bounded to ×1.0–×3.5, so the top end (few transfers; the elite archetypes were already in range) keeps its value, and no player is lifted more than ×3.5. The ×2.16 moved into `BASE_ANCHORS_V2` (now 19.4m / 30.2m / 42.1m / 41.0m), so the curve is still 1.0 at 50 and the anchor still means "a score-50 player". Cross-validated on the transfers before it shipped, then re-run on production:

| | within ±25% | within ±50% | median bias |
|---|---|---|---|
| v2 intrinsic, before | 11.9% | 20.2% | −64.5% |
| **v2 intrinsic, calibrated** | **31.0%** | **44.0%** | **−9.4%** |
| v2 + market, before | 23.8% | 29.8% | −48.0% |
| **v2 + market, calibrated** | **26.2%** | **44.0%** | **−11.4%** |

- On a dev recompute, the market-rate ceiling (×1.60) now binds for 33% of players, down from 53%, and the median factor is ×1.14 instead of the ceiling.
- **Trade-off, chosen by the product owner:** fitting real fees makes mid-table players dearer than the archetype ranges. An average PL full-back, 30, goes from £9m to £22m (archetype range £6–14m), a solid PL centre-back to £47m (£30–45m), an injury-prone midfielder to £46m (£20–35m). The elite archetypes are unchanged and in range. Partial corrections were tried: three-quarters of the fit gave within ±25% of 24% and a −26% bias, so the full fit was kept.
- **Still to do:** fees under £5m are now over-predicted (+118%, 7 transfers), and £25m+ still under (−37%, 33). `LEAGUE_COEFFICIENTS` for smaller leagues look low (Belgium, Portugal, Scandinavia: fees 5–15× the model), but each has 2–4 transfers. Revisit both when there are more fees (TransferX deals, or a Transfermarkt licence). Re-run `python -m scripts.valuation_backtest` against production after each window.

**The English Football League (2026-11-29, dev database).**
- **The data:** after the EFL history backfill, the dev database has 152 fee-bearing transfers. 42 are from the Championship, 6 from League One and 2 from League Two.
- **New: a by-league table in the backtest.** `scripts/valuation_backtest.py` prints the median error and bias for each selling league, and the coefficient its fees imply (the coefficient × the median of fee ÷ intrinsic value).
- **What it showed:** at 0.36, players sold from the Championship were overvalued by 66% (v2 + market). Their fees implied 0.21.
- **Changes:**
  - **Championship:** 0.21.
  - **League One:** 0.08. Its six fees can't settle it: at 0.10 they were 62% over, at 0.06 42% under.
  - **League Two:** 0.04, half of League One. A judgement, with only two fees.
  - **The coefficient blends the seasons' leagues**, so a promoted player isn't valued on his latest league alone.
- **Blend weights:** three were tried. The score's own weights did worst outside England, and the latest league alone left the promoted-player problem. Recency squared did best overall.

| v2 + market against real fees | n | median error | bias | within ±50% |
|---|---|---|---|---|
| All, before | 149 | 89.2% | +1.0% | 30.2% |
| **All, after** | 152 | **88.9%** | **+0.5%** | **32.2%** |
| Sold from the Championship, before → after | 42 | 115.5% → **100.6%** | +65.9% → **+11.3%** | 19.0% → **33.3%** |
| Sold from the Premier League, before → after | 30 | 71.3% → **64.5%** | −7.5% → −21.2% | 33.3% → **40.0%** |
| Sold from other leagues, before → after | 72 | 76.1% → 85.9% | −10.6% → +1.0% | 34.7% → 31.9% |

- **What it costs:**
  - **Other leagues:** their median error rises. They're not valued differently, but their comparable sales were being pulled down by the overvalued Championship ones.
  - **Repeat transfers** (52; the anchor is off in production): v2 + market goes from 72.9% to 83.2%.
- **Still open:**
  - Players sold from the Premier League now come out 21% under.
  - Fees under £5m are still over-predicted.
  - League One and League Two need more fees: recheck after each window.
- **On a dev recompute:**

| Division | Median value |
|---|---|
| Championship | £5.1m (about £11m before) |
| League One | £1.7m |
| League Two | £0.8m |

**Backtest, `market-v3` (run 2026-11-22).** The comparison is implemented in `scripts/valuation_backtest.py`: for players with an earlier fee-bearing permanent move it prints `v2_market` and `v3_anchor` side by side (n, median |error|, ±25%, ±50%, median bias), split by whether the anchor applied, plus a count of skip reasons. The deciding sample is the rows where the anchor **applied**; under 15, the default constants stand. `--grid` sweeps REPORTED credibility {0.50, 0.65, 0.80, 0.90} × recency years {2, 3, 4, 5} (16 settings) in memory, with `v2_market` recomputed on each setting's applied rows. `scripts/valuation_outcome_report.py` prints named players' before/after values with the reason, the 10 largest rises and falls among anchor-applied players, and the min/max factor against the bounds.

The outcome report, which includes this comparison, ran read-only against production on 2026-11-22. The anchor applied to 73 of 1,689 players. On the 12 repeat transfers it applied to, it predicted worse than `market-v2`, so it stays off ([the switch](../../operations/environments-and-deployment.md#the-last-fee-anchor-switch)). The grid's result isn't recorded. To run them again:

```powershell
cd D:\Repo\transfer-x\backend
python -m scripts.valuation_backtest --csv <scratch>\backtest.csv
python -m scripts.valuation_backtest --grid
python -m scripts.valuation_outcome_report --players "Rice,Palmer,Yamal" --also 6 --out <scratch>\outcome.md
```

| Segment | n | `v2_market` ±25% | `v3_anchor` ±25% | `v2_market` bias | `v3_anchor` bias |
|---|---|---|---|---|---|
| Anchor applied (2026-11-22) | 12 | 42% | 33% | not recorded | not recorded |

> **TODO:** run it again once at least 15 repeat transfers have the anchor applied, and record the bias too. The gate is that `v3_anchor` is no worse than `v2_market` on ±25% and |median bias| for repeat transfers. Players without a fee are untouched by construction, so they enter no comparison. Do not tune a constant without the 16-row grid from `--grid`. Only then set `VALUATION_FEE_ANCHOR_ENABLED=true`.

## Decisions for the product owner

These were judgement calls made during implementation. Each is a single constant to change.

1. **Premier League premium within the old Tier 1.** v1 treated the top five leagues identically; v2 prices La Liga at 0.80 of the PL and Ligue 1 at 0.62. This matches how fees behave, but it is a visible change for clubs in those leagues.
2. **Expiring contracts are discounted hard** (6 months left → ×0.50). This is honest about pre-contract leverage, and it will show "below model" less often on listings of expiring players.
3. **Free agents** (no contract anywhere) get a neutral contract factor: the model values the player, not a fee. Showing £0 would be accurate for a fee but useless as a signal.
4. **The market-rate stage uses vendor-reported fees** (`PlayerTransfer.fee_display`, from API-Football) alongside TransferX deals. These are reported figures, not verified ones, and are weighted below TransferX deals for that reason.
5. **Existing valuations are not rewritten.** v1 rows stay in the append-only history (D3); new rows carry `model_version = "market-v2"` from the next daily recompute. The UI shows the v2 build-up only for v2 rows.

## Deliberately not used

The holding club's `club_valuation` and wages (confidential); `Player.market_value` (the vendor value the signal exists to be independent of); xG (no vendor yet; the `FeatureProvider` seam from D3 is still the place for it).

## Related

- [Fair-Value-vs-Asking Signal](./fair-value-vs-asking-signal.md): the signal, endpoints and UI this model feeds
- [Injury-Availability Risk Profile](../injury-availability-risk-profile.md): D4 suspension terms shared
- [ADR 0002](../../architecture/decisions/0002-contract-cliff-prefers-fair-value-over-legacy-market-value.md): fair value preferred over `market_value` wherever both exist
