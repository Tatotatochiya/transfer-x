---
title: "Feature Spec: Valuation v4 (market-v4)"
last_updated: 2026-12-30
status: Part 1 built 2026-12-30; Part 2 is a draft, with change 4 tried and dropped
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Valuation v4 (`market-v4`)

## Purpose

Fix two things about today's fair values:

- **Part 1: duplicate statistics rows.** A small data fix that ships on its own.
- **Part 2: `market-v4`.** Rankings at the top look wrong (J. Manzambi £75.7M, E. Haaland £56.9M). Changes are tried one at a time behind a switch that is off, and only those that predict real fees better are kept.

Deal feasibility and player news were part of the first draft. They are now separate specs, and neither waits for this one: [`deal-feasibility.md`](../deal-feasibility.md) and [`news-headlines.md`](../news-headlines.md).

## What is wrong today

Read from production on 2026-12-30 (4,009 players on `market-v2`).

| Finding | Evidence |
|---|---|
| Specialists are marked down | Haaland scores 66.0. `FWD` caps goals at 0.80 per 90 and gives 35 of 100 points to assists, key passes and dribbles |
| Attacking midfielders score easily | Yamal, Güler, Paz and Olise are stored as `MID`, whose goal and assist caps are 0.35 per 90 |
| Young players crowd the top | 9 of the top 20 are aged 21 or under. The youth premium reaches ×2.20 and was not reviewed when base values rose ×2.16 in October |
| Club strength is ignored | Only the league counts, so every club in a league is treated alike |
| Playing time barely counts | 600 minutes of shrinkage is the only protection against a short hot run |
| Comparables are thin at the top | 21 of the top 25 have fewer than three, so they get no market adjustment. Haaland's three have similarities of 0.10, 0.06 and 0.05 |
| Contract dates are mostly missing | 3,489 of 4,009 (87%) have no known expiry and are left neutral |

## What the first trial showed

The first draft's constants were tried in memory against 137 real fees on 2026-12-30. Nothing was stored.

| `v2 + market` with | Median error | Within ±25% | Within ±50% | Bias |
|---|---|---|---|---|
| **Today (`market-v2`)** | **88.9%** | **19.7%** | **33.6%** | **+0.4%** |
| Sub-roles, soft caps and 1,000-minute shrinkage | 87.1% | 18.2% | 29.2% | +9.3% |
| The same, plus the draft's base values | 93.9% | 16.8% | 29.9% | +5.2% |
| Youth premium cut to 0.65 only | 87.3% | 20.4% | 33.6% | −2.7% |
| Stricter comparables only | 93.3% | 19.7% | 32.1% | +2.8% |
| All of the above | 94.6% | 16.8% | 29.2% | +2.3% |

- **Not an improvement, and not proof of harm.** For "all of the above", the 95% range for the change in ±50% runs from −12 to +3 points. 137 fees can only show large effects.
- **Effect on live values,** in a rough run of the whole draft: the median value fell 14% and defenders' 29%. Haaland rose from £56.9M to £172.8M. Players with a market adjustment fell from 2,539 to 345.
- **Limits of the trial:** league tables aren't stored, so club strength used average player ratings. The draft's tier-weighted youth evidence was left out.

These numbers are the starting point, not a target. The draft's constants are not adopted.

---

## Part 1: remove duplicate `player_stats` rows

**Size.** 117 pairs, across 17 players, for seasons 2022 to 2025. Each pair has identical minutes. The Haaland pair checked was written less than a second apart on 2026-10-01, which suggests one overlapping import rather than a continuing fault.

**Effect.** Rates per 90 don't change, because both halves are doubled. Season weights do: Haaland's 2024 season counts 6,254 minutes instead of 3,513, so older seasons pull harder than they should.

**Built 2026-12-30** (migration `0139`)

1. **Migration.** Locks the table against writes, keeps the row with the latest `updated_at` (then most minutes, then highest `id`), and adds the unique index `uq_player_stats_row` on `(player_id, vendor, COALESCE(season, ''), COALESCE(league_id, ''), COALESCE(team_vendor_id, ''), COALESCE(team_name, ''))`. The 117 deleted rows matched the kept ones in every field, so no copy of them is saved. The downgrade drops the index only.
2. **Writers.** `vendor/sync.py`, `vendor/history.py` and `stats/service.py` insert through `insert_stats_row()`, which updates the existing row if an overlapping import got there first.
3. **History import.** It could pick an old row with no club recorded and give it a club that already had its own row. It now looks for the club's own row first. Production has 117 such rows beside a normal one; all are in competitions the model ignores, so they are left as they are.
4. **Tests:** `tests/test_player_stats_unique.py`.

**Effect on values,** worked out read-only before release: 9 of the 17 players have a value. Le Fée £34.7M → £38.7M, Eze £38.5M → £34.6M, Konsa £38.8M → £40.0M, Haaland £56.6M → £56.8M; the rest don't move by more than £0.1M.

**Done when** production has no duplicate groups and Haaland's 2024 season reads 3,513 minutes after the next recompute.

---

## Part 2: `market-v4`, one change at a time

