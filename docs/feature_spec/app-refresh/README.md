---
title: "App refresh: square corners, one job per colour, clearer next steps"
last_updated: 2026-12-26
status: Implemented 2026-12-26 (differences in section 13)
owner: "TODO: assign a Product Owner"
---

# App refresh

Written against `main` at `6e6162f` (25 Dec 2026), then checked against the code at `da4ffd9` (after PR #141) and corrected. [Section 16](#16-corrections-after-checking-the-code) lists what changed from the design handoff.

**Goal.** Keep the look the app has (Inter, light theme, the same blue, the same layouts) and make it:

- less like a generic AI-built app: square corners, fewer pills, no tinted boxes, no ✦ or purple
- easier to act on: one solid button per page, the most urgent thing first
- consistent in colour: each colour has one job, on every page

**Mocks in this folder.** They need `support.js` beside them.

| File | Covers |
|---|---|
| `TransferEx - Sharp and Colour.dc.html` | Colour key, Dashboard, offer page, Browse players, deal steps |
| `TransferEx - Player Page.dc.html` | Player page, and its states |
| `TransferEx - Deal Page.dc.html` | Deal page, and its later steps |
| `TransferEx - My Club.dc.html` | My Club, and its Stats tab |

**The approved layouts are in `screens/`**, one picture per page and device, taken from the mocks. The owner has approved these layouts. Open the matching picture before building each page, and build that layout.

| Page | PC (1280) | Tablet (768) | Phone (390) | Other states |
|---|---|---|---|---|
| Dashboard | `dashboard-pc` | `dashboard-tablet` | `dashboard-phone` | |
| Offer page | `offer-pc` | `offer-tablet` | `offer-phone` | |
| Browse players | `browse-pc` | `browse-tablet` | `browse-phone` | |
| Player page | `player-pc` | `player-tablet` | `player-phone` | `player-state-for-sale`, `-countered`, `-own-with-bids` |
| Deal page | `deal-pc` | `deal-tablet` | `deal-phone` | `deal-phone-messages`, `deal-step-paperwork`, `-last-day`, `-completed` |
| Deal steps | `steps-pc` | `steps-pc` | `steps-phone` | |
| My Club | `club-pc` | `club-tablet` | `club-phone` | `club-stats-tab` |

**Which source to follow**

- **Layout** (what is on the page, its order, grouping, columns, relative size and spacing): follow the pictures. Read exact sizes from the mock's HTML and CSS. Don't copy its code: build with the app's own components and tokens.
- **Behaviour, data, permissions, wording rules and colour tokens:** follow this README.
- **Sections 12 and 16** list what the mocks leave out, show differently or get wrong. There, this README wins.
- **Older specs** in `docs/feature_spec/` (dashboard, transfers board, offer room, deal room, browse players, player actions, type and colour, My Club): where they disagree with this one on layout, style or colour, this one wins. Their behaviour rules still stand unless this README changes them.
- If a layout can't be built as pictured (missing data, a permission rule, not enough room for real names), stop and say so. Don't quietly choose a different layout.

---

## 0. Before you start

1. Follow `AGENTS.md`: branch `app-refresh`, one commit per build step (section 13), and pull requests as section 13 says. Never commit to `main`.
2. Read `docs/design-system/RULES.md`, `TOKENS.md` and `RESPONSIVE.md`. This spec **replaces** parts of them (section 11). Update them in the same commit as the code.
3. This folder holds the handoff: this file, the mocks and `screens/`.
4. This is mostly a front-end change, with no migrations. The backend adds a few read-only fields, each in the step that needs it:

   | Field | For | Section |
   |---|---|---|
   | `DashboardItem.is_loan` | Never ranking a loan against a transfer fee | 5.1 |
   | `DashboardItem.deadline` on deals, from `Deal.expires_at` | A deal on its last day sorting first | 5.1 |
   | `OrderBookEntry.expires_at`, on the selling club's entries only | "Time left" in the offers table, and the bids panel | 6, 8.1 |
   | `window_country` on `GET /deals/{id}/real-world` | "England's window opens" | 8.2 |
   | `is_loan` on the Transfers board's cards and their other items, and `deadline` on the other items | "3 bids, best £33.5M", "First ends in 1 day" | 8.3 |
5. Keep every capability check, query key, mutation, confirmation and websocket behaviour. If a step seems to need one changed, stop and say so.
6. Already fixed on `main`, so don't redo them: the phone action bar sitting under the tab bar, and the two form-score scales.

---

## 1. Decisions

| # | Decision |
|---|---|
| D1 | Every corner is square, except the round shapes in 2.2. |
| D2 | Blue means "yours to act on". Red means "under 24 hours left", errors and destructive actions. Amber means "take care". Green means "good for you, or done". Grey means "nothing to do". |
| D3 | "Your move" changes from red to **blue**. Red then stands out when time is short. |
| D4 | Buying, selling and loans have no colour. An arrow and words say which. |
| D5 | One solid blue button per page. Everything else is outlined or a link. |
| D6 | The AI has no look of its own: no ✦, no purple. Its text still says when something was suggested by TransferEx. |
| D7 | Several bids for one of your players are one row. Waiting items are sorted by deadline, deals included. |
| D8 | Counts beside menu items are blue, because they count things to do. The alerts count is grey. |
| D9 | Bottom tabs also appear on tablets, and are hidden on offer, deal and player pages. |
| D10 | "Buy a player" leaves the top bar. "Listings" leaves the menu. Both routes still work. |

---

## 2. Theme (`frontend/src/index.css`)

### 2.1 Corners

Add to the existing `@theme` block:

```css
  --radius: 0px;
  --radius-xs: 0px;  --radius-sm: 0px;  --radius-md: 0px;  --radius-lg: 0px;
  --radius-xl: 0px;  --radius-2xl: 0px; --radius-3xl: 0px; --radius-4xl: 0px;
```

I built the app with this change to test it. It squares every `rounded`, `rounded-sm` … `rounded-3xl` class, including the side variants and the `sm:` and `file:` ones, with no component edits.

It does **not** change `rounded-full` (about 199 uses) or `rounded-[Npx]` (39 lines). Those need the sweep below. Don't redefine the `rounded-full` utility: spinners and switches need it.

### 2.2 The `rounded-full` and `rounded-[Npx]` sweep

**Keep round:** `Spinner`, radio inputs, on/off switches (track and knob), and the loading-dot animations.

**Make square** (delete the class):

- `Badge`, `FormBadge`, `FairValueBadge`, `VerifiedBadge`, and every count
- avatars and player photos: in `FallbackImage`, both kinds lose their shape class; also `Avatar` and `Skeleton`
- filter chips, tab pills, segmented controls, and the `rounded-[20px]` chips
- progress bars and their tracks, step markers, and tick circles
- cards using `rounded-[14px]`, and sheets using `rounded-t-[26px]`

**Remove, don't square,** the small coloured dots that sit beside a label already saying the same thing: the dot before "Your move" in `StatusCardShell`, before "Waiting on you", before "Listed", and in `DealProgress`. Keep a dot where it is the only sign of something (unread messages), as a 6px square with its existing label.

### 2.3 New colour tokens

Every tag and step pair below reaches at least 6:1 in both themes. `accent-active` on `accent-bg` is only 4.38:1 in the dark theme, so selected things use `selected-text`. On `accent-bg` and `row-urgent-bg`, small text is `text-secondary`, never `text-muted` (4.42:1 and 4.5:1). Add each to `@theme inline`, `:root` and `[data-theme="dark"]`.

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--tag-urgent-bg` / `-text` | `#b42318` / `#ffffff` | `#b42318` / `#ffffff` | Under 24 hours |
| `--tag-soon-bg` / `-text` | `#ffd98a` / `#5c3200` | `#5a4413` / `#fcd34d` | 1 or 2 days |
| `--tag-act-bg` / `-text` | `#d9e6f8` / `#174a95` | `#172d4f` / `#b9d4fd` | For sale |
| `--tag-plain-bg` / `-text` | `#e6e9ed` / `#344054` | `#263449` / `#cbd5e1` | 3 days or more |
| `--step-done-bg` / `-text` | `#d3ebdc` / `#0f5a32` | `#123d25` / `#86efac` | Finished step |
| `--step-now-bg` / `-text` | `#215fbc` / `#ffffff` | `#5b9bf8` / `#0b1220` | Current step, your move |
| `--step-wait-bg` / `-text` | `#475467` / `#ffffff` | `#cbd5e1` / `#0b1220` | Current step, someone else's move |
| `--step-next-bg` / `-text` | `#e0e4e9` / `#475467` | `#1e293b` / `#cbd5e1` | Step to come |
| `--row-urgent-bg` | `#fdf1f0` | `#2a1215` | Background of a row under 24 hours |
| `--selected-text` | `#0347a2` | `#93bdfb` | Text on `accent-bg`: the active menu item, selected chips |

For amber, green and red **text**, use the existing `warning-text`, `success-text` and `danger-text`. The mocks use slightly different shades; the existing tokens win.

### 2.4 Tokens to remove

Once nothing uses them (section 9): `--dir-buy-*`, `--dir-sell-*`, `--dir-loan-*`, `--ai-*`, and their `@theme inline` lines and `PAIRS` entries in `designSystem.test.ts`.

After changing any `/opacity` utility, re-run `frontend/scripts/gen_color_mix_fallback.py` as the comment in `index.css` says.

---

## 3. Shared pieces

### 3.1 `TimeTag` (new, `components/ui/TimeTag.tsx`)

The label with the pointed left end, taken from the logo.

```tsx
<TimeTag at={iso} />               // "23h left", tone from the time
<Tag tone="act">For sale</Tag>     // the same shape with fixed text
```

- Shape: `clip-path: polygon(9px 0, 100% 0, 100% 100%, 9px 100%, 0 50%)`. Padding `0 9px 0 17px`, height 22px, `text-caption` semibold, no wrapping.
- Text: "45m left", "23h left", "1 day left", "2 days left". Round down, as `lib/timeLeft.ts` does. When time has run out: "Time's up".
- Tone, from one new helper in `lib/timeLeft.ts`, `timeTone(iso)`:

| Time left | Tone |
|---|---|
| Under 24 hours, or passed | `urgent` |
| 24 to under 72 hours ("1 day", "2 days") | `soon` |
| 72 hours or more | `plain` |

- **Only colour an item that is waiting on this viewer.** For anything waiting on someone else, show the same words as plain muted text with no tag.
- Not focusable. `title` gives the exact time, using `expiryWhen` from `ExpiryLine`.
- On a row that groups several offers, the tag says whose time it is: "First ends in 23h". Without that, it reads as the best offer's deadline, which it often isn't.
- Replace the local countdown styling in `YourTransfersCard`, `WaitingOnYouBand`, `WaitingStrip`, `TransferRow` and `SquadTable`.

### 3.2 `Direction` (replaces `DirectionBadge`)

Logo-style arrow, then words, in `text-text-secondary`, with no background or ring.

| Case | Arrow | Words |
|---|---|---|
| Buying | points left | "Buying from Tottenham" |
| Selling | points right | "Selling to Brentford" |
| Loan in / loan out | left / right | "Loan from Chelsea" / "Loan to Fulham" |

The arrow is `aria-hidden`. If the club is hidden, use the name the API gives ("A Premier League club").

### 3.3 `Button`

- `rounded-*` classes become square from the theme. Remove `shadow-sm` from `primary`.
- **One `primary` per page** (D5). Lists of actions: the first, most urgent row is `primary`; the rest are `secondary`.
- `danger` buttons keep red text. "Reject", "Decline" and "Collapse" are never solid.

### 3.4 `StatusCardShell` (`components/transfer/StatusCardShell.tsx`)

The one panel that says what happens next, on the offer and deal pages.

- 1px `border` ring, no shadow, and a 3px top bar in the tone's colour:

| Tone | Top bar | Overline colour |
|---|---|---|
| `you` | `accent` | `accent` |
| `wait`, `info`, `closed` | `text-secondary` | `text-secondary` |
| `hold` | `warning-fill` | `warning-text` |
| `done` | `success` | `success-text` |
| `collapsed` | `danger` | `danger-text` |

- Delete the red version of `you`. A short deadline shows as a red `TimeTag` at the top right instead. The panel stays blue.
- Overline is sentence case ("Your move"). Stop using `eyebrow` here.
- Below 640px the buttons stack full width, primary first.

### 3.5 Steps (`DealProgress`, `StageSteps`)

Replace the pills and the phone progress bar with one row of arrow shapes.

- Each step: `clip-path: polygon(0 0, calc(100% - 13px) 0, 100% 50%, calc(100% - 13px) 100%, 0 100%, 13px 50%)`; the first step has a flat left edge. Steps overlap by 9px.
- From 768px: 42px high, with the `STAGE_SHORT` label. Finished steps start with ✓.
- Below 768px (640px in the first draft, but six labels were cut off there): 26px high, no labels inside, with "Step 3 of 6: Personal terms" above, and ", your move" after it when it is. Blue and dark grey are too close in lightness to say that alone (1.25:1). Keep "Show all stages", which still opens the full list.
- Current step: `step-now` when `view.tone === "you"`, otherwise `step-wait`. Pass the tone in from `DealDetailPage`.
- Collapsed: every step is `step-next`, with "Collapsed at personal terms" above.
- Keep it an `<ol>` with `aria-current="step"`, and keep the screen-reader text for done and now.
- `StageSteps` (board rows) uses the same colours at its small size, and keeps its `aria-label`.
- Move the notes line ("Clubs agreed £1.5M · Commission agreed …") to the "How this was agreed" tab.

### 3.6 Form scores (`lib/form.ts`, `FormBadge`)

| Score | Colour |
|---|---|
| 65 and over | `success-text` |
| 40 to 64 | `text` |
| Under 40 | `warning-text` |
| None, or 0 with no games | "None yet" in `text-muted` |

Never red. `FormBadge` becomes plain text, "Form 83", with no box or ring. Trend is words where there is room ("4 lower than before") and nothing in lists. Update the existing tests for the old bands.

### 3.7 Prices against the model

Colour is from the viewer's side, which `FairValueBadge` already supports:

- 2% or more in your favour: `success-text`
- 2% or more against you: `warning-text` (never red)
- closer than that: `text`

Wording: "5.7% over model", "11.7% under model". Drop "well above", "well below" and the confidence pill from the line; keep confidence, the range and the date in the existing breakdown popover. A LOW-confidence figure stays muted and says "low confidence".

### 3.8 Filters, tabs and segmented controls

- Selected chip: `accent-bg` background, `accent` ring, `selected-text` text, semibold. This replaces the solid `ink` chip.
- Tabs: text with a 3px `accent` line under the active one. My Club's grey tab tray goes.
- Counts inside tabs are plain text: "Listings 1".

---

## 4. Shell and menu

**Side menu, 1024px and up.** Text only, no icons. Order for clubs:

- Home: Dashboard, Transfers, Ask TransferEx
- Find players: Browse players, Shortlists, Recent transfers
- Club: My Club, Finance, Team, Approvals

Active item: `accent-bg`, `selected-text` text, 3px `accent` bar on its left edge. Keep the Deadline day item and its rules, and the agent, player and staff menus, with the same styling. Keep the capability gates.

**Top bar, 1024px and up.** "Sell a player" (plain text link, same `eligible` and `canSell` checks), then alerts with a grey count, then search. Remove "Buy a player". `/players/market` is one click away in the menu.

**Header, below 1024px.** Keep the menu button, logo, search, bell and avatar. Remove the waiting count beside the logo, since the tabs show it. Remove the compact Buy and Sell buttons; add "Sell a player" to the drawer menu.

**Bottom tabs, below 1024px** (`MobileBottomNav`: `md:hidden` becomes `lg:hidden`, and the media query changes from 768px to 1024px).

- Home, Transfers, Market, Club, Ask. Text only, 44px minimum height, 2px `accent` line on top of the active tab.
- Count on Transfers in `accent` with `on-accent` text. It counts transfers only, as the side menu does (5.1). Approvals show on Home.
- **Hidden on** `/offers/:id`, `/deals/:id` and `/players/market/:id`, which all have a Back link. Not hidden on `/offers/new`.
- When hidden it must unmount, so `--bottom-nav-h` is removed and `PlayerActionBar` drops to the bottom edge. Check `AppShell`'s bottom padding (`md:pb-0` becomes `lg:pb-0`) in both cases, and `DemoControl`, `CompareBar` and `PushSoftAsk`, which are positioned near it.

**Listings.** Remove it from the club menu only. `/sales`, `/sales/:id` and links to them keep working. Browse players' "For sale" filter covers it (section 7).

---

## 5. Dashboard (`pages/dashboard`, `components/dashboard`)

### 5.1 One row per player

Add `groupWaiting(items: DashboardItem[])` in `components/dashboard/transfers.ts`, with tests.

- Backend first: add `is_loan`, and send a deal's `expires_at` as its `deadline`. Today deals have none, so "Complete the transfer, 9h left" would sort below an offer with 30 days left. Check what else reads the waiting list's deadline (the daily digest and the assistant) and that it still reads well.
- Key: `player_id` + `side`, for `kind: "offer"` on the **selling** side only. Everything else stays one row each. Items without a `player_id` are never grouped.
- A group of two or more becomes one row:
  - reason: "3 offers to compare, best from Tottenham". If the best bidder's name is hidden or missing: "3 offers to compare".
  - amount: the highest; deadline: the earliest, worded as in 3.1 ("First ends in 1 day"), because it may be another club's
  - link: the highest offer's page, which already opens with the full list of bids. Button: "Compare".
- **Loans must not be ranked against transfer fees.** `DashboardItem` doesn't say which offers are loans. That is what `is_loan` is for (`_offer_items`). If any offer in a group is a loan, show no "best" and no amount.
- Order: earliest deadline first, then items with no deadline in the server's order.
- **Two counts, each the same everywhere,** both after grouping:

  | Count | Where |
  |---|---|
  | Transfers waiting on you: offers, deals and enquiries | Transfers in the side menu and in the bottom tabs |
  | Everything waiting on you: those, plus approvals | "Waiting on you" on the Dashboard, and the app icon |

  Approvals keep their own count in the side menu. Check the Transfers page's own count matches the first. If it can't, report it rather than forcing it.
- Notifications also set the app icon's number (`app_badge` in `notifications/push.py`, read by `sw.js`). Count grouped rows there too, or each notification undoes the app's figure.
- Lite, digest emails and the wording of notifications keep using the server's list unchanged.

### 5.2 Layout

"Waiting on you" is its own card, first, with a 3px blue top bar and "5 to do" beside the title (not "5 players": it also holds approvals and enquiries).

- Row: photo or initials, name, position (plain text), reason, `Direction`, then amount with its `TimeTag` under it, then the button.
- The reason is `text`, not red.
- A row under 24 hours has `row-urgent-bg` across the full width of the card.
- First row's button is `primary`; the others are `secondary`.
- Show 5, then "Show all 8".
- Remove the "cash in / cash out" hint.

"In progress" follows with no card: it sits on the page background with ruled rows and secondary text, titled "In progress, nothing for you to do". Then "All transfers".

If nothing is waiting: "Nothing needs you right now." in the same place, with no blue bar.

"At a glance" and "For you" keep their data. White cards, plain values. "Contracts ending" says "Not known" with "24 contracts missing" under it while most of the squad has none, never "None". "For you" loses its purple panel; Ask TransferEx is in the menu.

Keep `ClubBand`, `SetupLine`, `TransferWindowBanner` and `DeadlineBanner` as they are, apart from the shared styling. The mock leaves them out for space.

| | Layout |
|---|---|
| PC, from 1280px | Transfers left (1.75), At a glance and For you right (1) |
| Tablet | One column. At a glance is one row of four |
| Phone | One column. Row button full width under the row, 44px high. No initials |

`WaitingOnYouBand` (agent dashboard) gets the same row and card styling.

---

## 6. Offer page (`pages/offers/OfferDetailPage.tsx`)

- `getOfferStatus`, when it's your move and you are the **seller**: if there is a higher open bid, Counter is `primary` and Accept is `secondary`. Otherwise Accept stays `primary`. `viewer.standing` holds only wording today, so add the `rank` to what `sellerRanking` returns. A loan has no rank: Accept stays `primary`. So does an offer opened from a notification's Accept (`pushAction`). For a buyer, nothing changes.
- The better bid is already in the body text ("Tottenham have offered £5.5M more"). Keep it.
- The deadline is shown once: in the status panel for your move, or by `ExpiryLine` otherwise. Not both.
- `SellerOrderBook` becomes a small table: Club, Offer, Against model, Time left. "Time left" needs `expires_at` on the selling club's entries, which the API doesn't send yet. "Best" and "This offer" are words beside the club. The current row uses `accent-bg`, with "This offer" in `text-secondary`. Remove the green depth bars and rank numbers. Rows still open the offer. Loans say "loan fee" and are not ranked.
- Below 640px, drop "Time left" from the table and show it under the club name.
- `BudgetImpactCard`: title "If you accept" / "If you pay this". Rows: budget now, budget after with the change under it, approval needed. Keep its other rows and its counter mode.
- "✦ Suggest a counter" becomes "Suggest a counter", a `secondary` button.
- Keep the confirmation dialogs exactly as they are.

---

## 7. Browse players (`pages/market/PlayerMarketPage.tsx`, `PlayerCard`, `PlayerListRow`)

Card, on PC (3 across) and tablet (2 across). Phone uses one ruled list with the same content.

- Top: photo, name, position in muted text, then "Chelsea, 21".
- Bottom left: `£31M asking`, or `£44M model`, or "Make an offer" when listed without a price. Under an asking price: "161% over model", coloured by 3.7 for a buyer.
- Bottom right: "Form 83". Above it, a `For sale` tag when `open_to_offers` is true.
- Remove the "Contracted" badge. Keep "Free agent" as words in place of the club.
- Names must fit on one line; truncate with a `title`.
- Keep the compare and shortlist buttons. Put them in the top right corner of the card and show them on hover and keyboard focus from 1024px. Below 1024px they are always visible, in the row's existing place.

Filters, left on PC and in the sheet below 1024px: keep every filter. "Listed only" is renamed "For sale" and moves up beside "Buyable on TransferEx".

"✦ Describe" becomes a "Describe" text button in the search box. "✦ Picks for your squad gaps" becomes "Picks for your squad gaps", a plain link row.

---

## 8. Player, deal and club pages

### 8.1 Player page (`pages/market/PlayerMarketDetailPage.tsx`)

- **Header:** name, then "**Forward**, Manchester City, 25", then "Norway, 195 cm, 88 kg". Position in full. No badges, except Verified and "Free agent" as words. Move birth date and place to "On record".
- **Buttons from 1024px:** More, Shortlist, secondary, primary, in that order. Below 1024px: Shortlist and More in the top row, `PlayerActionBar` at the bottom. All labels and logic still come from `playerSituation`.
- **When something is happening,** add a `StatusCardShell` under the header and hide the header's own primary button, so there is only one:

| Situation | Overline | Headline | Primary |
|---|---|---|---|
| Listed, you can buy | You can buy him, with a `For sale` tag | "Chelsea are asking £31M" + model line | Make an offer |
| Your offer was countered | Your move + `TimeTag` | "Tottenham want £36M" + "You offered £30M." | Respond |
| Your offer is with them | Waiting on Tottenham | "Tottenham are considering your £30M offer" | none; "View your offer" as `secondary` |
| Your player has bids | Your move + `TimeTag` ("First ends in 1 day") | "3 clubs have bid for him" + best bid | Compare offers |
| Your player is in pre-contract talks | For your information | "Fulham are in pre-contract talks with him" + "You can still sell him until he agrees terms." | List for sale, or View listing |
| You are in talks with him | Talks open | "You're in talks with him" + "Other clubs can still approach him until he agrees terms." | View the deal |

  Only one panel shows. If several apply, the first of: your move, your offer with them, talks, listed. Every other situation in `playerSituation` (free agent, deal running, club not on TransferEx, role can't trade) keeps its note and buttons as now.

  Pre-contract talks (PR #141) are shown only to the clubs in them. A third club must see nothing: the server already leaves `active_deal` out for them.

  Use data the page already loads (`myOffer`, `competition`, the listing). If a listing has no price: "Chelsea are open to offers". Below 1024px the action bar shows the same buttons, and the panel shows none.

- **Facts strip:** model value with its range, "If you paid that" (budget left after the model value), contract, form. "If you paid that" is new: `transfer_remaining` minus the model value, club accounts with a budget only, never on your own player. If it is below zero, show the shortfall in `warning-text`: "£4M more than you have".
- On your own player that slot is "Your value", with the existing inline edit.
- `PlayerFitCard` becomes a white card in the right column, "Squad fit", with a `secondary` "Check squad fit" button. **Content built early (2026-12-25), moved to the right column in step 8:**
  - "Squad fit · written by AI", then a verdict in words: "Fills a gap", "An upgrade, not a need", "Cover" or "Not needed". No score.
  - One sentence comparing the player with the club's own in that position, then at most two points for and two against. No "show more".
  - The server holds it to that: it writes the sentence itself, allows only the verdicts the figures support, and drops points that are too long, repeat the form comparison, or have a figure it didn't supply (`backend/app/ai/fit.py`).
- **On record** (right column): last transfer, last TransferEx move, wage, release clause, market value, born. Anything missing says so in words. It replaces the line of small text.
- **Stats table:** columns must fit at 1280px. On phones, one table: Apps, Goals, Assists, Rating, with "All columns" opening the rest in the existing sheet. This replaces the stacked boxes.
- Keep every panel for agents, players and your own players, and `RealWorldMoveBanner`, `DealBanner` and `PlayerActionNote`.

### 8.2 Deal page (`pages/deals/DealDetailPage.tsx`)

Order: header, steps, status panel and key dates, tabs, content.

- **Header:** name; "**Loan to Fulham**, then they must buy" or "**To Fulham**, permanent"; then position and agent. Club names stay links. Amount on the right with "loan fee" or "fee".
- **Status panel:** text still comes from `getDealStatus`. For the `wait` tone, body text starts with "Nothing for you to do." where it is empty today. Forms, checklist, `TermRounds` and `MoveReminder` stay inside it.
- **Key dates** (new card). A short vertical list with square markers:
  1. Today
  2. When the window opens, "England's window opens. The deal can complete from here." The country is `window_country` from the API. Without one, or when it isn't a country (a club's country can be "World"): "The transfer window opens. …"
  3. `deal.expires_at`, "38 days left. The deal collapses if it isn't complete by then."
  - The opening date is `window_opens_at` from `useDealRealWorld`, which is already the buying club's window. Don't use `/transfers/window/status` here: it answers for the viewer's own country. The `RealWorld` type in `dealStatus.ts` leaves the field out, so add it there.
  - If `window` is set but `window_opens_at` is null, show the server's sentence in place of row 2.
  - Leave out row 2 when `window` is null. Hide the card once the deal is completed or collapsed.
  - This card replaces `ExpiryLine` and the "Completes when the transfer window opens" strip on this page.
- **"Moved in real life":** when it doesn't affect the deal (`note`), one line of muted text under the terms. When it **holds** completion (`hold`), keep the full amber notice in the status panel.
- **Terms,** two cards:
  - "What Chelsea get" for the seller, "What you pay" for the buyer. Loan fee; "Fulham must then buy him for"; total; model value and range; the difference.
  - "Loan terms": starts, ends, who pays his wages in words ("Fulham pay all £52,000 a week", "Fulham pay £26,000 of £52,000 a week"), early recall. A permanent deal shows "Deal terms" with its instalments, add-ons and contract instead.
  - Keep every existing row and action, including the schedule, add-ons, medical, commission and personal terms. "Mark fee undisclosed" moves into the More menu.
- **Messages:** right column on PC, its own tab below 1024px. Keep "Who can see it" and its rules. Documents stays beside it.
- **Tabs:** PC: Terms, How this was agreed, Activity. Below 1024px: Terms, Messages, Documents, More, where More holds How this was agreed, Notes and Activity. Existing `?tab=` links must keep working.

**Two fixes to the figures.** Built 2026-12-25, ahead of the restyle (`modelReference` and `loanStartPassed` in `lib/offerTerms.ts`):

1. **Compare the full price.** Today `reference_price` is `agreed_fee`, so a £1.5M loan with a £9M obligation reads "−93% well below model".

   | Deal | Reference price |
   |---|---|
   | Permanent | the fee, as today |
   | Free transfer or pre-contract | none: there is no fee to compare |
   | Loan with an obligation to buy | loan fee + obligation |
   | Loan with a **conditional** obligation | loan fee + obligation, and say "if he's bought" |
   | Loan with an option, or neither | none: show the model value with no comparison |

   The offer page doesn't compare loans with the model, so it didn't need this.

2. **Loan start dates in the past.** When a loan hasn't completed and `loan_start` is before today, show "This date has passed" in `warning-text` under the start date. Display only. Until the restyle gives the start date its own row, it reads "The start date has passed" under the loan period. *The row arrived in step 9.*

### 8.3 My Club (`pages/club/MyClubPage.tsx`, `SquadTable`)

- **Remove the right-hand column.** The squad list takes the full width, which ends the cut-off Status column and Sell buttons at 1280px. Move Age profile, Contract cliff and Wage bill by position to the top of the Stats tab, with grey (`text-secondary`) bars. If no player has the data, say "Shows once contracts are added" instead of a row of zeros. Move "Member since" and the verification request into Edit profile. Finances is already in the menu.
- **Header:** crest, name, league and country, "Edit profile". Remove "Team", which is in the menu.
- **Missing contracts:** replace the amber strip with a `StatusCardShell`-style panel, blue top bar: "Add contracts for 24 players", "Until then, contract dates and wage room can't be relied on.", primary "Add contracts", to `/club/squad-check`. For missing dates or wages only: "Finish 3 contracts".
- **Figures:** Players (average age under it), Contracts ending in a year, Transfer budget left, Wage room a week. Where players are missing contracts, add "24 not known" in `warning-text`. Never let a 0 stand alone when the data is missing.
- Remove the Top form card and the density switch. Add a Sort control: contract end (default), form, model value, age, name. Remember it in `localStorage` with the same try/catch.
- **In play** comes first, as its own card: your-move players, then the rest. Text: "Brentford bid £18M", "3 bids, best £33.5M", "Tottenham deciding on £29M", "Personal terms with Chelsea", "Listed at £15M" with "Unlist", "Fulham in pre-contract talks" with "Sell" (he can still be sold until he agrees terms). Blue with a `TimeTag` when it's your move ("First ends in 1 day" for several bids), otherwise secondary text. These players are not repeated below, but each position's count includes them.
- **The rest,** by position. Columns: player and age, contract ends, wage, model value, your value, form, action. A missing contract is an "Add" link; a missing value is "Set". No dashes.
- Position headings show a plain count. Only when short: "1 of 2 needed" in `warning-text`.
- `SquadTable` is also used by `ClubDetailPage` and `WorldTeamDetailPage`. There: no In play card, no actions, and wages and club valuations stay private, exactly as now.

| | Squad row |
|---|---|
| PC | All columns, in at most 996px with no sideways scroll |
| Tablet | Drop wage |
| Phone | Name and age; "Model £18M, form 48"; a More button with Sell, Set your value, Add contract |

---

## 9. Everything else

Pages not mocked take the theme, the shared pieces and these rules. Don't redesign them.

- **✦ and purple** (23 files with `ai-text`, `ai-bg` or `ai-ring`): remove the mark and tokens, keep the wording. Any text **written or filled in by the AI** must still say so in words, for example "Suggested by TransferEx. Check it before you send." This matters more now the colour is gone.
- **Red text** used for "your move" becomes `accent` (`Badge` `move-your`, `YourTransfersCard`, `WaitingStrip`, `BoardPage`, `AgentPipelinePage` and others).
- **Transfers board:** lanes and stage bars neutral. `Direction`, `TimeTag`, square cards. No layout change.
- **Lite:** square corners and the colour roles only. No layout, text or size changes.
- **Marketing page, sign-in, emails:** the marketing page and sign-in take square corners from the theme; check them by eye. Emails are out of scope.
- **Admin:** theme only.

---

## 10. Accessibility

- Colour never carries meaning alone: every tag, step, price and score has words.
- 44 × 44px touch targets below 1024px. `TimeTag` is not a target.
- Focus rings stay, at 2px with a 2px offset. `clip-path` hides an outline, so never put it on something focusable.
- In forced-colours mode, tags and steps keep a 1px border so they don't disappear.
- 13px is still the smallest text.
- Status changes still move focus to the headline, as `StatusCardShell` does now.

---

## 11. Docs and guard tests

**`RULES.md`:** replace rule 11 (AI look) with D6 and the "say so in words" rule. Rewrite rule 12 with D2 and D3: blue also marks what is yours to act on, not only what you can tap. Rewrite rule 3: a row says whose move it is by its place ("Waiting on you", "In progress") and its words, not by a badge. Add to rule 7 that the offers table keeps three short columns on phones. Add D5.

**`TOKENS.md`:** replace the Radii table with 2.1 and 2.2; add 2.3; remove the direction and AI tokens; change "Danger raised" for the waiting card.

**`RESPONSIVE.md`:** tabs below 1024px, and where they are hidden.

**`SCREENS.md` and `README.md`** describe the red "Your move", the whose-move badges, ✦ and the old layouts. Update each page's part in that page's step.

**`designSystem.test.ts`:**

- add the pairs from 2.3 to `PAIRS`
- add a ratchet rule `round`, counting `rounded-full` and `rounded-[Npx]`, with an exempt list for the round shapes in 2.2
- add a rule that fails on `✦` anywhere in `src` outside tests
- once 2.4 is done, fail on `dir-(buy|sell|loan)` and `ai-(text|bg|ring)`

Also update the changelog and `SESSION_HANDOVER.md`.

---

## 12. Where the mocks differ from this spec

- They leave out the phone and tablet menu button, bell icon, avatar, compare and shortlist buttons, and the Dashboard's club band and banners. Keep all of these.
- They show initials. The app shows photos and crests when it has them.
- They show the light theme only. Dark must work too.
- The offer mock's tablet and phone tables are the target for `SellerOrderBook` only.
- The deal mock's phone tabs read "Terms, Messages, Offers, Activity". Use the tabs in 8.2, which keep Documents and Notes.

---

## 13. Build order

One commit per step. Each step leaves the app working and the tests passing. Pull requests: step 1 with this spec; steps 2 to 4 together; then a page, or two small ones, at a time.

1. **Figures:** the two fixes at the end of 8.2, with tests. *Built 2026-12-25.*
2. **Theme:** 2.1 to 2.3, the `rounded-full` sweep, `PAIRS`, the `round` rule. *Built 2026-12-25.*
3. **Shared pieces:** section 3, with tests for `timeTone`, `Direction`, form bands and step states. *Built 2026-12-25. "Your move" is already blue in the shared pieces; the rest of section 9 waits for step 11. Step labels start at 768px, not 640px (3.5).*
4. **Shell:** section 4. *Built 2026-12-25. The side menu never had a Deadline day item, so there was none to keep: the page is reached from its banner. The `--dir-*` tokens went here, since nothing used them.*
5. **Dashboard:** section 5, with `groupWaiting`. *Built 2026-12-25. What differs from the pictures or the text above:*
   - *Phones show what each transfer in progress is waiting for, on a third line; the picture leaves it out.*
   - *Two level top bids name no best, as well as a hidden or unknown one (`club_hidden`, new on the item).*
   - *Today's briefing and the scout report stay in For you, marked "Written by AI": they open from nowhere else.*
   - *"Need 1 FWD" and "Only 8% left" are amber, since red is kept for deadlines, errors and destructive actions.*
   - *The Transfers page counts the same rows as the menu. Its strip and cards show the first of the offers' deadlines since step 11.*
6. **Offer page:** section 6. *Built 2026-12-25. What differs from the pictures or the text above:*
   - *Two level top bids are "Joint best", and Accept stays the main button for both.*
   - *The selling club's entries also carry `your_move`, so a deadline that's the other club's to meet isn't coloured.*
   - *The table follows the width it's given, not the screen's: beside the rail at 1024px it has the phone's three columns.*
   - *Order below 1024px is as before: budget, then the Terms and Messages tabs. Terms, Offer history and the AI's advice, which the pictures leave out, stay.*
   - *A seller waiting on their own counter reads "If they accept".*
   - *Sending a message is an outlined button here and on the deal page, so the status card has the only solid one.*
7. **Browse players:** section 7. *Built 2026-12-25. What differs from the pictures or the text above:*
   - *A loan-only listing is tagged "For loan", not "For sale".*
   - *"Make an offer" is for a club that could make one. The player's own club, agents and player accounts read "Open to offers". Under it is the model's value, or "No model value".*
   - *Signed out, a listed player has his tag but no price: listings need a login. `GET /players/market` sends `asking_price` and `listed_for` to signed-in viewers, so "no price set" and "price not shown" can be told apart.*
   - *At 1024px there's room for two cards across, not three, beside the menu and the filters.*
   - *A phone no longer has the grid switch, since it has one layout. From 640px the switch stays, and the list view adds nationality, last fee and wage.*
   - *The result count, wage budget, filter chips and saved views, which the pictures leave out, stay.*
   - *On a touch screen of 1024px or more there's no hover, so Compare and Shortlist always show.*
8. **Player page:** 8.1. *Built 2026-12-25. What differs from the pictures or the text above:*
   - *Two columns start at 1280px. From 1024 to 1279px the page is one column, because the season table needs the width beside the menu.*
   - *The table lists every season and the career total, with competitions folding out; the picture shows one season. Its first column is headed "Season". The last five ratings and internationals stay under it.*
   - *"Back" goes to where you came from, so it isn't "Back to players".*
   - *With a panel, both of the page's main buttons are in it, and the header keeps More and Shortlist. Below 1024px they stay in the bar at the bottom.*
   - *Your own player with bids keeps "List for sale" or "View listing" beside "Compare offers". One bid says "Respond", or "View the offer" when it's their move.*
   - *When his club has countered, "Respond" is the solid button. While they're considering your offer there is no solid button, only "View your offer".*
   - *Only one panel shows. Talks that lose out to an offer or bids are said in a sentence under the header.*
   - *A loan-only listing says "You can take him on loan". A listing with no price has no gap to the model.*
   - *Viewers who can't bid (agents, players, signed out) get no "For sale" panel: "Listed" is the first line of On record. Signed out, it has no price.*
   - *The mark for your bid on the value range is gone: the offer page makes that comparison.*
   - *A game he wasn't rated in shows a dash, not 0.0.*
9. **Deal page:** 8.2. *Built 2026-12-25. What differs from the pictures or the text above:*
   - *The status panel and Key dates sit side by side from 1280px and stack below it.*
   - *"← Back" stays. Everyone but the selling club also sees who he's leaving: "Loan to Fulham from Chelsea". The buying club reads "then you must buy".*
   - *Only the buying club is told "You'll get an alert when they're ready", because only it gets one.*
   - *The gap to the model keeps one decimal: "Total is 48.8% under". A low-confidence model says so there.*
   - *Wage and contract, signing bonus, player consent, commission and medical are in a third card, "Player and agent", shown once there's something in it. They aren't under "Deal terms" because that card says its terms are fixed, and a proposed wage isn't.*
   - *An agreed amount is written in full when the short form would round it: £20,250,000, not £20.3M. The header stays short.*
   - *Buttons keep their labels ("Mark the agreement signed"). While a form is open in the panel, its button is the solid one.*
   - *From 768px "Step 3 of 6" isn't repeated above the labelled steps.*
   - *The country's name is left out when the window isn't one country's.*
   - *The loan-elsewhere sentence changed on the server, so its notification reads the same.*
10. **My Club:** 8.3. *Built 2026-12-25. What differs from the pictures or the text above:*
   - *When every player has a contract but some lack an end date or a wage, the panel reads "Finish 8 contracts".*
   - *Only an owner, Sporting Director or Finance can add contracts. Everyone else sees who can, with an outlined "See who", and "Not known" instead of "Add".*
   - *The figures read "8 not known" from the squad check, so an end date reported elsewhere but not in the club's contract counts as not known, and its row says "Add".*
   - *"In play" also covers enquiries, deals under way, offers the other club is deciding on, and listings, which keep "Unlist". Two or more bids name no best one when any is a loan.*
   - *A loan is written under the player's name. A player out on loan shows his own contract end; one borrowed shows when he goes back.*
   - *Wages show when the list is at least 896px wide, so a 1024px screen has the tablet's columns.*
   - *On phones the contract end joins the second line when it's within a year. "Sell", "Set your value" and "Add contract" are in "More".*
   - *The gap between your value and the model is in the value's tooltip. The density switch and the "Top form" card are gone.*
   - *"Contracts ending" and "Wages a week" on the Stats tab chart what's known once at least half the squad has it, and say how many don't.*
   - *"Edit profile" also holds "Member since" and the verification request.*
   - *Other clubs' and world teams' squads use the same list, without "In play", actions, wages or the club's own values. "Top form" stays there.*
   - *On another club's page the info card sits below the list until 1280px, so names fit.*
11. **Everything else:** section 9, then remove the tokens in 2.4. *Built 2026-12-26. What differs from the text above, or needed deciding:*
   - *The AI's panels read "written by AI" once there's an answer. "Who might want him" doesn't when the AI is off, because then the answer comes from rules.*
   - *The Transfers list on tablets has a wider Due column, so "First ends in 6 days" fits, and it's empty with no deadline instead of a dash. The stage wraps instead of being cut off.*
   - *One solid button also meant changes to squad check, Deadline day, Approvals, account settings, the player's own profile and Ask. In Lite: Answer offers (the first one), Buy (none, since every row is the same step), Ask (the newest answer's next step) and "Continue" on the home page.*
   - *The deadline-day banner is amber until the last 24 hours. "At risk" there is amber.*
   - *Also no longer red: contracts ending within 30 days, the staff badge, stats such as cards and goals conceded, knee and ankle injuries, live matches, withdrawn listings, weak shortlists and the AI's "Reject". Rejected, collapsed and over-budget states stay red.*
   - *Left as they are: the marketing page repeats its "Book a demo" button, and the switches in Admin → Users are blue when on.*
12. **Docs:** section 11, and captures. *Built 2026-12-26. `SCREENS.md` now describes the pages as built: the old Offer inbox and Deals lists, which no longer exist, are out, and Finance, Approvals, Deadline day, Lite and Ask are in. The captures aren't in the repo: it's public, and they show player photos and club crests.*

Steps 2 to 4 change every page at once. **Stop after step 4 for the owner's review**, then go on page by page.

---

## 14. Done when

*Checked 2026-12-26: 39 pages (26 as a club, 8 as an agent, 5 as a player) at all five widths, and at 1280 and 390px in dark. The rules about loans, talks, order and counts are covered by tests.*

**Layout check.** At the end of each page's step, capture the built page at 1280, 768 and 390px, put each beside its picture from `screens/`, and list every difference. Fix it, or give the reason. Include the pairs in the PR.

Run at 390, 768, 1024, 1280 and 1440px, light and dark, as a club, an agent and a player:

- [x] No rounded corners except the round shapes in 2.2. No ✦, no purple, no blue or amber direction pills.
- [x] No page has two solid blue buttons. *Except the marketing page and Admin. A dialog covering the page may have its own.*
- [x] Red appears only for under 24 hours, errors and destructive actions. *And for what was rejected, collapsed or went over budget.*
- [x] The earliest deadline is the first row on the Dashboard, whatever its kind: a 9-hour deal, then a 23-hour offer.
- [x] Three bids for one player are one row, and its tag says "First ends in …". The menu and tab counts agree; so do the Dashboard and app icon counts, including after a notification.
- [x] A group containing a loan shows no "best" bid.
- [x] A seller with a better bid elsewhere sees Counter as the main button; with the best bid, Accept.
- [x] The Garnacho loan (£1.5M + £9M obligation, model £20.5M) reads "49% under model", not 93%.
- [x] A loan with an option only shows no comparison.
- [x] The current deal step is blue on your move and dark grey otherwise.
- [x] Key dates shows the buying club's window to the seller and the agent too, including when the clubs are in different countries.
- [x] My Club's squad list has no sideways scroll and nothing cut off at 1024px and 1280px.
- [x] A player in pre-contract talks can still be listed by his club, and a third club sees no sign of the talks.
- [x] On another club's page, no wages or club valuations appear, including in the page's HTML.
- [x] Bottom tabs are missing on offer, deal and player pages, and the player page's action bar sits at the bottom edge above the phone's home indicator.
- [x] Anything the AI wrote says so in words.
- [x] `tsc -b`, `vitest`, lint and `scripts/browser-test.sh` pass. Update `e2e/tests/transfer.spec.ts` only for labels this spec changes.
- [x] No sideways page scroll at 390px on any page.

---

## 15. Not in this work

These need a product decision first. Don't build them.

- **Changing a loan's start date after agreement.** Today the only way is to collapse the deal. Options: start the loan on the day it completes, or let both clubs agree a new date.
- Removing the `/sales` pages. They only leave the menu here.
- New pages, new fonts, or a new logo.

---

## 16. Corrections after checking the code

Checked 2026-12-25. The changes are made in the sections above; this is the list of what differs from the design handoff.

| # | The handoff | Now |
|---|---|---|
| 1 | Sorted waiting items by deadline, but deals carry none | Deals send theirs (5.1) |
| 2 | "Time left" in the offers table | Needs a new API field (6) |
| 3 | "England's window opens" | Needs the country from the API, with wording for when there isn't one (8.2) |
| 4 | Showed the earliest deadline beside the best offer, so Tottenham's £33.5M seemed to end in 1 day when it had 4 | "First ends in 1 day" (3.1) |
| 5 | Asked every count to agree, while leaving notifications and approvals out | Two defined counts (5.1) |
| 6 | Written before pre-contract talks stopped blocking a sale (PR #141) | States added (8.1, 8.3) |
| 7 | `accent-active` and `text-muted` on blue backgrounds, below 4.5:1 | `selected-text` and `text-secondary` (2.3) |
| 8 | Used the offer's rank from `viewer.standing`, which has none | Add it (6) |
| 9 | "Contracts ending: None" with 24 contracts missing | "Not known" (5.2) |
| 10 | "5 players" for a list that also holds approvals | "5 to do" (5.2) |
| 11 | No order when several player panels apply | Your move first (8.1) |
| 12 | Left design rules 3 and 7 and `SCREENS.md` out of the docs to change | Added (11) |

In the pictures, `dashboard-*`, `club-*` and `player-state-own-with-bids` still show points 4, 9 and 10 the old way. Garnacho's model value also differs between pictures (£11.9M and £20.5M): it's sample data.
