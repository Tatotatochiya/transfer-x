---
title: "Feature Spec: Club facts"
last_updated: 2026-12-30
status: Draft
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Club facts

## Purpose

Tell a buying club what is going on at another club, from data TransferEx already holds: who is running out of contract, where they are short or well covered, and who has come and gone. No news provider and no licence are needed.

## What a club page shows today

`ClubDetailPage` has the squad, fixtures and open listings. This adds what those don't say.

## The facts

| Fact | From | Example |
|---|---|---|
| Contracts ending | Active contracts with 18 months or less left | "6 players have under a year left" |
| Cover by position | Squad players with 900 or more league minutes over this season and last | "Two regular forwards" |
| Ins and outs | Completed transfers in the last 12 months, as on Recent Transfers | "Sold two midfielders since July" |
| Who plays | Share of league minutes this season | "Under 25% of minutes: 9 players" |
| Form | The last 5 results, already loaded for Fixtures | "Won 1 of the last 5" |

- **Positions are goalkeeper, defender, midfielder and forward.** The data doesn't separate left-backs from centre-backs, so don't imply it does.
- **Facts, not conclusions.** "Two regular forwards", never "they need a forward". The reader decides.
- **Dates may be missing.** 544 of 731 contracts have an end date. Say "of the contracts we know".

## Confidentiality

- **Signed-in club members only.** They can already see rivals' contract end dates; visitors can't.
- **Undisclosed fees** stay undisclosed to everyone but the two clubs, as on Recent Transfers.
- **Never shown or hinted at:** open deals, offers, enquiries, wages, budgets, or a listing that shuts the viewer out.
- **Test and demo deals** are left out, using the same filter as Recent Transfers.

## Screens

- **Club page:** a short "At a glance" section above the squad. At most five lines, each opening the players behind it. A fact with nothing to say is left out.
- **Player page:** inside the "Can we sign him?" card ([deal feasibility](./deal-feasibility.md)), at most two lines about his club that bear on this player. For a defender: "They have three other regular defenders."

## Build steps

1. `GET /clubs/{club_id}/facts` and its tests.
2. The club page section.
3. The two lines on the player page, after deal feasibility is built.

## Success criteria

- A visitor gets no contract facts.
- Adding an open deal, an offer or a listing that shuts the viewer out changes nothing they see.
- Every number matches the players listed behind it.

## Related documents

- [Deal feasibility](./deal-feasibility.md)
- [News headlines](./news-headlines.md)
