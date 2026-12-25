---
title: "Screen Specifications"
last_updated: 2026-12-12
status: Active
owner: "TODO — assign a Design Owner"
---

# Screen specifications

Layout and component detail per screen. Values not stated here are in `TOKENS.md`; responsive
behaviour not stated here is in `RESPONSIVE.md`.

Copy given in quotes is the exact wording to use. These are the screens as designed in the August 2026 redesign; later changes (the board replacing the classic list pages, the compact sidebar and squad table) are in their own specs under `feature_spec/`.

> **Type sizes in this file are historical.** Every size is now a role from
> [`TOKENS.md`](./TOKENS.md) "Typography": 11–13px → Caption (13), 14px secondary lines and
> cells → Small, 14–16px reading text, rows and buttons → Body (15), 17–18px headings → Section,
> 19–20px → Headline, page titles → Title, hero figures → Display. Uppercase labels are
> sentence-case Captions; column headers and status overlines are `eyebrow`. Colours named
> here for positions, chart series and Buying/Selling markers are now neutral (TOKENS.md
> "Colour roles").


---

## Shell (every screen)

**Desktop sidebar** — 232px, white, `1px solid #e4e7ec` right border, sticky full height.

- Logo row: 52px tall, bottom border.
- Groups are 12px apart, each under a Caption (13px) muted heading in sentence case.
- Item: words only, no icon. 32px tall on desktop, 48px in the drawer. Active: `accent-bg`,
  `selected-text`, 600, and a 3px `accent` bar down its left edge.
- Count of what's waiting on you: a blue square, `on-accent` on `accent`. Nothing at zero.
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
6. **For you** (`ForYouCard`), with "Shortlists": shortlisted players now listed; and, marked "Written by AI", today's briefing and the scout report, each in a sheet. Hidden with no hits and no AI.
7. **Setup line** (`SetupLine`), above the transfers while setup is unfinished. It opens the checklist in a sheet.

