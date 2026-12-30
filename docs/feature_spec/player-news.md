---
title: "Feature Spec: Player news"
last_updated: 2026-12-30
status: Draft
owner: "TODO — assign a Product Owner"
---

# Feature Spec: Player news

## Purpose

Show a club recent, sourced headlines about a player on his page, so staff don't have to search for them. It is optional, and nothing else depends on it.

## Decide first

> **TODO (D1): injury news.** Reports about a named player's injuries may count as health data. Get legal advice before storing or summarising them. Until then, leave injury stories out.

> **TODO (D2): provider and terms.** Candidates are Brave Search, Tavily and publishers' RSS feeds. Check current prices, and whether each allows storing headlines, summarising them with AI and showing them in a paid product. The prices in the first draft were not checked.

> **TODO (D3): what we send out.** Every search sends a player's name and club to the provider, which could hint at who our clubs are watching. Never send the viewing club, the user or a shortlist name. Decide whether that is enough.

## Rules

1. **Off by default:** `PLAYER_NEWS_ENABLED`.
2. **Never changes** fair value or the deal feasibility band.
3. **Labelled** "Media reports, not verified", with the source, date and a link.
4. **Only approved sites,** from a list kept in settings. No aggregators.
5. **Fetched when someone opens it,** then kept for 24 hours. No refresh for the whole catalogue, and none triggered by shortlists or open deals.
6. **No trace of interest.** The cache is shared between clubs, so never show when a story was fetched or that anyone else looked.

## How it works

- **Search** for the player's full name and club over the last 21 days.
- **Check** with the AI that each story is about this player, merge repeats, and tag it as contract, transfer or squad role. Story text is untrusted: the AI call has no tools and its output must match a fixed format.
- **Store** the headline, a one-sentence summary, tag, source, date and link in `player_news_cache`. Never store the article.
- **Limits:** a daily cap on searches, and a clear message when it is reached or the provider fails.

## Build steps

1. The decisions above.
2. The provider, cache, cap and tests, with the switch off.
3. The panel on the player page.

## Success criteria

- With the switch off, no request leaves the app.
- Only approved sites appear, and a story about a namesake is rejected in tests.
- Requests to the provider contain the player's name and club and nothing about the viewer.

## Related documents

- [Deal feasibility](./deal-feasibility.md)
- [Valuation v4](./valuation/market-v4.md)
