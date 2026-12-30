---
title: "Feature Spec: Club facts"
last_updated: 2026-12-30
status: Built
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
| Contracts ending | Active contracts with 18 months or less left. A loan's end isn't counted | "4 contracts end within 18 months, 3 of them within a year" |
| Regulars by position | Squad players with 900 or more league minutes this season, or last season until the club has played 15 league matches: the same rule as "Can we sign him?" | "5 regulars: 1 goalkeeper, 2 defenders, 2 midfielders and no forwards" |
| Who hardly plays | Under 25% of this season's league minutes at this club, over the matches he was available for. Anyone who joined since 1 September is left out | "5 players have played under 25% of league minutes this season" |
| Joined, and left | Permanent moves in the last 12 months: two facts | "2 players joined in the last 12 months" |

- **Positions are goalkeeper, defender, midfielder and forward.** The data doesn't separate left-backs from centre-backs, so don't imply it does.
- **Facts, not conclusions.** "Two regular forwards", never "they need a forward". The reader decides.
- **Imported dates fill gaps.** Where a contract on TransferEx has no end date, the one imported with the player is used, as on the player page, unless it has passed.
- **Production's dates are made up.** All 544 came from demo scripts (checked 2026-12-30). Replace or clear them before a club relies on this.
- **Dates may be missing.** 544 of 731 contracts have an end date, so the fact says how many are known: "We know the end date for 26 of 32 players."
- **Form was left out.** There is room for five lines, and the last results are one tab away under Fixtures, which asks the data provider for them.

### Joined and left

They come from the players' transfer histories (`player_transfers`), not from TransferEx deals as first planned: only 4 deals had completed in production, against about 200 real moves in a year. The feed is untidy, so:

- A move is often sent two or three times, a day or so apart: each player counts once.
- Loans, returns from loan, contract raises and moves up from the under-21s are left out.
- Someone who joined and has gone again is only in "left". Someone still in the squad hasn't left, whatever the feed says.
- A completed TransferEx deal counts only where deals are real ones: `fee_evidence_deals`, the rule his "last transfer" already uses. It is off by default, so today none count.
- We only know the histories of players TransferEx holds, so the note says "Permanent moves we know of".

## Confidentiality

- **Signed-in club members only.** They can already see rivals' contract end dates; visitors can't.
- **No fees** are shown.
- **A private player** is only in his own club's facts.
- **Never shown or hinted at:** open deals, offers, enquiries, wages, budgets, or a listing that shuts the viewer out.
- **Test and demo deals** never count.

## Screens

- **Club page:** a short "At a glance" section above the squad. At most five lines, each opening the players behind it. A fact with nothing to say is left out.
- **Player page:** inside the "Can we sign him?" card ([deal feasibility](./deal-feasibility.md)), at most two lines about his club that bear on this player: how many in his position joined and left in the last 12 months, and how many others in it have contracts ending within a year. How many other regulars they have is already one of the card's reasons, so it isn't repeated. The lines don't change the band.

## Build steps

1. `GET /clubs/{club_id}/facts` and its tests.
2. The club page section.
3. The two lines on the player page: `GET /players/{player_id}/club-facts`.

All three are built. The rules are in `backend/app/clubs/facts.py`.

## Success criteria

- A visitor gets no contract facts.
- Adding an open deal, an offer or a listing that shuts the viewer out changes nothing they see.
- Every number matches the players listed behind it.

## Related documents

- [Deal feasibility](./deal-feasibility.md)
- [News headlines](./news-headlines.md)