Layout by width is in [RESPONSIVE.md](./RESPONSIVE.md#club-dashboard).

## Offer inbox

Route: `/offers`.

Filter chips above everything: All · Your move · Their move · Accepted · Rejected.
Active chip `#14171f` background, white text. Inactive white, `#475467`, `1px solid #d0d5dd`.
Radius 8, `7px 14px`, 13px/600, 8px gap.

### Tier 1 — "Your move"

Same band treatment as the dashboard, heading `"Your move — {count}"`.

Row, `16px 20px`:
- Identity (`flex: 1 1 260px`): name 16px/700 with position 11px/700 in its position colour
  beside it; description 13px `#475467`.
- Their offer (`flex: 0 1 120px`): 11px label, 17px/700 value.
- Your valuation (`flex: 0 1 120px`): 11px label, 17px/700, red when their offer is below it.
- Deadline (`flex: 0 1 110px`): 11px label, 14px/700 coloured.
- Actions: "Counter" primary, "Accept" secondary.

Below, separated by a `#f5f6f7` rule at 12px: the negotiation history inline, as a 22px-gap flex
row of up to three entries — 11px muted timestamp above 13px text with the amount in `<strong>`.

### Everything else

Table card, header `"Everything else"` with right caption `"Waiting on the other club, or
closed"`. Columns: Player · Club · Fee (right) · State · Last activity (right).
State uses whose-move colours; terminal states use `#9b1e22` (rejected) and `#00601c` (accepted).

Mobile card priority: Player + Fee · Club · State + timestamp.

---

## Deals

Route: `/deals`. Reference: same file, "Deals".

Chips: All · In progress · Pending completion · Completed · Collapsed.

Deal card: white, radius 12, ring — `#f7ccc7` when it is your move, `#e4e7ec` otherwise.
Padding `16px 20px`, 12px between cards.

Top row (16px gap, wrapping): identity `flex: 1 1 240px` (name 16px/700, route 13px `#475467`) ·
Agreed fee `flex: 0 1 120px` (11px label, 17px/700) · Whose move `flex: 0 1 150px` (11px label
`"Whose move"`, 14px/700 coloured, with the reason — `"You — signature"`, `"Agent — 4 days
idle"`) · action button (primary when yours, secondary otherwise).

Stage tracker below, 14px down: `DealProgress` ([shared pieces](#shared-pieces)).

Below: "Closed this window" table, `#fbfbfc`. Columns: Player · Route · Fee (right) · Outcome ·
Date (right).

---

## Finance

Route: `/finance`. Reference: same file, "Finance".

**Budget cards** — `repeat(auto-fit, minmax(300px, 1fr))`, 16px gap. Two cards: "Transfer budget",
"Wage budget (weekly)". Padding `20px 22px`.
Title 13px/600 `#475467` · remaining 34px/700 · `"remaining of {total}"` 13px muted ·
10px four-segment bar (spent `#475467`, committed `#407ede`, reserved `#d29923`, free = track) ·
rule · four legend rows, each a 9px radius-2 swatch + 13px label left, 14px/600 value right.

**Approval threshold card** — description left (14px/1.6 `#475467`, max 560px), threshold right:
11px label, 30px/700 value, then "Change" and "Turn off" secondary buttons.
Copy: `"A manager's bid, offer or acceptance at or above this amount waits for sign-off from you
or a sporting director instead of executing."`

**Commitments table** — header `"Where the money is committed"`, right caption
`"£{x} across {n} commitments"`. Columns: Commitment · Type · Amount (right) · Releases when.
The "Releases when" column is the point of the table; never drop it on mobile.

---

## Approvals

Route: `/approvals`. Reference: same file, "Approvals".

Intro line 13px `#475467`: `"Manager actions at or above £5.0M require your approval. Change this
on the Finance page."`

Tier-1 band, heading `"Waiting on your decision — {count}"`.
Row `18px 20px`: request title 16px/700 · requester, elapsed time and any auction deadline as
13px `#475467` · "Budget after" `flex: 0 1 150px` at 17px/700 green · Approve (success primary)
and Reject (destructive) buttons.

Below a `#f5f6f7` rule, the decision context as a 26px-gap flex row: reserve on the listing ·
current best bid · our valuation · squad effect. Each is an 11px muted label over a 14px/600
value. **This context is the reason the screen exists** — an approval with only an amount is not
a decision.

Decided table: Request · Requested by · Amount (right) · Outcome · Decided (right).

---

## Squad (My Club)

Route: `/my-club`.
restyled to Board v2.

Tier-2 figures: Contracts under 12 months (amber when > 0) · Listed · Average age · Wage room.

Filter chips: All {n} · Contract risk {n} · Listed {n} · Open to offers {n} · Injured {n}.
Right of the chips, 13px muted: `"Sorted by contract risk"`.

**Position groups.** Each group: heading 15px/700 (Goalkeepers / Defenders / Midfielders /
Forwards) with a verdict beside it at 13px/600 — `"1 of 3 minimum — priority gap"` in `#ac1922`
when short, `"4 of 4 — covered"` in `#006925` when not. 22px between groups.

Player row inside a white ringed card, `14px 20px`, 18px gap, wrapping:

| Element | Basis | Content |
|---|---|---|
| Avatar | 38px circle | Initials 14px/700, position colours |
| Identity | `1 1 170px` | Name 15px/600; age + nationality 12px `#667085` |
| Contract | `0 1 120px` | 11px label `"Contract ends"`; date 14px/600, red under 6 months, amber under 12 |
| Wage | `0 1 90px` | 11px label `"Wage / wk"`; 14px/600 |
| Value | `1 1 190px` | 11px muted `"Market vs your valuation"` left, signed percentage right in its colour; 6px two-segment bar; 12px muted `"{market} market · {valuation} yours"` |
| Flag | `0 1 110px`, right | 12px/600 coloured — "Offer £4.2M", "42 days left", "Open to offers", "Rising value" |

Rail: "Contract cliff" (three expiry windows with the value at risk in each) · "Wage bill by
position" · "Age profile" (four bands as 16px horizontal bars).

Mobile: keep avatar, identity, contract and wage. Drop the value bar and flag into a second line.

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

## Sale detail / bidding

Route: `/listings/:id`.
Chrome restyled. Two variants driven by whether the current club owns the listing.

Tier-2 figures: Closes in · Best bid · Reserve (`"Met"` in green or the amount in red) ·
Minimum next bid.

**Bid ladder** — white card radius 14, `20px 22px`.
Legend row, 12px muted, 22px gap: a 14×3 swatch plus label for Bid (`#14171f`), Reserve
(`#c53637`), Your valuation (`#215fbc`).

Each bid, 14px apart: rank 26px 13px/700 muted · club `0 1 190px` (name 15px/600, `"{when} ·
wage offer {amount}"` 12px muted) · **bar `1 1 260px`** · amount `0 1 120px` right (17px/700 with
a 12px/600 status beneath) · seller-only accept button.

The bar is the point of the screen: a 26px `#f2f3f5` track with the bid painted to scale, and two
absolutely-positioned 2px vertical lines at 55% opacity marking reserve and valuation as a
percentage of the scale maximum. Scale maximum = `max(highest bid, valuation) × 1.03`. Leading
bid `#14171f`; outbid `#98a2b3`; below reserve `#c4c9d2`.

**Seller — consequence card.** Header `"If you accept {club}'s {amount} now"`, right caption
`"Reserve met · {n} days early"`. Four cells: Fee received (with `"vs {valuation} valuation"`) ·
Budget after · Wage freed · Squad effect. Then "Accept {amount} and open deal" (success primary)
and "Hold until deadline" (secondary), with a 12px muted line beneath: `"Accepting closes the
auction to the other {n} bidders and creates a deal at the Agreement stage."`

**Buyer — composer.** Amount as a 26px/700 value in a `2px solid #215fbc` box, min-width 220px,
beside three secondary shortcuts: `"Min {amount}"`, `"+{increment}"`, `"Match valuation
{amount}"`. Below: a budget-after bar with `"Committed elsewhere {x} · this bid {y} · free after
{z}"`. Optional message field.

**The approval panel sits beside the composer, before the submit button** — `#faf6ec` background,
radius 12. Heading `"This bid needs approval before it is placed"` in `#7a4a00`, then a plain
explanation and the approver's name and typical response time. This is the ordering fix: the
current app reveals the approval requirement after submission.

Buttons: `"Send {amount} for approval"` primary, `"Withdraw current bid"` secondary.

Rail: "Accept now or wait" (two scenarios with the reasoning stated in words) · "Bidder history
with you" · "Listing terms".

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
Documents · More), where More holds "How this was agreed", Notes and Activity as disclosure rows.
On phones the Messages tab leaves out the steps, panel and dates, and keeps one line for the step.
`?tab=` names the section on every device; the old `overview` opens Terms.

**Terms** (`DealTermsCard`) — two white cards, side by side when there's room. "What Chelsea get"
(the seller), "What you pay" (the buyer) or "What Fulham pay" (anyone else): the fee, the purchase
after a loan, a total under a thick rule when he must be bought, then the model's value, range
and the gap. "Loan terms" (starts, ends, who pays his wages in pounds, early recall) or "Deal
terms" (payment, sell-on, add-ons; the schedule and add-ons open in place). "Player and agent"
appears once there's a wage, bonus, commission, consent or medical. A loan elsewhere in real life
that doesn't affect the deal is one muted line under the cards.

**Terms diff** — the spine of the screen. Header `"Terms — version {n} proposed by {club}"` with
`"{n} of {n} terms changed · sent {when}"` beneath, and the state right in amber.
Columns: Term · Agreed (v{n-1}) · Proposed (v{n}) · Effect on you (right).
Unchanged rows: white, old and new identical, effect `"No change"` muted.
Changed rows: `#fff8f7` tint, old value muted with `line-through`, new value 700, effect in red
or green.
Footer: a 12px summary line —
`"Net change against version {n-1}: −£340K to {club} over the life of the deal."`

Mobile: one card per term. Unchanged terms collapse behind `"{n} unchanged terms"`.

**Message rail** — three channel buttons (Shared · {Club} only · Agent thread) filling the header
row. When a private channel is active, a full-width banner in `#fdf6e7` with `#7a4a00` text:
`"Private to {club} — {counterparty} and the agent cannot see this channel."` Not a small pill —
posting to the wrong channel is a real commercial risk.
Messages: author 12px/700 with timestamp right, body 13px/1.5, bubble radius 10, own messages
tinted `#f0f6ff`, others `#f7f8fa`. Composer placeholder names the channel.

**Documents** — name 13px/500 with 11px muted meta, status right 12px/600 (Signed / Passed /
Verified green, Pending amber).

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

**Right column from 1280px**, below the table on anything narrower: Squad fit or Offers or Representation, then On record (`OnRecordCard`). A missing value is said in words ("None known", "Not public").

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

## Archetypes for the remaining pages

**Admin table** (17 pages) — page header, optional filter chips, one `ResponsiveTable`. No tiers,
no rails. These should need no page-level work if the primitives are right.

**List + filter** — chip row, then either cards (when a row needs more than five fields) or a
table. Same chip styling everywhere.

**Form** — max-width 640px, single column, 20px between fields. Label 13px/600 `#344054` 6px
above the input. Input `10px 12px`, radius 8, `1px solid #d0d5dd`, 14px; focus swaps the border
to `#215fbc` and adds the focus ring. Error: border `#c53637`, message 12px `#9b1e22` beneath.
Actions bottom-left, primary first. 44px minimum height on touch.

**Auth** — centred card, max-width 400px, on the `#f7f8fa` page. Logo tile above the title.
Card white, radius 12, ring, 32px padding. Full-width primary button.
