---
title: "Feature Spec: News headlines for players and clubs"
last_updated: 2026-12-30
status: Draft, waiting for decisions D1 to D3
owner: "TODO — assign a Product Owner"
---

# Feature Spec: News headlines for players and clubs

## Purpose

Show recent, sourced headlines about a player or a club, so staff don't have to search for them. One feature serves both. It is optional and comes last: [deal feasibility](./deal-feasibility.md) and [club facts](./club-facts.md) don't need it.

## Decide first

> **TODO (D1): injury news.** Reports about a named player's injuries may count as health data. Get legal advice before storing or summarising them. Until then, leave injury stories out.

> **TODO (D2): provider and terms.** Candidates are Brave Search, Tavily and publishers' RSS feeds. Check current prices, and whether each allows storing headlines, summarising them with AI and showing them in a paid product. None of this has been checked.

> **TODO (D3): what we send out.** Every search sends a player's or club's name to the provider, which could hint at who our clubs are watching. RSS feeds avoid this: the app downloads the whole feed and matches names itself. Decide whether searching is acceptable.

## Rules

1. **Off by default:** `NEWS_HEADLINES_ENABLED`.
2. **Context only.** Headlines never change fair value or the "Can we sign him?" band.
3. **Labelled** "Media reports, not verified", with the source, date and a link.
4. **Only approved sites,** from a list kept in settings. No aggregators.
5. **Fetched when someone opens it,** then kept for 24 hours. No refresh for the whole catalogue, and none triggered by shortlists or open deals.
6. **No trace of interest.** Stored headlines are shared between clubs, so never show when a story was fetched or that anyone else looked.

## What counts

| About | Topics | Left out |
|---|---|---|
| A player | Contract, transfer, role in the team | Injury (until D1), private life |
| A club | Manager, ownership, transfers, league rulings on spending | Fan news, match reports, betting |

## How it works

- **Find** stories from the last 21 days by full name and club (player), or by club name.
- **Check** with the AI that each is about this player or club, merge repeats and tag the topic. Anything that doesn't fit a topic above is dropped. Story text is untrusted: the AI call has no tools and its output must match a fixed format.
- **Store** the headline, a one-sentence summary, tag, source, date and link in `news_items`, against a player or a club. Never store the article.
- **Limits:** a daily cap on searches, and a clear message when it is reached or the provider fails.

## Screens

- **Player page:** up to three headlines at the foot of the "Can we sign him?" card.
- **Club page:** up to five, under "At a glance".
- **No stories:** show nothing, not an empty box.

## Build steps

1. The decisions above.
2. The provider, storage, cap and tests, with the switch off.
3. The player page, then the club page.

## Success criteria

- With the switch off, no request leaves the app.
- Only approved sites appear, and a story about a namesake is rejected in tests.
- Requests to the provider contain nothing about the viewer, their club or a shortlist.

## Related documents

- [Deal feasibility](./deal-feasibility.md)
- [Club facts](./club-facts.md)
