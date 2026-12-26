---
title: "Design Rules"
last_updated: 2026-12-26
status: Active
owner: "TODO — assign a Design Owner"
---

# Design rules

The non-negotiables for every frontend change. The values are in [`TOKENS.md`](./TOKENS.md), breakpoints in [`RESPONSIVE.md`](./RESPONSIVE.md), screen layouts in [`SCREENS.md`](./SCREENS.md), and the principle in [`README.md`](./README.md).

## Stack

React 19 + TypeScript + Vite + Tailwind CSS v4 + TanStack Query + React Router.
Tailwind v4 is CSS-first: tokens live in `@theme` in `src/index.css`. There is no
`tailwind.config.js` to edit.

## Non-negotiables

1. **Tokens only.** No hex value appears in a component file. If a colour is needed and no token
   covers it, add the token to `index.css` and say so — do not inline it.
2. **The four-tier hierarchy** (see `README.md`) applies to every club-facing screen. Tier 1 is
   the only loud thing on a page.
3. **Every row representing a negotiation says whose move it is**, by its place and its words: a
   "Waiting on you" group, a "Your move" label, or a next step that starts "You:". The value comes
   from the API, not from component logic.
4. **`#667085` is the lightest colour any text may be.** No exceptions for captions, labels or
   timestamps.
5. **Type comes from the seven roles, and 13px is the floor.** `text-caption` (13) … `text-display`
   (32), never a raw size; body text is 15px. Headings are sentence case; `uppercase` only through
   `eyebrow`. If content does not fit, remove content or let it wrap — never shrink type. See
   [`TOKENS.md`](./TOKENS.md) "Typography".
6. **44×44px minimum touch target below 1024px.**
7. **Tables become stacked cards below 640px**, via the shared `ResponsiveTable`. Never a
   horizontal scroll on a phone. The exception is the seller's table of offers, which keeps three
   short columns so the bids can be compared.
8. **Flex or grid with `gap` for every sibling group.** No margin-based spacing between siblings.
9. **Focus rings stay.** `outline: 2px solid var(--color-accent); outline-offset: 2px`.
10. **Colour is never the only carrier of meaning.** Every coloured state has a text label.
11. **Say in words what the AI wrote.** Its panels read "written by AI" once there's an answer, and
    anything it filled in says to check it before sending. No mark and no colour of its own: its
    buttons are outlined like any other (`components/ai/AskAboutButton` for "Ask about this").
    Don't claim it for text that comes from rules. Show the main figures first (`KeyFigures`), then
    the words through `AIText`, which sets amounts, percentages, dates and statistics in bold.
12. **Each colour means one thing** (TOKENS.md "Colour roles"). Blue for what you can tap and
    what's yours to act on, red only for under 24 hours left, errors and destructive actions, green
    for done, amber for caution.
    Categories (positions, roles, stages, chart series) are neutral. Tints come from tokens
    (`bg-success-bg`), not opacity (`bg-success/15`), and text on accent is `text-on-accent`.
13. **One solid button a page.** In a list of actions, only the first row's button is `primary`;
    the rest are `secondary`. "Reject", "Decline" and "Collapse" are never solid.
    A dialog or sheet that covers the page may have its own.
14. **Say it in words.** No arrow, dot or abbreviation stands in for a word: "Buying from Leeds",
    "23h left", "5.7% over model", "4 lower than before". See "Shared pieces" in
    [`SCREENS.md`](./SCREENS.md#shared-pieces).

## Before finishing a UI change

- `npx tsc -b` reports no errors, and vitest passes (it includes the design guard, `npm run check:design`).
- The touched routes render at 375px, 768px and 1280px, in a real browser.
- No new console errors or React key warnings.
