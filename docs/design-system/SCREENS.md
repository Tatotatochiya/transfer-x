---
title: "Screen Specifications"
last_updated: 2026-12-27
status: Active
owner: "TODO — assign a Design Owner"
---

# Screen specifications

Layout and component detail per screen. Values not stated here are in `TOKENS.md`; responsive
behaviour not stated here is in `RESPONSIVE.md`.

Copy given in quotes is the exact wording to use. Every page here is described as built after the
[app refresh](../feature_spec/app-refresh/README.md) (December 2026). Type sizes are roles and
colours are tokens, both from `TOKENS.md`. A page that isn't listed follows the
[archetypes](#archetypes-for-the-remaining-pages) at the end.

---

## Shell (every screen)

**Desktop sidebar** — 232px, white, a 1px `border` line on its right, sticky full height.

- Logo row: 52px tall, bottom border.
- Groups are 12px apart, each under a Caption (13px) muted heading in sentence case.
- Item: words only, no icon. 32px tall on desktop, 48px in the drawer. Active: `accent-bg`,
  `selected-text`, 600, and a 3px `accent` bar down its left edge.
- Count of what's waiting on you: a blue square, `on-accent` on `accent`. Nothing at zero.
  On Messages the count is conversations with something new, in grey: news, not something to act on.
- Footer: the account button (crest, club name, role) and its menu.

**Desktop top bar** — 56px: "Sell a player" (clubs that can trade), "Alerts 13", search.

**Below 1024px** — a top bar, a drawer with the same menu, and five tabs for club members. See
[RESPONSIVE.md](./RESPONSIVE.md#navigation).

**Page container** — max-width 1280px, centred, padding `28px 32px 64px`.

**Page header** — title 24px/700 `-0.01em`; subtitle 13px muted, 3px below. Any header action
sits right, baseline-aligned.

---

## Shared pieces

From the [app refresh](../feature_spec/app-refresh/README.md#3-shared-pieces). Use these rather than drawing your own.

| Piece | Where | What it shows |
|---|---|---|
| Time left | `components/ui/TimeTag` | "23h left" in the logo's pointed tag: red under 24 hours, amber for 1 or 2 days, grey from 3. Only on what's waiting on this viewer (`yours`); otherwise the same words in muted text. `Tag` is the same shape with fixed text |
| Which way | `components/transfer/Direction` | "Buying from Leeds", "Selling to Brentford", "Loan to Fulham", after an arrow |
| What happens next | `components/transfer/StatusCardShell` | The offer and deal pages' one panel, with a 3px bar along the top in its tone |
| Deal steps | `components/deals/DealProgress` | A row of arrows: green with ✓ for done, blue for your move now, dark grey for someone else's, light grey to come. Labels from 768px; below that, "Step 3 of 6: Personal terms, your move" above the row |
| Form | `components/players/FormBadge`, `lib/form` | "Form 83": green from 65, plain from 40, amber under it, "None yet" with no score. Never red |
| Against the model | `components/players/FairValueBadge`, `lib/modelGap` | "5.7% over model": green or amber from 2%, from the viewer's side. Range, confidence and date are in the breakdown |
| Selected chip or segment | `components/ui/selected` | `accent-bg`, an `accent` ring, `selected-text` |
| Tabs | `components/ui/Tabs` | Text with a 3px line under the active one; counts are plain text |

## Messages

Route: `/messages`, and `/messages/{enquiry|offer|deal|question}/{id}` for an open one. For clubs, agents and players; in Lite it shows in Lite's frame, from the account menu.

- **A row a conversation**, newest first: photo and name with the time ("14:32" today, "12 Dec" before), "Buying from Leeds", the last message on one line ("You: …" when it's yours; the other club isn't named twice), "2 new" on grey, then where the transfer is ("Offer open", "Paperwork") and who could read the message when that isn't both clubs.
- An agent or player sees both clubs ("Leeds to Liverpool") in place of Buying or Selling. A question between colleagues says "You and Sam", with the player's name if it's about one, otherwise Sam's.
- A search box, and All · Unread · Buying · Selling, with Team once there's a question. Agents and players have only All and Unread. The open conversation stays listed under Unread.
- **From 1024px** the list (380px) sits beside the open conversation; nothing is opened for you, because opening marks it read. **Below that** the conversation takes the page, with "← All messages" and no tabs.
- The open one links to the player, the club (never a hidden one) and "Open the offer →". The conversation itself is the same panel as on the offer, enquiry and deal pages: your club's messages on the right with the colleague's name, the other club's on the left. A note within the club has only your own on the right.
- It doesn't say whose move it is: that's Transfers' job.

## Transfers board

Route: `/board` ([product ADR 0008](../product/decisions/0008-transfers-board-one-way-to-buy-lite-decides.md), [spec](../feature_spec/transfers-board-mobile/README.md)).
- **Below 1280px, a list grouped by whose move it is:** "Waiting on you" (a blue bar along the top, soonest deadline first), "In progress · nothing for you yet" (furthest stage first), "Listed, no offers yet", "Completed". Each row links to the transfer's page and shows the player, "Buying from / Selling to {club}", the fee, the time left, five small arrow steps with the stage name and what's happening, and the chased / stalled badges. Stage chips ("All N", then each stage in use) filter it, kept in `?stage=`. Phones: title with search and ⋯ (New listing, History) icons, the counts, a full-width Both / Buying / Selling switch. Tablets lay each row in columns under a Player · Stage · Fee · Due header.
- **From 1280px, the board:** a lane per side with the stage columns; a column empty in every lane shown collapses to a 52px strip; a "Waiting on you" strip above the lanes opens each card's pop-up; the search box sits on the title line.

## Dashboard

Route: `/dashboard`. The club's front door, simplified on 7 December 2026 to answer three questions: what needs me, where do my transfers stand, how is the club ([spec](../feature_spec/club-dashboard/simplified.md)) and restyled on 25 December ([app refresh, section 5](../feature_spec/app-refresh/README.md#5-dashboard-pagesdashboard-componentsdashboard)). In order on every device:

1. **Header** (`ClubBand`):
   - the crest, and the club's name as the page `h1`;
   - league and season, with the city from 1280px;
   - the window line ("Winter window closes in 12 days"), only when windows are enforced.

   In the club's colours it's the band (see [TOKENS.md, Club colours](./TOKENS.md#club-colours)). With none set, there's no box: the crest and text sit on the page. There's no greeting, no waiting pill and no "Add club colours" (that's a setup step).
2. **Banners:** the transfer window and deadline-day banners, when they show.
3. **Waiting on you** (`WaitingCard`, also on the agent's dashboard): its own white card with a 3px blue bar along the top and "5 to do" beside the title.
   - One row per player: several offers for one of the club's own players become "3 offers to compare, best from Tottenham", with the highest amount, "First ends in 1 day" and a Compare button (`groupWaiting`). No best is named, and no amount shown, when one is a loan; no best is named when the top bidder is hidden or level with another.
   - Earliest deadline first, whatever its kind; then the server's order. Under 24 hours, the row is tinted (`row-urgent-bg`).
   - Each row has one button (Review, Respond, Compare, Open or Reply); only the first is solid. Five show, then "Show all 8".
   - Nothing waiting: "Nothing needs you right now.", with no blue bar.
   - **The counts agree:** the menu, the bottom tabs and the Transfers page count these rows without approvals; this card and the app icon count them with approvals. The server's rule is `rows_waiting` (`app/dashboard/service.py`).
   - **A member's own requests** waiting on an approver: a muted line below, not counted.
4. **In progress, nothing for you to do** (`ClubTransfers`): no card, ruled rows on the page background in secondary text. The board's other open transfers, furthest stage first, with what each waits for. Four show (three on a phone), then "All transfers (2 more in progress)".
5. **At a glance** (`AtAGlance`): four plain figures, each a link: transfer budget free, wage room a week, squad, contracts ending. A problem is the line under its label, in amber (under 10% left, a position short, an unlisted contract within 60 days). With no end date for most of the squad, contracts say "Not known" and "24 contracts missing", never "None".
6. **For you** (`ForYouCard`), with "Shortlists": shortlisted players now listed; and, marked "Written by AI", today's briefing and the scout report, each in a sheet. The scout report: key figures, a sentence or two, what to strengthen, then each position and the contracts ending. Hidden with no hits and no AI.
7. **Setup line** (`SetupLine`), above the transfers while setup is unfinished. It opens the checklist in a sheet.

Layout by width is in [RESPONSIVE.md](./RESPONSIVE.md#club-dashboard).

## Finance

Route: `/club/finance`. "Finance", then:

1. **Two budget cards**, side by side when each has 300px: "Transfer budget" and "Wages a week". Each has what's left as the page's Display figure, "left of £230M" under it (wages add "£9.8B a year"), a 10px bar in ink (see [TOKENS.md](./TOKENS.md#progress-and-comparison-bars)) and its legend: Spent (transfers only), Committed, Reserved. A wage budget that looks wrong has an amber note.
2. **Approval threshold**, for whoever manages the team: what it does, the amount or "Off", then "Change" (or "Set threshold") outlined and "Turn off" as text. Changing it is a form in place.
3. **"Where the money is committed"**: Commitment · Status · Amount · Releases when. "Releases when" is the point of the table, so phones keep it.

## Approvals

Route: `/club/approvals`. "Approvals", what the page is for, the threshold (for whoever manages the team), then Pending / All.

- **Waiting on your decision (2)**: a white card with a 3px blue bar along the top. Each row has the player, the request in words, who asked, how long ago and when it expires, then "Amount" and "Budget after" (or "Over budget by" in red). Approve is solid on the first row only; Reject is outlined in red and asks for an optional reason in place.
- **Someone who can't decide** sees their own requests as cards, marked "Pending", with Cancel.
- **Decided** (under All): Request · Requested by · Amount · Outcome · Decided.
- A push for one approval opens the Lite decision sheet on a phone, and highlights the row on anything wider.

## Deadline day

Route: `/deadline`, reached from its banner in the last 72 hours of a window. The same page in Lite's sizes for someone in Lite mode.

- The time left is the largest thing on the right: plain, then amber inside three days, then red under 24 hours. The banner is amber, and red under 24 hours.
- "7 open · 5 waiting on you · 2 at risk". "At risk" is amber, with a sentence saying it's a rough guide.
- One row per transfer: player, which way, amount, the stage and next step, whose move, "At risk · 3 steps left". The club's own rows have a blue ring. "Do it now" is solid on the first of them; the rest are outlined.

---

## Squad (My Club)

Route: `/club`. Rebuilt in the app refresh, step 10 ([spec 8.3](../feature_spec/app-refresh/README.md)).
One column, in this order:

1. **Header:** 60px crest, name, "Premier League, England", "Edit profile" outlined on the right.
2. **Contracts to add** (`MissingContractsPanel`): the page's one solid button, for someone who can add them. Grey with "See who" for everyone else. Gone when none are missing, and while the profile is being edited.
3. **Figures** (`SquadFigures`): Players · Contracts ending in a year · Transfer budget left · Wage room a week. What isn't known is under the figure in `warning-text`. Two by two on phones.
4. **Tabs:** Squad · Stats · Listings {n} · Fixtures.

**Squad tab** (`SquadTable`): chips All · In play · Contract risk, and "Sort: Contract end".

- **In play** comes first: your move in `accent` with a `TimeTag`, soonest first, then the rest in `text-secondary`.
- **The rest of the squad** by position. The heading has the count, or "1 of 2 needed" in `warning-text` when short. Players in play are counted, not repeated.
- Columns: player and age · contract ends · wage (list at least 896px wide) · model value · your value · form · Sell. Rows are 47px. Missing data is a word ("None yet", "Not known", "Add"), never a dash.
- A contract ending within a year is `warning-text`, never red.
- Phones: name and age, then "Model £18M, form 48", with the actions behind "More".

**Stats tab** (`SquadCharts`): ages, contracts ending and wages by position, as grey bars.

---

## Browse players

Route: `/players/market`. Spec: [`browse-players-focus`](../feature_spec/browse-players-focus/README.md). Players come first: four short rows above the results on every size.

1. **Title and budget:** "Browse players" (22px, 24px from 1024px), "{n} players" in muted text, and a club's budget on the right: "£232.5M to spend · £49.9M a week in wages". A phone keeps only "to spend" on this line; the count and the wages go under the chips.
2. **One search box** (`MarketSearch`, `role="search"`): by name, debounced 300ms. "Describe", a text button inside it, switches to the AI search, whose results ("How the AI read it", why each matched, "Back to all players") replace the list.
3. **Toolbar** below 1024px, sticky under the top bar: Filters n · Sort: {label}. From 640px the search box and the grid/list switch join it. From 1024px only Sort, beside the search box.
4. **Active filters as chips** ("Remove filter …" buttons, then "Clear"): one sideways-scrolling row below 1024px, wrapping above.

**Sort** is one menu, all on the server: Name (A–Z) · Best value · Form · Cheapest · Youngest.

**Filters:** Division, Position, then Availability ("On TransferEx" and "For sale" chips), then the rest. Below 1024px a `Sheet` (full height on phones, 560px dialog on tablets) holding saved views, the filters and "Club…". It edits a draft with a live "Show {n} players" count; closing with changes asks first. From 1024px a 230px sticky rail: saved views, filters, Club, the view switch.

**A player** (`PlayerCard`, one component for the card and the ruled row; `lib/playerRow.ts` and `listPrice` decide what it says):

- Top: 36px photo, name on one line (its title has the whole name), position in muted text, then "Chelsea, 21". "Free agent" stands in for the club.
- Bottom left, 17px semibold: "£31M asking", "£44M model", "Make an offer" when he's listed without a price ("Open to offers" to anyone who can't make one), or "Free". Under it, muted unless it's a gap: "161% over model" (`modelGap`, the buyer's side), "No model value", "Low confidence".
- Bottom right: "Form 83", under a `For sale` or `For loan` tag when he's listed.
- The whole card opens him, through his name's link stretched over it. Compare and Shortlist sit above that link in the top right corner: on hover and keyboard focus with a mouse from 1024px, always shown otherwise, 44px below 1024px.

**Layouts:** cards by width, two across on a tablet and at 1024px, three from 1280px. A phone has one ruled list of the same content and no view switch. From 640px the list view is `PlayerListRow`: the same, in columns, plus nationality, last fee, wage and an outlined "Make offer". Between 1024 and 1179px it uses the ruled row, since the rail leaves too little width.

"Picks for your squad gaps" (clubs only) is a plain link: a row after the 5th player or the first card row, opening the recommendations in a sheet; from 1024px it ends the chip row and expands them in place, marked "Written by AI". Below 1024px "Show {n} more" and "Showing {n} of {total}"; from 1024px pagination.

**Compare tray**: fixed to the bottom, unchanged; the page leaves room for it.

---

## Listing

Route: `/sales/:id`. Auctions are retired ([product ADR 0011](../product/decisions/0011-auctions-retired.md)); an old one shows on its own, as history.

- **Left:** the player, the kind of listing, the figures (offers close in, your reserve, asking price), any conditions, then what this viewer can do. A buyer has one solid button, "Make Offer" or "Make a loan offer". The seller has what bidders see (saved as it's changed) and "Withdraw listing", outlined in red.
- **Right, from 1024px:** the offers. The seller gets "All offers for him" (`SellerOrderBook`, as on the offer page). A buyer gets "Competition" (`BuyerOrderBook`): only what the seller shares, with the same words whether or not there are rivals when nothing is shared.
- **640 to 1023px:** the offers go below. **Phones:** two tabs, Detail and Order book.

---

## Offer detail

Route: `/offers/:id`.

Answer first ([spec](../feature_spec/offer-room-focus/README.md)), with the deal room's shared
header, status card and More menu (`components/transfer/`). Order on every device: header →
status card → "Where it stands" → sections.

**Header** — "← Back", the player as the h1, and which way he goes: "Selling to Newcastle" (a masked
buyer is plain text with an "Anonymous" badge; someone at neither club sees `{seller} → {buyer}`).
The amount and
"{Permanent | Loan} · {payment}" on the right. More menu: View the listing, Ask TransferX,
Withdraw offer… (buyer).

**Status card** — "Your move · reply by Tue 29 Dec, 23:00", with the time left as a tag at the top right, the latest move as the
headline ("Meridian FC countered at £4,200,000"), the gap to the seller's own valuation (seller
only), and up to four changed terms as `was → now` rows (the middle column from 1024px). Buttons:
Accept {fee}, then Counter; "Reject this offer" is a text button under them. **For a seller with a
higher open bid from another club, Counter comes first and is the solid one** ("Tottenham have
offered £5.5M more"). Not for a loan, or when they pressed Accept on the notification. The page
waits for the bids before it draws, so the two buttons never swap places.
The deadline shows once: here on your move, otherwise as "Offer expires …" under the header. Waiting: "Waiting on {club} · 2 days", with Raise your offer for the buyer or
Message {club} for the seller. Worked out by `components/offers/offerStatus.ts`.

**Counter** — below 1024px a `Sheet` (full height on phones, 560px centred on tablets) with Send
counter pinned in its footer; from 1024px the status card becomes the form with a "What {club}
will see" panel. The fee leads, with one-tap amounts (Suggested, Your valuation, Your last ask);
payment, add-ons and sell-on sit behind a disclosure. Raise your offer uses the same containers.

**Where it stands** — from the second round: a track of their first and latest fee, the seller's
valuation and your latest figure, with the gap shaded, and every round (a disclosure on phones,
the Offer history tab from 1024px).

**Sections.**
- **The ranking heads the Terms tab, the one that's open.** It's a card headed "Ranking · 2nd of 4" (or "Leading") for the buyer when the seller shares rankings, "Other offers" otherwise, above the terms. For the seller it's **All offers for him** (`SellerOrderBook`, also on the listing's page): a table of Club, Offer, Against model and Time left, best first. "Best" ("Joint best" when level) and "This offer" are words beside the club; the open offer's row is `accent-bg`; other rows open their offer. Loans come last, say "loan fee", and are never compared or ranked. Amounts are short unless that would hide a difference between two bids. In a space under 512px, "Time left" moves under the club's name. Only a deadline that's the seller's to meet is coloured. It changed on 28 November 2026; before then it sat behind Messages in the rail.
- **Budget** (`BudgetImpactCard`): "If you accept", "If they accept" (a seller whose counter is out) or "If you pay this" (a buyer). Budget now, budget after with the change under it, and "Approval needed". With a counter to compare, a switch between the two.
- **Below 1024px:** the budget, then a segmented control with Terms and Messages.
- **From 1024px:** Terms and Offer history tabs, plus a 340px sticky rail with the budget and messages.
- **Status card:** a waiting buyer's status card also says it ("You're 2nd of 4 offers.").
- **`?tab=`** names the section. `?tab=bids` (old links, and the competition notification) opens Terms at the ranking.
- **Non-parties** see the terms and the read-only thread only.

## Deal room

Route: `/deals/:id`. Reference: same file, "Contract negotiation".

Answer first ([spec](../feature_spec/deal-room-focus/README.md), restyled by
[app refresh 8.2](../feature_spec/app-refresh/README.md)). In this order on every device:
header → steps → status panel and key dates → sections.

**Header** — "← Back" with More (a text link) at the right. The player as the page's only h1
beside a 60px photo (hidden on phones), "**Loan to Fulham** from Chelsea, then they must buy" or
"**To Fulham** from Chelsea, permanent", then position and agent. The selling club isn't told its
own name. The fee is on the right with "fee" or "loan fee" under it. More holds Ask TransferEx,
the undisclosed-fee switch, asking to cancel, and Collapse deal.

**Steps** — the shared arrows (`DealProgress`): labelled from 768px; on phones "Step 3 of 6:
Personal terms" above them and "Show all stages" below.

**Status panel** — the one place that says what happens next (`StatusCardShell`): "Your move",
"Waiting on {club}", "Completed"… with the time left or idle days, a headline, one or two plain
sentences and the buttons (full width on phones). Its top bar is blue for your move, dark grey
when waiting, amber on hold, green when done, red when collapsed. A wait with nothing else to say
reads "Nothing for you to do." At Paperwork the checklist sits inside it (behind "Show the 4
paperwork steps" on phones). A real-life move that holds completion is an amber strip at its
foot. Worked out by `components/deals/dealStatus.ts`.

**Key dates** (`DealKeyDates`) — beside the panel from 1280px, under it below: today, when the
buying club's window opens, and when the deal collapses. The time left is only coloured when it's
the viewer's move. Hidden once the deal is over, or when it has no dates.

**Sections** — from 1024px, tabs (Terms · How this was agreed · Activity) with a 320px sticky
rail (336px from 1280px) for Messages · Documents. Below 1024px, tabs (Terms · Messages ·
Documents · More), where More holds "How this was agreed" and Activity as disclosure rows.
On phones the Messages tab leaves out the steps, panel and dates, and keeps one line for the step.
`?tab=` names the section on every device; the old `overview` opens Terms.

**Terms** (`DealTermsCard`) — two white cards, side by side when there's room. "What Chelsea get"
(the seller), "What you pay" (the buyer) or "What Fulham pay" (anyone else): the fee, the purchase
after a loan, a total under a thick rule when he must be bought, then the model's value, range
and the gap. "Loan terms" (starts, ends, who pays his wages in pounds, early recall) or "Deal
terms" (payment, sell-on, add-ons; the schedule and add-ons open in place). "Player and agent"
appears once there's a wage, bonus, commission, consent or medical. A loan elsewhere in real life
that doesn't affect the deal is one muted line under the cards.

**What changed** (`TermsDiffSpine`), under "How this was agreed", when the terms have more than one
version: only the terms that changed, with the old value struck through on a faint tint
(`--diff-changed-bg`), and how many didn't.

**Messages** (`ConversationPanel`) — one thread for the transfer. Posting to the wrong people is a real
commercial risk, so nothing is picked for you: Send stays off until "Who can read it" is chosen, and
its label then says who gets it. A message not everyone can read says who can. Your own are on
`accent-bg`, others on `surface-inset`, and ones only your club can read are amber. Send is outlined.
Agents and players have the same panel with their own choices of who reads it, and no AI drafts.

---

## Player profile

Route: `/players/market/:id`. Specs: [`player-actions`](../feature_spec/player-actions/README.md) and [app refresh 8.1](../feature_spec/app-refresh/README.md).

**Header** (`PlayerHeader`): "← Back", photo, the name as the only h1, "**Forward**, Manchester City, 25" ("your player" or "free agent" in place of the club), then nationality, height and weight, then the loan line. More and Shortlist sit on the right.

**Status panel** (`PlayerStatusPanel`, on `StatusCardShell`), at most one, the first that applies (`lib/playerSituation`):

1. bids for your player: "3 clubs have bid for him", the best one and its gap to the model, "First ends in 6 days"
2. your open offer: "Chelsea want £36M" or "Chelsea are considering your £80M offer"
3. talks, yours or theirs
4. his listing, for a club that could make an offer: "Chelsea are asking £16M"

**One blue button**, chosen by his situation: Make an offer · Respond (their counter, or the one bid) · Compare offers (several bids) · Sign him (free agent) · List for sale / View listing (his own club) · View the deal · Sign in to make an offer. While the other club is considering your offer there is none, only an outlined "View your offer". A secondary beside it: Ask his club · Offer a pre-contract · List for sale. Everything else is in More, with "Pay the release clause (£X)…" last, in red, after a divider.

With a panel, both buttons are in it from 1024px; without one they're in the header. **Below 1024px** they're pinned in a bottom bar (48px buttons, safe-area padding), and Shortlist and More are links in the back row.

**Blocked actions are a sentence**, never a disabled button: no role to trade, a club off TransferEx, a deal in progress, on loan to you, a free agent's terms, a contract ending within six months.

**Facts** (`FactsStrip`): one card with the model's value and range, "If you paid that" (what's left of your budget; "Your value", edited in place, on your own player), contract with time left, and form. Anything the viewer can't see is left out or says "Sign in to see it".

**Tabs:** Overview, Career, Injuries. Overview is "Season stats" (`SeasonLedger`), a real table with Output, Passing and Defending. Phones show four columns, and "All columns" opens the rest in a `Sheet`.

**Right column from 1280px**, below the table on anything narrower: "Can we sign him?" (`FeasibilityCard`: the band, three reasons, "All reasons", then up to two lines headed "At Leeds") and Squad fit, or Offers, or Representation, then On record (`OnRecordCard`). A missing value is said in words ("None known", "Not public").

---

## Club page

Header, then Squad, Stats, Listings and Fixtures tabs, with Club info beside them from 1280px. For clubs' own staff the Squad tab starts with **"At a glance"** (`ClubFactsPanel`): up to five facts, one line each. "Show" opens the players behind a line, one line at a time. A fact with nothing to say is left out, and so is the section.

---

## Marketing page

`/` for signed-out visitors and `/welcome` for anyone ([spec](../feature_spec/marketing-page/README.md)). TransferEx's name and logo, the portal's theme. Static: no data fetching.

- **Sections, in order:** sticky header · hero with the product previews, then the five values · Built like an exchange · Platform (12 features) · How it works (5 steps) · the deal room and Ask TransferEx spotlights · Who it's for · Vision · FAQ · Book a demo (the form) · footer. Bands alternate white and `page` grey.
- **Laptop (≥ 1024):** two columns for the hero, exchange, spotlights and demo; features four across; nav links in the header.
- **Tablet (640–1023):** one column with art under text; features two across; a menu button in place of the nav.
- **Phone (< 640):** one column, full-width buttons, features as rows with the icon beside the text, values two across.
- **The form** (Book a demo / Get in touch) is a `SegmentedControl` over `Input`, `Select` and `Textarea`; errors under each field; a focused thanks panel on success.
- **`/privacy`** reuses the header and footer with section links pointing back to `/welcome`.

---

## Lite

Routes: `/lite` and below. For someone who only answers and buys ([spec](../feature_spec/lite-mode/README.md)). It has its own type scale, one step up ([TOKENS.md](./TOKENS.md#typography)), 52px buttons, and "Switch to full app" in the header. The refresh changed its corners and colours, not its layout.

- **Home:** big tiles. "Buy a player" is the solid one. "Answer offers" gets a blue ring and a blue count when something waits; the rest are white. The briefing headline ends "(written by AI)". Carrying on with something unfinished is outlined.
- **Answer offers:** the first row's Open is solid, the rest outlined. The time left is red under 24 hours, amber for 1 or 2 days.
- **Buy:** every row offers the same step, so no button is solid.
- **Ask:** the newest answer's next step is the solid button; with none, it's Ask.

## Ask TransferEx

Route: `/ask`. A conversation: the question, then the answer in words, tables and charts with where the numbers came from. A line under the box says an AI model writes the answers. When the newest answer proposes something to do, that button is solid; otherwise Ask is.

---

## Archetypes for the remaining pages

**Admin table** — page header, optional filter chips, one `ResponsiveTable`. No tiers, no rails.
Admin takes the theme only, so its switches are blue when on.

**List and filter** — a chip row (`components/ui/selected`), then either cards, when a row needs more
than five fields, or a table.

**Form** — single column, 20px between fields. `Input`, `Select` and `Textarea` draw the label above
the field (Small, 600), the 1px `input-border`, the focus ring and the error under the field in
`danger-text-alt`. Main action first. At least 44px tall below 1024px.

**Settings** (`/account`) — sections of heading, one line of help and a card. "Set up", "Save" and
"Update password" are all outlined, because no one of them is what the page is for.

**Sign-in and the other signed-out forms** — centred, at most 400px wide, on `page`: the logo and
the title above a white card with 32px of padding and one full-width solid button.