### Rules

1. **Off by default.** A new setting, `VALUATION_V4_ENABLED` (default `false`), set on both `backend` and `stats-worker`, as for [the last-fee anchor](../../operations/environments-and-deployment.md#the-last-fee-anchor-switch). While it is off, rows are computed and labelled exactly as today.
2. **Old rows still rebuild.** `market-v4` gets its own constants and scoring tables. Don't edit the values in `constants.py` or `constants_v2.py`: stored rows are replayed with them.
3. **Labels.** `market-v4`, and `market-v4-fee-anchor` if the anchor is on too. The label is chosen by the settings, as now.
4. **The same formula for player and comparables.** Any new factor that describes the player's level (club strength, starter share) goes inside `intrinsic_value()` and is worked out for each comparable **as of the season before the transfer**. Otherwise the backtest can't see it, and the market step partly cancels it.
5. **One change per step,** measured against the best version so far.

### The test each change must pass

Run `scripts/valuation_backtest.py` read-only on production, on the same fees for both versions. Keep the change only if, for `v2 + market`:

- the median error falls;
- neither ±25% nor ±50% falls;
- the median error is lower in at least 80% of 2,000 paired resamples; and
- the bias for fees of £25M or more, and for players sold from the Premier League, is no more than 5 points further from zero. Today they are −39.7% and −19.2%.

Fit any tuned constant with cross-validation, never on the fees used to judge it. A change that fails is recorded in the results table and left out.

> **TODO (D1):** product owner to confirm these thresholds before the first run. They must not be changed after seeing results.

### Changes to try, in order

| # | Change | Starting point | Notes |
|---|---|---|---|
| 1 | Youth premium | `POTENTIAL_MAX` 1.20 → 0.65; full evidence 2,000 → 2,800 minutes; reduce a positive trajectory when the premium applies | The trial's median error improved, but bias for players aged 21 or under went from −3.9% to −21.2%. Try values between 0.65 and 1.20 |
| 2 | Sub-role scoring | The profiles below; the best one counts | Taking the best of several always lifts scores (`MID` +4.4 points and `FWD` +7.1 in the trial, `DEF` −1.4), so re-centre each position before judging |
| 3 | Soft caps | Above a benchmark, `min(1.25, 1 + 0.30 × ln(value ÷ benchmark))` | Applies to per-90 benchmarks only. Ratings are not capped until 8.0, so this does nothing for 7.6 against 8.0 |
| 4 | Starter share | ×0.85 at 25% of minutes or less, ×0.94 at 50%, ×1.00 at 70%, ×1.06 at 85% or more | See "Starter share" |
| 5 | Club strength | ×0.84 to ×1.18 | See "Club strength". Needs league tables |
| 6 | Shrinkage | 600 → 1,000 minutes | After 4, as both deal with short samples |
| 7 | Comparables | Weight each by similarity and require a minimum total, instead of raising the cut-off | Raising `COMPS_MIN_WEIGHT` to 0.15 cut adjusted players from 2,539 to 345. Report how many keep an adjustment |
| 8 | Base values | Refit once, last | Fit them as in October 2026, not by hand |

#### Sub-role profiles

The stored position doesn't change. The chosen profile is saved in `inputs_json` and shown in the value build-up ("Scored as a striker"). Weights add up to 100.

| Position | Profile | Benchmarks and weights |
|---|---|---|
| `FWD` | Striker | Goals 0.75 (45), shots on target 1.60 (15), assists 0.25 (10), key passes 1.20 (5), rating (25) |
| `FWD` | Wide forward | Goals 0.55 (25), assists 0.35 (20), key passes 2.00 (15), dribbles 2.00 (15), shots on target 1.30 (5), rating (20) |
| `MID` | Attacking or wide | Goals 0.45 (20), assists 0.40 (20), key passes 2.40 (20), dribbles 1.80 (10), pass accuracy 72–92 (10), rating (20) |
| `MID` | Central | Goals and assists 0.35 (15), key passes 1.80 (15), pass accuracy 75–93 (20), duels won 45–68% (15), defensive actions 4.50 (15), rating (20) |
| `MID` | Holding | Defensive actions 5.50 (30), duels won 48–70% (20), pass accuracy 78–94 (25), key passes 1.20 (5), rating (20) |
| `DEF` | Centre-back | Defensive actions 6.00 (30), duels won 50–72% (25), pass accuracy 76–94 (20), rating (25) |
| `DEF` | Full-back | Defensive actions 5.00 (20), duels won 45–68% (15), pass accuracy 72–90 (15), key passes 1.50 (15), goals and assists 0.25 (15), rating (20) |
| `GK` | Goalkeeper | Unchanged |

#### Starter share

- **Share** = league minutes ÷ (matches the club played × 90), from `TeamSeasonFixtures.played`. The daily refresh keeps the current season up to date. All 169 past sales with usable statistics have a match count, so this can be tested.
- **Leave out matches missed injured.** The availability step already discounts them. Without this, Saka (42% of league minutes) is marked down for playing time, whatever the cause.
- **A mid-season move** needs only the matches since the player arrived. If that isn't known, stay neutral.
- **Neutral** when the match count is unknown or below 5.

#### Club strength

- **One measure.** Europe counts here and nowhere else. The first draft also gave a Champions League bonus of up to 10%, which counted it twice.
- **Formula:** `0.65 × league position percentile + 0.35 × European level` (Champions League 1.0, Europa League 0.55, Conference League 0.25, none 0), over the latest two seasons, mapped to ×0.84–×1.18.
- **Neutral means neutral.** With these weights a mid-table club without Europe gets about ×0.95. Set the mapping so the median club in each league gets ×1.00.
- **Data.** Stored fixtures cover only the Premier League in any depth. Add `team_season_standings` (`team_vendor_id`, `league_id`, `season`, `rank`, `played`, `points`, `goal_diff`), filled from API-Football's `/standings` in the daily refresh. Backfill the seasons before past sales, so comparables can be scored.
- **Loans.** Use the club he played for, as the statistics do. In the latest season, 205 valued players have a loan spell.
- **What to expect.** Como, Stuttgart and Aston Villa have players with Champions League minutes this season, so this will probably raise their players' values, not lower them.

### Not in v4

- **A cut for unknown contracts (×0.88).** It would lower 87% of values, and the backtest can't check it because contracts at the time of past sales aren't stored. The better fix is more contract dates. Unknown stays neutral.
- **The last-fee anchor.** It was run against production on 2026-11-22 and did worse on the 12 repeat transfers it applied to: 33% within ±25%, against 42% without it. Look again at 15 or more.

### Named players: a check, not a target

`scripts/valuation_sanity_check.py` (read-only) prints values before and after, and which of these hold:

| Check | Today |
|---|---|
| Haaland above Manzambi | Fails |
| Saka above Mittelstädt | Fails |
| Pedri above Nico Paz | Fails (failed in the trial too) |
| Kylian Mbappé above Güler | Fails |
| At most 5 of the top 20 aged 21 or under | Fails (9) |

A failure needs a written explanation in the results, not a constant tuned until it passes. The first draft's version of the last check, 5 of the top 20 aged 20 or under, already passes today with 3.

### Turning it on

1. Produce a before-and-after report for every valued player: median change by position, league and age, the 20 largest rises and falls, and how many keep a market adjustment.
2. The product owner reviews it. Values also feed asking-price comparisons, the Dashboard's value at risk, Lite, the agent's client list and the AI answers, so a large shift is visible everywhere.
3. Set the switch on `backend` and `stats-worker`. New rows appear at the next recompute.
4. **To go back,** set it to `false` and recompute. History is append-only, so `market-v4` rows stay as history.

If no change passes, `market-v4` isn't released, and the results table is the outcome.

## Build steps

| Step | What | Pull request |
|---|---|---|
| 1 | Part 1: migration, writers, tests. **Built 2026-12-30** | 1 |
| 2 | Settings, labels, separate constants; backtest prints paired comparisons and the test above; sanity script | 2 |
| 3 | Changes 1 to 3, each measured | 2 |
| 4 | Change 4 | 2 |
| 5 | Standings table, sync and backfill, then change 5 | 3 |
| 6 | Changes 6 to 8, the full report, and updates to [`model.md`](./model.md), the operations guide and the changelog | 3 |

One commit per step.

## Success criteria

- No duplicate `player_stats` rows, and the index stops new ones.
- With the switch off, new rows are identical to `market-v2`. A test asserts it.
- Stored `market-v2` rows still rebuild from `inputs_json`, and so does every `market-v4` row, without reading the database.
- Every change kept passed the test above. Every change dropped is recorded with its numbers.
- The holding club's wages, `club_valuation` and notes are never inputs.

## Results

`v2 + market`, on the same fees before and after. Nothing was stored.

| Date | Change | Fees | Median error | Within ±25% | Within ±50% | Better in resamples | Outcome |
|---|---|---|---|---|---|---|---|
| 2026-12-30 | 4, starter share, as written | 137 | 88.9% → 83.8% | 19.7% → 18.2% | 32.8% → 32.8% | 68% | **Dropped** |
| 2026-12-30 | 4, but only lowering values (×0.85 to ×1.00) | 137 | 88.9% → 85.2% | 19.7% → 18.2% | 32.8% → 32.1% | 55% | **Dropped** |

> **TODO:** add a row for each further change tried.

**Notes on change 4**

- It fails on ±25% and on the 80% of resamples. The pass rules were used as written above; D1 hasn't confirmed them yet.
- 55 fees came out closer and 61 further away. Cross-validation chose no adjustment in 177 of 200 rounds.
- **It doesn't show that playing time is irrelevant.** The share was known for 93 of the 137 fees, and only 14 of those players had under half of their club's league minutes. The rest had two clubs that season (30) or no league minutes (14), and stayed neutral.
- Try it again when there are more recent fees. See [where recent fees could come from](./market-data.md#where-recent-fees-could-come-from-2026-12-30).

## Related documents

- [Valuation model](./model.md)
- [Valuation index](./README.md)
- [Deal feasibility](../deal-feasibility.md)
