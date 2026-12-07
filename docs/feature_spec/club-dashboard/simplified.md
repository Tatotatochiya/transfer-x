---
title: "Club Dashboard, simplified: three questions"
last_updated: 2026-12-07
status: Implemented 2026-12-07 (branch `dashboard-simple`; deviations §15)
owner: "TODO — assign a Product Owner"
---

# Club Dashboard, simplified: three questions

Written against `Tatotatochiya/transfer-x` `main` at `27ae8e0` (30 Nov 2026), and checked against `9aa3a3c` (7 Dec 2026). It **replaces the layout** in the built [club dashboard spec](./README.md) (its §4, and §5's `TeamCards`). It keeps that spec's club colours (§3) and sidebar club card (§6): the columns, setting, contrast maths and sidebar ring stay as they are.

**Scope.**
- **Frontend:** `pages/dashboard/DashboardPage.tsx`, `components/dashboard/*`, a small addition to `components/board/TransferRow.tsx`, and `components/OnboardingChecklist.tsx`.
- **Backend:** reworded "waiting on you" reasons, and a member's own approval requests no longer counted as waiting on them (§7). No new endpoints or columns.

**The problem with the Dashboard as built** (measured on demo data, Arsenal):
- **Eight boxes, eight "→" links:** the band, Needs you, Money, Your squad, Transfers in progress, For you in the market, AI Scout Report and Recently completed. "Your squad" has two links to the same page.
- **Caicedo appears three times:** in the band's "1 waiting on you" pill, in Needs you, and again in Transfers in progress (in red, with an "Escalated" badge).
- **At 1280 the transfer rows don't fit.** They use `TransferRow`'s tablet grid inside a half-width column. Names are cut to "B..", the position sits above the name, the stage bars run into "DEF", and an empty "—" due column takes space.
- **Housekeeping sits inside the to-do list.** Setup and "add your name" are inside Needs you and take about 170px on a phone.
- **The squad card is mostly numbers.** Its position chips look like buttons. On a phone they read "3 9 6 7" without labels, and on a laptop "GK 3" wraps.
- **The phone page is about 1,860px long.**

**Goal.** The Dashboard answers three questions in order, on every device:

1. **What needs me?**
2. **Where do my transfers stand?**
3. **How is the club?**

Under a slim header there are three blocks, each with **at most one link**:

| Block | Holds |
|---|---|
| **Your transfers** | "Waiting on you" (with actions), then "In progress" (with stages). Every transfer appears once |
| **At a glance** | Four figures, each a link |
| **For you** | Shortlist players now listed, and one AI line |

Setup is one line at the bottom until it's done. Recently completed, the money bars, the position chips and the separate Needs you card go.

**Design reference.** [`TransferX - Dashboard Options.dc.html`](./TransferX%20-%20Dashboard%20Options.dc.html) in this folder, **Option A**. It needs `support.js` and `dashboard-2026-11-30/` beside it (both here), and a network connection: it loads React and Babel from unpkg. `dashboard-2026-11-30/` holds screenshots of the Dashboard as built. Options B and C are for context only. **Where this README and the mock disagree, this README wins** (§13).

---

## 0. Before you start

1. Follow `session-lifecycle`. Read:
   - [`docs/feature_spec/club-dashboard/README.md`](./README.md) (what's built, and the club colour rules that stay)
   - [`docs/feature_spec/transfers-board-mobile/README.md`](../transfers-board-mobile/README.md) (`TransferRow`, `StageSteps`, board grouping)
   - `docs/design-system/TOKENS.md` (type and colour roles, the club colour rule)
   - `docs/design-system/RESPONSIVE.md`
2. Apply `product-principles` and `engineering-standards`. Branch `dashboard-simple`. Build in the order in §10.
3. Follow TOKENS.md:
   - role utilities only
   - nothing under 13px
   - red only for "needs you", errors and urgent deadlines
   - violet only for the AI
   - club colour only in the header band and the sidebar ring
   - `designSystem.test.ts` must stay green with no new allowlist entries
4. **The "Waiting on you" count must still equal the sidebar badge.** Both come from `GET /clubs/me/dashboard` (`waiting_on_you`). Don't add client-side items to that group.
5. **Don't touch the agent dashboard.** `AgentDashboardPage` still uses `WaitingOnYouBand`, `WorkingPanel`, `ReferencePanel` and `FigureCard`, so they stay.

---

## 1. Success criteria

- [ ] **Header:** slim, with no pills except a window line when a window is enforced (§4.1), and no "Add club colours" link.
- [ ] **Three blocks under the header:**
  - Your transfers
  - At a glance
  - For you (hidden when it would be empty)

  Then the setup line while setup is incomplete. Nothing else.
- [ ] **Every transfer appears once.** A board card already shown under "Waiting on you" isn't repeated under "In progress" (§4.2).
- [ ] **The "Waiting on you" count equals the sidebar badge** (`waiting_on_you.length`), and neither counts a member's own approval requests (§7.2).
- [ ] **No truncated names at 1280.** Transfer rows use a new `compact` layout from 640px (§5), with the player's name on one line beside the photo.
- [ ] **Each block has at most one header link:** "All transfers →", none on At a glance (its rows are links), "Shortlists →". Your squad's duplicate link is gone with the card.
- [ ] **Targets with demo data:**

  | Device | Target |
  |---|---|
  | 390 × 844 phone | The first "Waiting on you" row's top edge ≤ **260px** from the top of the viewport. Page ≤ **1,450px** long |
  | 1280 × 800 laptop | Your transfers and At a glance fully visible without scrolling |

- [ ] **Removed from the Dashboard:**
  - `NeedsYouCard`
  - `MoneyCard`
  - `TeamCards`
  - `TransfersInProgress`
  - `MarketForYou`
  - `RecentlyCompleted`
  - `BriefingCard` and `ScoutReportPanel` as inline panels (now opened from the AI line)
  - the name prompt row

  Delete the components nothing else imports.
- [ ] **Reworded reasons.** The server's "waiting on you" reasons read as plain sentences with no em dashes (§7), and the backend tests are updated.
- [ ] Lint, typecheck and `vitest` pass. Checked by hand at 390, 768, 1024 and 1280, in light and dark, with and without club colours.

---

## 2. Decisions

- **D1. Three questions, three blocks.**
  - Your transfers answers "what needs me" and "where do my transfers stand".
  - At a glance answers "how is the club".
  - For you is the one optional extra.
- **D2. One transfers card, grouped like the Transfers board.**
  - "Waiting on you" comes first, from the server's list, with the action button on each row.
  - "In progress" follows, from the board, with stage bars and no buttons.
  - This replaces Needs you plus Transfers in progress, so nothing shows twice.
- **D3. At a glance is four figures, and only four:** transfer budget free, wage room a week, squad size and contracts ending.
  - Problems show **inside** those figures (a warning value or line), not as extra rows or cards.
  - The squad gap and the contracts running out move here from Needs you.
  - "In open offers and deals", the bars and the position split live on Finance and My Club.
- **D4. Inline "List" for running-out contracts is dropped from the Dashboard.** The At a glance row says who and when, and opens My Club, where "List" already is. That's one tap more for a rare action, in exchange for a much simpler to-do list.
- **D5. Recently completed leaves the Dashboard.** It's on Transfers → History. The Dashboard is about what's live.
- **D6. The AI is one line with two text buttons**, "Today's briefing" and "Scout report". Each opens its existing panel in a `Sheet`. When AI isn't available, the line isn't shown.
- **D7. Setup is one line at the bottom, and the name prompt is a setup step.**
  - "Add club colours" also moves into setup, as part of the club profile step.
  - The line disappears when setup is done or dismissed.

### Open questions (build the default unless told otherwise)

- **Q1. A greeting in the header** ("Good evening, Aashish"). **Default:** no. Option A doesn't have one, and it costs a line on phones. The built `ClubBand` has one from 640px; remove it.
- **Q2. Contracts running out as a "Waiting on you" row.** **Default:** no (D3, D4). They stay in At a glance, because "Waiting on you" must match the badge. If you want them in the to-do list, add them to `waiting_on_you` on the server, so the badge counts them too. Don't add them on the client.

---

## 3. Page layout

```
Header                      (club colours band, or crest + name on the page)
[TransferWindowBanner]      (unchanged, only when it shows)
[DeadlineBanner]            (unchanged, only when it shows)
┌ Your transfers ─────────┐ ┌ At a glance ┐
│ Waiting on you   (n)    │ │ 4 rows      │
│ In progress      (n)    │ └─────────────┘
└─────────────────────────┘ ┌ For you ────┐
                            └─────────────┘
Setup line
```

| Width | Layout |
|---|---|
| **≥ 1280** | Header. Then `grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] gap-5 items-start`: Your transfers on the left; At a glance (row list) and For you stacked on the right (`flex flex-col gap-5`). Then the setup line, full width |
| **640–1279** | One column, `gap-4`: header, banners, Your transfers, At a glance as **four tiles in a row** from 768px (`md:grid-cols-4`) or two by two at 640–767, For you, setup line |
| **< 640** | One column, `gap-4`: header, banners, Your transfers, At a glance **two by two**, For you, setup line |

1024–1279 uses the one-column layout because the sidebar leaves about 728px of content. Keep `DashboardPage.tsx` to queries and this layout only, under about 150 lines. Remove the `order-*` / `contents` juggling: with one column below 1280 and a simple two-column grid above, the source order is the visual order.

---

## 4. Blocks

### 4.1 Header (`components/dashboard/ClubBand.tsx`, slimmed)

Keep its props for club, colours and `bandColours`. Remove `waitingCount`, `firstName` and `canAddColours`, and the code behind them.

**With club colours** (`brand_primary` set): the band from the built spec's §4.1, with its colours from §3.3, smaller:

| | Phone (< 640) | Tablet (640–1279) | Laptop (≥ 1280) |
|---|---|---|---|
| Padding | `px-4 pt-3.5 pb-4` | `px-5 pt-4 pb-5` | `px-6 pt-[18px] pb-[22px]` |
| Crest disc | 44px | 48px | 52px |
| `h1` (club name) | `text-headline` | `text-title-sm` | `text-title` |
| Second line (`text-small`, 92%) | league · season | league · season | league · season · city |
| Window line | hidden | right-aligned outline pill | right-aligned outline pill |

- Keep the stripe and the contrast rules exactly as built.
- **Remove:** the greeting, the "waiting on you" pill, the watermark crest and "Add club colours".

**Without club colours:**
- **No box.** The crest (44/48/52px disc, `bg-surface-inset`, initials fallback) and the text sit directly on the page background: `flex items-center gap-3`.
- The `h1` is `text-text` and the second line is `text-text-secondary`.
- The window line, if any, is a `text-small text-text-secondary` line under the second line on phones, and right-aligned from 640px.

**Window line** (replaces `windowText`):

| Window status | Line |
|---|---|
| Not enforced | **Nothing** (today it says "Window: no deadline set", which is noise) |
| Open, with `current_window` | "{name} closes {timeLeft text}", e.g. "Winter window closes in 12 days" |
| Closed, with `next_window` | "{next.name} opens {relative}", e.g. "January window opens in 32 days" |
| Closed, no `next_window` | "Window closed" |

Rename to `windowLine(status, now)` and unit test all four cases. `TransferWindowBanner` and `DeadlineBanner` stay as they are, under the header.

### 4.2 Your transfers (`components/dashboard/YourTransfersCard.tsx`, new)

A single card (`rounded-2xl bg-surface ring-1 ring-border`):

- **Header:** "Your transfers" (`text-section font-bold`), with "All transfers →" (`/board`) on the right.

**Group 1, "Waiting on you"**, shown only when `waiting_on_you` has items:
- **Group heading:** `text-caption font-bold text-text-secondary` with a `bg-danger` dot and the count.
- **Rows** sit in an inner rounded list (`mx-2.5 rounded-xl ring-1 ring-danger-ring`), in the server's order. Show at most 5; then "Show all {N}" expands in place.
- **From 640px** (`WaitingRow`), one line:
  - photo (`FallbackImage`, 36px)
  - name + position
  - under the name, the `reason` in `text-danger-text font-semibold` and "· {buying from / selling to / club}" in `text-text-secondary`
  - the amount (`formatCompactCurrency`, with `<Estimate>` where today's code uses it)
  - the deadline (`timeLeft` from `lib/timeLeft.ts`, not the private one in `FactsStrip.tsx`; red when urgent) if any
  - the **action button** (`Button size="sm"` primary) with today's verbs: approval "Review", offer "Respond", deal "Open", enquiry "Reply". It goes to `item.link`.
- **Below 640px:** stacked:
  - line 1: name + position, amount on the right
  - line 2: the reason
  - line 3: club and stage
  - line 4: a **full-width** action button

  The row itself isn't a second link: one target, the button. No chevron.
- **Non-approvers with pending requests of their own:** after the rows, one muted line (`text-small text-text-secondary`): "{n} of your requests are waiting for approval →", linking to `/club/approvals`. The count comes from the approvals query the page already makes (`requested_by_user_id` is the viewer). It isn't counted, and since §7.2 the server no longer puts these requests in `waiting_on_you`, so they don't appear as rows either.

**Group 2, "In progress"**, shown when there are in-progress transfers:
- **Group heading:** `text-caption font-bold text-text-secondary` with the count. When Waiting on you is empty, add the hint "nothing for you yet" (`font-normal text-text-muted`).
- **Rows** come from `boardRows(board)`:
  - excluding `done`
  - excluding any card whose `link` equals a `waiting_on_you` item's `link` (normalise trailing slashes and query strings before comparing)

  Sort: furthest stage first, then most recently updated.
- **Each row** is `TransferRow` with `side="BOTH"`, `layout="compact"` from 640px (§5) or `"phone"` below, and `badges={false}`. Chased, stalled and escalated stay on the Transfers board.
- **Limit:** 4 rows from 640px and 3 below. If there are more, a footer reads "+{N} more on Transfers →".
- A board card that's your move but isn't in `waiting_on_you` (shouldn't happen) still shows here, with its red detail. Don't hide it.

**Empty states:**

| State | What shows |
|---|---|
| Both groups empty | "Nothing in progress." (`text-body text-text-secondary`) with "Browse players →" |
| Waiting empty, In progress not | Under the card header, "Nothing needs you right now." (`text-small text-text-muted`), then In progress |

**Accessibility:** each group is a `<section aria-labelledby>`, and rows are `<ul>`/`<li>`. The waiting row's button gets `aria-label="{verb}: {player}, {reason}"`.

### 4.3 At a glance (`components/dashboard/AtAGlance.tsx`, new)

Four figures. Each is a link: a whole row on laptop, a whole tile below.

| Figure | Value | Sub-line | Goes to | Problem state |
|---|---|---|---|---|
| Transfer budget free | `formatCompactCurrency(transfer_remaining)` | "of {total}" | `/club/finance` | Remaining < 10% of total: value `text-warning-text`, sub "Only {pct}% left" |
| Wage room a week | `formatCompactCurrency(wage_remaining_weekly)` | "of {total}" | `/club/finance` | Same rule |
| Squad | count (`squadSummary`) | "average age {avg}" | `/club` | Any position gap: sub "Need {n} {POS}…" in `text-danger-text font-semibold` (e.g. "Need 1 GK") |
| Contracts ending | count within 180 days, or "None" | "in the next 6 months" | `/club` | Any contract ≤ 60 days and not listed: value `text-warning-text`, sub "{Name} in {n} days" (the soonest), plus " · +{k} more" |

- **Laptop (≥ 1280):** a card with the heading "At a glance" (`text-section font-bold`, **no link**), then four rows divided by `border-rule`. Each row has the label (`text-caption font-semibold text-text-secondary`), the sub-line (`text-small text-text-muted`), the value right-aligned (`text-headline font-bold tabular-nums`) and a `›`. Rows `min-h-[60px] px-4 py-3 hover:bg-surface-inset`.
- **Tablet and phone:** the heading "At a glance" (`text-section font-bold`) above a grid of four tiles (`rounded-2xl bg-surface ring-1 ring-border px-3.5 py-3`, the whole tile a link). Each tile has the label, the value (`text-headline`) and the sub-line. On phones the labels shorten: "Budget free", "Wage room a week", "Squad", "Contracts ending".
- **Data:** `myClub.finance`, `squadSummary(squad, expiring)` (keep that helper and its tests), and `useOpenListings` for "not listed". No new queries.
- **Missing finance:** show "—" with the sub "Set budgets", linking to `/club/finance`.

### 4.4 For you (`components/dashboard/ForYouCard.tsx`, new)

- **Header:** "For you" (`text-section font-bold`) with "Shortlists →" (`/scouting/shortlists`).
- **Rows:** the shortlist market hits (existing query), at most 2 (1 below 640px). Each row has the photo, name + position, "On your {shortlist} shortlist · now listed", and the asking price (or "Price on request"). The row is a link to the listing. If there are more, "+{N} more →" goes to `/scouting/shortlists`.
- **AI line** (when `useAIStatus().available`): the last row, `bg-ai-bg border-t border-ai-ring`.
  - "✦ Ask TransferX" (`text-body font-bold text-ai-text`).
  - Two text buttons (`text-small font-semibold text-ai-text underline-offset-2 hover:underline`): **"Today's briefing"** and **"Scout report"**.
  - Each opens a `Sheet` holding the existing `BriefingCard` / `ScoutReportPanel`. Strip their outer margins inside the sheet. Their own "Brief me" / "Generate" buttons do the work, as today.
- **No hits:**
  - If AI is available: show "Nothing new from your shortlists." (`text-small text-text-muted`) and the AI line. Keep the header link.
  - If AI isn't available either: **hide the card**.

### 4.5 Setup line (`components/dashboard/SetupLine.tsx`, new)

- Shown when `useOnboardingSteps()` has steps left and isn't dismissed.
- **Content:**
  - a 40px ring with "{done}/{total}" (`text-caption font-bold`, `ring-[3px] ring-input-border`)
  - "Finish setting up your club" (`text-body font-semibold`)
  - a sub-line listing up to three remaining steps' short names (`text-small text-text-secondary`), e.g. "Crest and colours, your squad, your name"
  - "Continue →" (accent)
- The whole line is a button that opens the existing `Sheet` with `ClubChecklist`.
- `rounded-2xl bg-surface ring-1 ring-border px-4 py-3`, at the bottom of the page.

**Checklist changes** (`OnboardingChecklist.tsx`):
- Rename the club profile step to "Complete your club profile: crest, country and colours". Done stays `crest_url && country`; colours are optional, so the label shouldn't suggest they're required for done. Its short name is "Crest and colours". Its link goes to `/club#club-colours` when the crest and country are set but no colours are.
- **Add a step "Add your name"** (short name "Your name"), done when `user.full_name` is set, linking to `/account#name`.
  - It replaces the Dashboard's name prompt. Remove `useNamePrompt`'s use on the Dashboard.
  - Delete `components/account/NamePrompt.tsx` and its test: on 7 Dec 2026 only the Dashboard used them.
  - The step applies to every role that sees the checklist.
- Give each step a `short` field for the setup line. Update the checklist's tests for the new step and total.

---

## 5. `TransferRow`: a `compact` layout

Add `layout: "phone" | "tablet" | "compact"` and `badges?: boolean` (default `true`) to `components/board/TransferRow.tsx`. `compact` is for cards narrower than a full page (the Dashboard's left column is about 600px at 1280):

```
grid-template-columns: 36px minmax(0,1fr) 200px 80px 16px
[photo] [name + position / party · time left] [bars + stage / detail] [fee] [›]
```

- **Name line:** `text-body font-semibold` with the position in `text-small text-text-muted`, truncating. **Never** stack the position above the name.
- **Second line:** buying from / selling to and the club (`text-small text-text-secondary`), then " · {time left}" when there's a deadline (red when urgent or your move). There's **no separate due column**.
- **Stage column:** `StageSteps` + the stage name (`text-caption font-semibold`). The detail sits under it (`text-caption`, red when your move), only when `detailAfterStage` returns one.
- **Fee:** right-aligned `text-body font-bold tabular-nums`.
- **`badges={false}`** hides the chased, stalled and escalated badges and "+N more".
- The Transfers board keeps using `phone` and `tablet` unchanged.
- Add a test: `compact` renders the name and position on one line, has no due column, and hides badges when `badges={false}`.

---

## 6. What's removed

| Removed from the Dashboard | Replaced by | Delete the file? |
|---|---|---|
| `NeedsYouCard` | Your transfers, Waiting on you (§4.2) | Yes |
| `TransfersInProgress` | Your transfers, In progress | Yes |
| `MoneyCard` | At a glance (§4.3) | Yes |
| `TeamCards` | At a glance, Squad | Yes. Keep `squadSummary.ts` + tests |
| `MarketForYou` | For you (§4.4) | Yes |
| `RecentlyCompleted` | Transfers → History | Yes |
| `BriefingCard`, `ScoutReportPanel` inline | The AI line's sheets | No, they're reused |
| The name prompt row, the "Also" group | Setup steps (§4.5) | `NamePrompt` only if unused |
| `windowText` | `windowLine` (§4.1) | Yes |
| The completed-deals query on the Dashboard | — | — |
| `ListPlayerModal` on the Dashboard | List on My Club (D4) | — |

`grep` for each before deleting. `AgentDashboardPage` keeps its own components (§0.5).

**Phase B (teams).** The leagues-and-teams spec's §6.5 says the Dashboard follows the team switcher. With `TeamCards` gone:
- **One team selected:** At a glance shows that team's budget, wages, squad and contracts.
- **"All teams":** At a glance shows **club totals**, the sums across the teams the viewer can see. That matches that spec's decision D3 ("one budget per team, plus a club total"). There's no per-team breakdown on the Dashboard; Finance and My Club have it.
- **The teams spec:** update its §6.5 bullet "The Dashboard is ready for teams…" (it points at `TeamCards`) to point at §6 of this spec, with the two rules above.

---

## 7. Backend

### 7.1 Reasons as plain sentences

`backend/app/dashboard/service.py` builds each item's `reason`. The same text feeds the Dashboard, the sidebar, Lite, the digest email and the AI briefing. Replace the em-dash forms:

| Today | New |
|---|---|
| "Agent — commission to answer" | "Agent commission to answer" |
| "Commission agreed — move on to personal terms" | "Commission agreed: move on to personal terms" |
| "Personal terms — propose them" | "Propose personal terms" |
| "Terms agreed — move on to paperwork" | "Terms agreed: move on to paperwork" |
| "Personal terms — answer the player's side" | "Answer the player's personal terms" |
| "Personal terms — record the player's answer" | "Record the player's answer on personal terms" |
| "Paperwork — sign the transfer agreement" | "Sign the transfer agreement" |
| "Paperwork — record the medical" | "Record the medical" |
| "Paperwork — submit the registration" | "Submit the registration" |
| "Countered — your response needed" | "Countered: your reply needed" |
| "Offer received — awaiting your response" | "New offer to answer" |
| "Enquiry — awaiting your reply" | "Enquiry to answer" |
| "Enquiry — they replied" | "They replied to your enquiry" |

- "Complete the transfer", "Your move" and approval summaries stay as they are.
- Update `backend/tests/test_term_counters.py` and any other test that asserts these strings (`grep` the old ones).
- Check that Lite's waiting list and the digest email still read well. Change only the strings, not their logic.
- Checked on 7 Dec 2026: nothing parses these strings. Only `test_term_counters.py` (two asserts) and `DashboardPage.test.tsx` use them.

### 7.2 A member's own approval requests aren't waiting on them

- **Today:** `_approval_items` gives an approver the club's pending approvals. It gives a member **without** `APPROVE_ACTIONS` their **own** pending requests, and those go into `waiting_on_you`. So:
  - the sidebar badge, Lite, the digest and the AI briefing count a request that's waiting on someone else;
  - the Dashboard shows it as a "Review" row the member can't act on;
  - the "Also" line counts it again.
- **Change:** without `APPROVE_ACTIONS`, `_approval_items` returns nothing. An approver's items are unchanged. The member's own requests are shown by the muted line in §4.2, which reads the approvals list, not `waiting_on_you`.
- **Test** (`backend/tests/`, beside the dashboard tests): a member without `APPROVE_ACTIONS` with a pending request of their own gets no approval item in `waiting_on_you`. An approver at the same club still gets it.

---

## 8. Tests

**Unit:**
- `windowLine`: not enforced → `null`; open → "{name} closes in …"; closed with next → "{name} opens in …"; closed without next → "Window closed".
- `transfersForCard(board, waiting)` (put the split in a pure helper in `YourTransfersCard.tsx` or `components/dashboard/transfers.ts`):
  - a board card whose link matches a waiting item is excluded from In progress
  - links are normalised
  - done is excluded
  - the sort is furthest stage, then most recent
- `glanceFigures(finance, summary, expiring, listedIds)`:
  - the warning under 10%
  - "Need 1 GK"
  - the soonest unlisted contract ≤ 60 days with "+k more"
  - "None"
  - missing finance → "—"
- `TransferRow` `compact`: §5.
- `OnboardingChecklist`: the new name step, the renamed profile step, the short names.

**`DashboardPage.test.tsx`** (rewrite for the new layout):
- the `h1` is the club's name
- with no colours there's no band box
- the header has no "waiting on you" pill, no greeting and no "Add club colours"
- the Waiting on you count equals `waiting_on_you.length`, each row has one action button with the right verb, and rows over 5 collapse behind "Show all"
- a transfer that's in `waiting_on_you` isn't repeated under In progress
- In progress shows at most 4 rows (3 on phone) and "+N more on Transfers →"
- At a glance has four links with the right targets, and shows the warning and gap states
- For you hides when there are no hits and AI isn't available. "Today's briefing" and "Scout report" open sheets
- the setup line shows while steps remain and opens the checklist sheet
- **none** of these render: "Recently completed", "Money", "Your squad", "Needs you", "Also"

**Backend:** the reworded reasons (§7.1), and a member's own requests left out of `waiting_on_you` (§7.2).

---

## 9. Manual checks

At **390 × 844, 768 × 1024, 1024 × 768 and 1280 × 800**, in light and dark, as `arsenal@transferx.com` (demo data), without colours and then with `#DB0007` / `#FFFFFF`:

1. **Phone:** the first Waiting on you row starts ≤ 260px from the top, and the page is ≤ 1,450px (measure both).
2. **Laptop:** Your transfers and At a glance are fully visible at 800px high.
3. **A transfer appears once.** Take a deal that's waiting on the club (on the demo data, Caicedo's). After a demo reset, start one in a demo run: make an offer to a house club and accept its counter. It shows under Waiting on you with "Open", and not under In progress.
4. **Transfer rows at 1280:** full names ("R. Gravenberch", "M. Ødegaard") on one line, no overlap, no empty column.
5. **At a glance:** each figure opens the right page. Lower the demo budget to under 10% to see the warning. Set a contract to end in 45 days to see the contract line.
6. **For you:** Garnacho shows. The AI sheets open and generate. With AI off, the line disappears.
7. **Setup:** the line shows "3/6"-style progress with the name step, and the sheet opens. When all steps are done, the line disappears.
8. **Window:** with no window enforced, no window line. With an open window, the countdown shows.
9. **200% zoom at 1280:** the layout drops to one column without overlap.
10. **`measure-type.mjs` on `/dashboard`:** 0% of text under 13px. At most 6 sizes on screen.

---

## 10. Build order (one commit each; the page works after every step)

1. Backend: reasons (§7.1) and own requests (§7.2) + tests.
2. `TransferRow` `compact` layout and `badges` prop + test.
3. `windowLine` and the slimmed `ClubBand` (§4.1).
4. `YourTransfersCard` (+ helper and tests). It replaces `NeedsYouCard` and `TransfersInProgress` on the page.
5. `AtAGlance` (+ `glanceFigures` and tests). It replaces `MoneyCard` and `TeamCards`.
6. `ForYouCard` with the AI sheets. It replaces `MarketForYou`, the inline `BriefingCard` / `ScoutReportPanel` and `RecentlyCompleted`.
7. Checklist changes, `SetupLine`, and the name prompt removed from the Dashboard.
8. The layout grid (§3). Delete unused components (§6). Rewrite `DashboardPage.test.tsx`.
9. Docs (§12).

---

## 11. Risks

- **People used the inline "List" on contracts running out.** It's now one tap away on My Club (D4). If it's missed, the fix is a server-side waiting item (Q2), not a client row.
- **People liked Recently completed on the Dashboard.** It's one tap away on Transfers → History. Watch for feedback.
- **The board and the dashboard disagree on links**, so a transfer shows twice. The link normalisation and its test cover this. If a kind's links differ in shape (e.g. `/enquiries/{id}` vs `/players/…?enquiry=`), match on kind and id instead, and note it in the PR.
- **Wording changes in reasons** reach Lite, the digest email and the AI briefing. They're plainer everywhere. Check one digest email by hand.
- **An action held for approval can show twice under Waiting on you.** It shows as the approval ("Review") and, when it's also the club's move, as the offer itself. Approval links (`/club/approvals?id=…`) never match a board card, so the de-duplication in §4.2 doesn't touch it. It's the same today, and arguably two different actions: the approver decides the request, and the offer still needs an answer. Don't treat it as a bug in this build.
- **The badge drops for members who aren't approvers** (§7.2): their own requests no longer count. That's the fix, but say so in the release notes.

---

## 12. Docs (`documentation-standards`)

- **`docs/design-system/SCREENS.md`:** replace the Dashboard entry with §3–§4 (three blocks, their contents and order).
- **`docs/design-system/RESPONSIVE.md`:** the Dashboard row: two columns from 1280, one below. At a glance has four tiles from 768 and two by two below.
- **[`docs/feature_spec/club-dashboard/README.md`](./README.md):** set `status: Superseded in part` and add a line at the top saying its layout (§4, and §5's `TeamCards`) is replaced by this spec, while its club colours (§3) and sidebar club card (§6) still apply.
- **`docs/feature_spec/leagues-and-club-teams/README.md` §6.5:** replace the bullet "The Dashboard is ready for teams…" with a pointer to §6 of this spec and its two rules (one team; "All teams" shows club totals).
- **`docs/CHANGELOG.md`** and **`docs/feature_spec/README.md`** (add this spec).
- **This file:** `status: Implemented {date}` with deviations.

---

## 13. Where the mock differs (this README wins)

- **Respond vs Open.** The mock's waiting row says "Respond" for Caicedo, whose item is a deal. Use today's verbs: a deal is "Open" (§4.2).
- **The mock's For you AI row** says "✦ Scout report" with one Generate button. Build the "✦ Ask TransferX" line with two text buttons (D6).
- **The mock's setup sub-line** reads "Crest and colours, your squad, your team, your name". Build it from the remaining steps' short names, at most three.
- **The mock's header** shows "January window opens in 32 days" as a sample (the demo has no window). With no window enforced, show nothing (§4.1).
- **The mock's tablet header** is the same red band. Without colours it's the plain header (§4.1).
- **The mock's crest** is a stand-in shield. Use `crest_url` through `FallbackImage`.
- **The mock doesn't show the window banners.** Keep `TransferWindowBanner` and `DeadlineBanner` under the header (§3).
- **"nothing for you yet".** The mock shows it beside "In progress" even with Caicedo waiting above. Show it only when Waiting on you is empty (§4.2): next to a waiting item it reads as a contradiction.

---

## 14. Review changes (7 Dec 2026)

Checked against `main` at `9aa3a3c` before building. What changed from the version handed over on 30 Nov:

- **Paths.** The two specs it builds on are `club-dashboard/README.md` and `transfers-board-mobile/README.md` in the repo, not `README_DESIGN_CHANGE.md` / `README_TRANSFERS.md`. Section references now match that file: the band is §4.1 (colours §3.3), and what's replaced is §4 and §5's `TeamCards`.
- **A member's own approval requests (§7.2, new).** The handed-over spec said they "aren't counted", but the server already counted them in `waiting_on_you` (badge, Lite, digest) and showed them as rows. Decided: exclude them on the server. The muted line reads the approvals list.
- **Phase B, "All teams" (§6).** Decided: At a glance shows club totals.
- **The mock is in the repo.** The mock, `support.js` and the screenshots of the Dashboard as built are in this folder. Option A was rendered and checked against this README. It matches on the layout at each width, single appearance, one link per block, full names on one line at 1280, and the first-screen targets (about 220px to the first waiting row on a phone; Your transfers, At a glance and For you above 800px on a laptop). The differences are in §13, including the "nothing for you yet" hint, added here.
- **Smaller.**
  - `timeLeft` names its file (`lib/timeLeft.ts`).
  - `NamePrompt` is deleted, since only the Dashboard used it.
  - The approval-and-offer double row is a known case in §11, not a bug.
  - Manual check 3 says how to set up a waiting deal after a demo reset.
- **Checked and unchanged.**
  - Every component, helper, route, anchor, token and script the spec names exists.
  - The 13 reason strings in §7.1 match the server, and nothing parses them.
  - The dashboard and the board build identical links for offers, deals and enquiries, so §4.2's de-duplication works as written.

---

## 15. As built (7 Dec 2026)

Built on branch `dashboard-simple`, one commit per step of §10.

**Deviations:**
- **The waiting row's deadline** uses the existing ticking countdown (`useDeadlineCountdown`, as Needs you did), not the static `timeLeft` in §4.2. It counts down without a reload, like every other deadline in the app.
- **Waiting rows get their position, side and stage from the matching board card.** A waiting item carries only the club's name. Where no board card matches (an approval), the row shows the club's name and no position.
- **Shortlist hits have no photo** (`ShortlistHit` carries none), so For you rows show initials.
- **The checklist's labels drop their em dashes** ("Invite your team: scouts, …"), as the reasons do (§7.1).

**Not done:**
- **Lint:** the frontend has a `lint` script, but eslint isn't a dependency, so it can't run. That was already the case before this build.
- **Most of the manual checks in §9.** Arsenal and Liverpool were checked on the local data, through the dev server and a read-only view-as session, at 390 × 844, 768 × 1024 and 1280 × 800, in light mode:
  - **Phone:** the first Waiting on you row starts about 225px down, and the page is about 1,080px long (targets 260 and 1,450).
  - **Laptop:** all three blocks fit in 800px.
  - **Single appearance:** Liverpool's Bogle deal shows once, under Waiting on you with "Open".
  - **Header:** a club with colours (Arsenal) gets the band; one without (Liverpool) has no box.
  - **At a glance:** the contract line shows ("V. Gyökeres in 55 days · +1 more").
- **Still to check by hand:**
  - dark mode, and 1024px;
  - a full In progress list at 1280 on the demo data (locally there was only one open deal, and it was waiting);
  - 200% zoom;
  - `measure-type.mjs`.
