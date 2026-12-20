---
title: "Visual Elevation & Mockup Parity (Offer Room, Player Hero, Queues & Mobile Polish)"
last_updated: 2026-12-20
status: Implemented 2026-12-20
owner: "TODO — assign a Product Owner"
---

# Visual Elevation & Mockup Parity

**Target branch:** Continue on `ui-ux-overhaul` (or branch `visual-elevation` from `ui-ux-overhaul` if PR is split — confirm with user before pushing).
**Prerequisite commit:** Check `git status`. If `CreateOfferPage.tsx`, `PlayerMarketDetailPage.tsx`, and `CreateOfferPage.test.tsx` (the `active-for-player` React Query cache fix) have uncommitted changes, commit them first as Commit 0 before starting Step 1.

**Why this spec exists:**
`docs/feature_spec/ui-ux-overhaul-and-fixes/README.md` fixed the P0 bugs, mobile navigation, `My Club` / `SquadTable` responsiveness, and P3 workflows, but the live UI still feels **too flat and monochrome** compared to the visual energy and scanability of `~/Downloads/transferx_ui_redesign_mockups.html`.

This spec brings the mockup's **high-signal visual craft** — vivid color-coded direction badges everywhere, a trading-desk Offer Room (confidence-range price rail, live interactive `If you accept / If counter lands` budget widget, focal Your Move card, header pills), a 3-module above-the-fold Player Profile hero (valuation spectrum bar, contract urgency + form visual card, promoted AI Squad Fit card), live budget impact on `CreateOfferPage`, and crisp mobile cards for `SeasonLedger` / Admin tables — **while strictly keeping `TransferEx` branding, our 13px readability floor, dark mode support, and `designSystem.test.ts` at `0 files {}`**.

---

## 0. Non-Negotiable Guardrails & Design System Cheat-Sheet

Read this before editing any file — every single PR/commit MUST pass `src/test/designSystem.test.ts` with **`design allowlist: 0 files {}`**.

### 1. Brand & Marketing
- Brand is **`TransferEx`** everywhere (`<TransferExLogo />`). Never reintroduce `TransferX` or the old lightning-bolt icon.
- **Do NOT touch the marketing page (`/`, `/welcome`).**
- **Never skip full-app confirmation dialogs.** `Accept`, `Reject`, `Withdraw`, and `EndTransferDialog` confirmations must stay intact and honest (in TransferEx, declining an agent commission in the deal room opens `EndTransferDialog` and ends the transfer — never write copy claiming otherwise).

### 2. Design System Rules (`src/test/designSystem.test.ts`)
The test enforces 5 hard bans across all non-test `.ts/.tsx` files (and 4.5:1 light + dark WCAG AA contrast on every paired token in `index.css`):
1. **No raw Tailwind font sizes (`size`):** NEVER use `text-xs`, `text-sm`, `text-base`, `text-lg`, `text-xl`, `text-2xl`, or `text-[11px]`.
   - Use ONLY the semantic type roles from `src/index.css`:
     - `text-caption` (13px — floor!)
     - `text-small` (14px)
     - `text-body` (15px)
     - `text-input` (16px, inputs `< 1024px` only)
     - `text-section` (17px)
     - `text-headline` (20px)
     - `text-title-sm` (22px)
     - `text-title` (24px)
     - `text-display-sm` (28px) / `text-display` (32px)
     - Lite-only (`src/pages/lite/*`, `src/components/lite/*`): `text-lite-caption` → `text-lite-display`
2. **No `uppercase` class (`uppercase`):** NEVER write `uppercase` in JSX. Use the `eyebrow` utility class for uppercase overlines and table headers; keep all badges, buttons, and labels sentence-case (except short acronyms like `BUY`, `SELL`, `LOAN`, `GK`, `DEF`, `MID`, `FWD`).
3. **No opacity tints on colour tokens (`tint`):** NEVER write `bg-accent/10`, `bg-success/20`, `border-danger/30`, `bg-surface-inset/50`, etc. (Only `focus*:ring-accent/*` and lines containing `data-progress` are exempt.) Use the opaque semantic tint tokens instead:
   - Accent: `bg-accent`, `bg-accent-hover`, `bg-accent-soft`, `bg-accent-bg`, `bg-accent-bg-strong`, `ring-accent-ring`, `text-accent`, `text-on-accent`
   - Direction (already defined & contrast-tested!): `bg-dir-buy-bg text-dir-buy-text ring-dir-buy-ring`, `bg-dir-sell-bg text-dir-sell-text ring-dir-sell-ring`, `bg-dir-loan-bg text-dir-loan-text ring-dir-loan-ring`
   - Status: `bg-success-bg text-success-text ring-success-ring`, `bg-warning-bg text-warning-text ring-warning-ring`, `bg-danger-bg text-danger-text ring-danger-ring`
   - AI: `bg-ai-bg text-ai-text ring-ai-ring`
   - Surfaces & ink: `bg-page`, `bg-surface`, `bg-surface-quiet`, `bg-surface-header`, `bg-surface-inset`, `ring-border`, `border-rule`, `border-rule-faint`, `text-text`, `text-text-secondary`, `text-text-muted`
4. **No `font-extrabold` or `font-black` outside Lite (`extrabold`):** Use `font-bold` (`700`) or `font-semibold` (`600`) in full-app components.
5. **No `bg-accent` + `text-white` (`white-on-accent`):** Always pair `bg-accent` with `text-on-accent`!
6. **No `brand-mark` outside logo/hero:** Never use `text-brand-mark` or `bg-brand-mark` in app screens.

### 3. Dark Mode & Contrast Discipline
- Every new surface, pill, dot, or dark anchor chip must use semantic tokens so both Light and `[data-theme="dark"]` look crisp.
- For dark anchor pills (like the `Model £34M` pill on the Offer Room track), use `bg-text text-surface` (in light mode: dark ink background with white text; in dark mode: light ink background with dark surface text — guaranteed >12:1 contrast in both themes!).

### 4. Container & Testing Rules (`AGENTS.md`)
- Always run frontend `tsc -b` and `vitest run` in **separate** Docker containers (running together can OOM with exit 137):
  - `docker run --rm -v "$PWD/frontend":/app -v txfe_nm:/app/node_modules -w /app node:20-alpine sh -c "./node_modules/.bin/tsc -b"`
  - `docker run --rm -v "$PWD/frontend":/app -v txfe_nm:/app/node_modules -w /app node:20-alpine sh -c "./node_modules/.bin/vitest run <paths>"`
- Commit as `git -c user.name=Tatotatochiya -c user.email=aashishpradhan@outlook.com commit ...`. Never commit to `main`. Never push unless asked.

---

## 1. Visual Design Direction: Why It Felt Dull & How We Elevate It

To make TransferEx look sharp, modern, and immediately intuitive without breaking enterprise calm:

1. **Instant visual hierarchy via tint + ring contrast:**
   - Actionable focal cards (`SetupLine`, `OfferStatusCard` when `tone === "you"`, live active-offer banner on `PlayerMarketDetailPage`, `PlayerFitCard`) get soft semantic background tints (`bg-accent-bg`, `bg-ai-bg`, `bg-success-bg`) or 2px focal rings (`ring-2 ring-accent-ring`), plus crisp subtle card elevation (`shadow-[0_1px_3px_rgba(16,24,40,0.06)]`).
2. **Color-coded direction everywhere (`BUY` / `SELL` / `LOAN`):**
   - Sporting directors manage cash inflows and outflows simultaneously. `<DirectionBadge />` must appear on **every** transfer queue row and header — Dashboard, Board, Board History, Offer Header, Deadline Day, and Lite Offers — not just `BoardColumns`.
3. **Visual data anchors over raw text:**
   - Replace flat text lines with proportional tracks: the Offer Room's **confidence-range spectrum** (shaded model band + dashed model anchor + blue bid progression + `% vs model` spread badge) and the Player Profile's **valuation range bar** (low–mid–high spectrum + active bid pin + 5-bar form visual + contract urgency pill).
4. **Live decision feedback:**
   - Typing a fee on `CreateOfferPage` or countering on `OfferDetailPage` immediately recalculates `BudgetImpactCard` (`before → after`, signed delta, wage room freed, approval status) with zero page reloads.

---

## 2. Step-by-Step Specification

### Step 1 — Dashboard & Queue Scanability (Vivid Setup Banner + `<DirectionBadge />` Everywhere)

**Goal:** Make the Dashboard, Transfers queues, History, Deadline Day, and Lite Offers immediately scannable by direction (`BUY` / `SELL` / `LOAN`) and cash flow, and elevate the top setup banner so it stands out cleanly like the mockup.

#### 1.1 Upgrade `frontend/src/components/dashboard/SetupLine.tsx`
- Change the outer banner container from plain `bg-surface ring-1 ring-border` to a crisp tinted accent banner:
  - `rounded-xl bg-accent-bg px-4 py-3 ring-1 ring-accent-ring shadow-[0_1px_2px_rgba(16,24,40,0.05)]`
- Render the circular progress badge (`{onboarding.done}/{total}`) with `bg-surface text-accent ring-2 ring-accent` so it pops cleanly against `bg-accent-bg`.
- Replace the plain text `Continue →` link with a crisp primary compact pill/button look (`rounded-lg bg-accent px-3 py-1.5 text-caption font-semibold text-on-accent hover:bg-accent-hover transition-colors`) on `sm:` up, keeping the dismiss button clean (`text-text-secondary hover:text-text`).
- Keep `localStorage` dismissal (`tx_setup_banner_dismissed`) and the existing `<Sheet>` + `<ClubChecklist>` intact.
- **Test check:** Verify `src/components/dashboard/SetupLine.test.tsx` and `src/pages/dashboard/DashboardPage.test.tsx` still pass.

#### 1.2 Upgrade `frontend/src/components/dashboard/YourTransfersCard.tsx`
- Import `DirectionBadge` from `../transfer/DirectionBadge`, `Badge` from `../ui/Badge`, and `positionVariant` from `../../lib/badges`.
- In `WaitingRow`:
  - Derive direction from `card`:
    - If `card?.side === "BUYING"`, direction is `"BUY"` (counterparty `card.counterparty`).
    - If `card?.side === "SELLING"`, direction is `"SELL"` (counterparty `card.counterparty`).
    - If `card` is absent (e.g. approval/standalone item without a board card), fall back to `item.club_name` as plain text (no guessed badge).
  - Replace the plain `position` text span with `<Badge variant={positionVariant(card.player_position as PlayerPosition)}>{card.player_position}</Badge>` (when `card?.player_position` is set).
  - Render `<DirectionBadge direction={...} counterparty={card.counterparty} />` right beside the player name & position badge so every row instantly distinguishes `BUY ← Chelsea` (blue) from `SELL → Tottenham` (amber).
  - Keep `partyLine` text omitted when `DirectionBadge` already displays the counterparty so we don't repeat the club name twice!
  - Under the right-aligned bold fee (`amount`), when `item.amount != null` and `card` exists and `item.deadline` is not occupying the slot (or neatly stacked in `wide` mode), show a subtle cash-flow subline:
    - Selling: `+{amount} cash in` (`text-caption font-medium text-success-text tabular-nums`)
    - Buying: `−{amount} cash out` (`text-caption text-text-muted tabular-nums`)
  - Add `hover:bg-surface-inset transition-colors` on each `<li>` row.
  - **CRITICAL test compatibility:** Keep `<Link aria-label={`${verb}: ${name}, ${item.reason}`}>` and `Waiting on you` heading text intact so `DashboardPage.test.tsx` passes without regressions!

#### 1.3 Wire `<DirectionBadge />` into `TransferRow.tsx`, `BoardHistoryPage.tsx`, `DeadlinePage.tsx`, and `LiteOffersPage.tsx`
- **`frontend/src/components/board/TransferRow.tsx`:**
  - When `side === "BOTH"`, render `<DirectionBadge direction={card.side === "BUYING" ? "BUY" : "SELL"} counterparty={card.counterparty} />` in `"compact"`, `"tablet"`, and `"phone"` layouts (replacing the plain `"Buying from X"` / `"Selling to X"` text prefix while preserving the accessible `aria-label` string on `<Link>` so `BoardPage.test.tsx` stays 100% green!).
- **`frontend/src/pages/board/BoardHistoryPage.tsx`:**
  - Replace plain `"Buying"` / `"Selling"` text in history rows with `<DirectionBadge direction={item.side === "BUYING" ? "BUY" : "SELL"} counterparty={item.counterparty} />`.
- **`frontend/src/pages/deadline/DeadlinePage.tsx`:**
  - Replace the plain `Buying` / `Selling` span inside `Row` with `<DirectionBadge direction={item.side === "BUYING" ? "BUY" : "SELL"} counterparty={item.counterparty} />` followed by the fee (`tabular-nums`).
- **`frontend/src/pages/lite/LiteOffersPage.tsx`:**
  - Check `DashboardItem` fields (`frontend/src/types/api.ts`) — also check if `useQuery(["board", "BOTH"])` or `item.side` is available. If `DashboardItem` doesn't include `side`, check `backend/app/dashboard/schemas.py` & `service.py`: adding an optional `side: Literal["BUYING", "SELLING"] | None = None` on `DashboardItem` is a clean 10-line backend improvement that unlocks exact `BUY` / `SELL` badges on **both** `YourTransfersCard` and `LiteOffersPage` even when a board card isn't matched!
  - In `LiteOffersPage.tsx`, render `<DirectionBadge direction={item.side === "BUYING" ? "BUY" : "SELL"} />` in Row 1 alongside the kind badge and `"Your move"` pill.

**Step 1 Verification:**
- Backend (if `DashboardItem.side` added): `pytest tests/test_board.py tests/test_ui_ux_p0_fixes.py` (and any `test_dashboard*.py`).
- Frontend: `tsc -b`, then Vitest on `SetupLine.test.tsx`, `DashboardPage.test.tsx`, `BoardPage.test.tsx`, `LiteLayout.test.tsx`, `designSystem.test.ts` (`0 files {}`).
- Commit: `"Visual polish Step 1: vivid setup banner & BUY/SELL badges across Dashboard, Board, Deadline & Lite"`.

---

### Step 2 — Offer Room Centerpiece (Header Pills, Focal Status Card, Confidence-Range Price Rail & Interactive Live `BudgetImpactCard`)

**Goal:** Turn `OfferDetailPage` into the sharp, interactive trading-desk centerpiece from Screen 2 of the mockup.

#### 2.1 Upgrade `frontend/src/components/offers/OfferHeader.tsx`
- Accept optional `side?: "buyer" | "seller" | null` prop (passed from `OfferDetailPage.tsx`).
- When `side` is known (club party), render `<DirectionBadge direction={isLoan(offer) ? "LOAN" : side === "buyer" ? "BUY" : "SELL"} />` right beside the player name / route in `TransferHeader` so the club's direction is unmistakable at the top of the screen.
- When the offer is active and has `offer.expires_at`, show a compact expiry countdown pill in the header facts/badges area (using `useDeadlineCountdown(offer.expires_at)` — `bg-danger-bg text-danger-text ring-1 ring-danger-ring` when urgent/danger, `bg-surface-inset text-text-secondary ring-1 ring-border` otherwise) and a compact fee/type pill (`£35M · Permanent` or `Loan`).

#### 2.2 Elevate `frontend/src/components/transfer/StatusCardShell.tsx` & `frontend/src/components/offers/OfferStatusCard.tsx`
- In `StatusCardShell.tsx`:
  - Upgrade `TONE.you`: use `ring: "ring-2 ring-accent-ring"` (and when `overlineClassName` indicates urgent, `ring-2 ring-danger-ring`), plus subtle elevation `shadow-[0_2px_6px_rgba(16,24,40,0.06)]`.
  - Add a crisp live status dot (`h-2 w-2 rounded-full bg-accent` for `tone === "you"`, `bg-danger` when urgent) inline before the `overline` text when `tone === "you"`.
- In `OfferStatusCard.tsx`:
  - Accept optional `fairValue?: FairValueSignal | null` and `side?: "buyer" | "seller" | null` props.
  - Wrap the `changes` list (`What they changed`) in a crisp inset card container (`rounded-lg bg-surface-inset px-3.5 py-2.5 ring-1 ring-border`) so fee changes (`£38,000,000 → £35,000,000`) stand out like a trading ticket instead of floating on white.
  - When `fairValue?.fair_value != null && !isLoan(offer) && offer.fee_amount != null && Number(offer.fee_amount) > 0`, show a compact spread pill next to the headline/changes (e.g. `+2.9% vs model` or `-8.5% vs model`), colored using side-aware logic:
    - Seller: above model = `bg-success-bg text-success-text`, below model by >10% = `bg-warning-bg text-warning-text`, otherwise `bg-surface-inset text-text-secondary`.
    - Buyer: below model = `bg-success-bg text-success-text`, above model by >10% = `bg-warning-bg text-warning-text`, otherwise `bg-surface-inset text-text-secondary`.
- **CRITICAL test compatibility:** Verify `OfferStatusCard.test.tsx` and `OfferDetailPage.test.tsx` pass cleanly!

#### 2.3 Upgrade `frontend/src/components/offers/OfferStanding.tsx` to the Proportional Confidence-Range Spectrum
- Replace `modelValue?: number | null` prop with `fairValue?: FairValueSignal | null`.
- When negotiating a permanent fee (`!isLoan(offer)`) and `markers.length >= 2`:
  - Compute the track's `[trackMin, trackMax]` range across **all markers PLUS `fairValue.fair_value_low` and `fairValue.fair_value_high`** (with ~6% visual padding on each end so dots never clip at `0%` or `100%`).
  - Render the upgraded proportional track (`h-[112px]`):
    1. **Base track:** `h-2 rounded-full bg-border-quiet` at vertical center.
    2. **Shaded Model Confidence Range (`fair_value_low` → `fair_value_high`):** `absolute inset-y-0 rounded-full bg-accent-bg` spanning `[pos(low)%, pos(high)%]` — shows immediately whether the bid is inside or outside fair market range!
    3. **Bid Progression Fill:** When opening bid (`first`) and current offer (`theirs` or `mine`) differ, render `bg-accent` fill between them on the track (`h-2 rounded-full`).
    4. **Model Anchor (top):** At `pos(fair_value)%`, render a crisp high-contrast anchor pill (`bg-text text-surface rounded px-1.5 py-0.5 text-caption font-bold tabular-nums whitespace-nowrap`) reading `Model £34M` with a vertical dashed connector line (`border-l border-dashed border-text-muted`) down to the track.
    5. **Negotiation Nodes (bottom):**
       - `Their 1st`: hollow circle (`h-3.5 w-3.5 bg-surface ring-2 ring-text-muted`)
       - `Current offer` (the latest active fee): enlarged focal circle (`h-4 w-4 bg-accent ring-4 ring-accent-bg`) with bold `text-accent` label
       - `Your ask` / `Your valuation`: hollow circle with `ring-2 ring-warning-fill` / `ring-2 ring-text`
  - **Header of `OfferStanding`:** Show `"Where it stands"` on the left, and when `fairValue` exists, show the side-aware **`+2.9% vs model`** pill + confidence range caption (`Model range £29M–£39M`) on the right.
  - Keep the existing `rounds` toggle & accessible `aria-label` on `role="img"` intact.

#### 2.4 Upgrade `frontend/src/components/offers/BudgetImpactCard.tsx` + Live Counter Sync in `OfferDetailPage.tsx` & `CounterForm.tsx`
- Upgrade `BudgetImpactCard.tsx`:
  - New optional props:
    - `counterFee?: number | null` — when provided (e.g. while countering, or defaulted to a sensible counter suggestion / active draft fee), renders a crisp 2-button segmented toggle at the top:
      - `If you accept ({formatCompactCurrency(feeAmount)})`
      - `If counter lands ({formatCompactCurrency(counterFee)})`
      - Auto-switches to `"counter"` mode whenever the user is actively typing a counter fee (`activeMode?: "accept" | "counter"`).
    - `weeklyWage?: number | null` — when provided on a **seller** sale (`side === "seller" && weeklyWage > 0`), renders a clean inset row: `Wage room freed` → `+{formatWage(weeklyWage)}` (`text-text font-bold tabular-nums`).
    - `clubName?: string | null` — subtle footer note: `"Calculated live from {clubName}'s finance ledger."`
  - Visual polish:
    - Prominent tinted delta panel (`rounded-xl p-3.5 ring-1`):
      - Seller inflow: `bg-success-bg ring-success-ring` with struck-through `currentFree` → big `text-title font-bold text-success-text` `projected` + `+{delta} on completion`.
      - Buyer within budget: `bg-accent-bg ring-accent-ring` (or `bg-surface-inset ring-border`) with struck-through `currentFree` → big `text-title font-bold text-text` `projected` + `−{delta} reserved`.
      - Buyer over budget: `bg-danger-bg ring-danger-ring` with `text-danger-text`.
    - Clean inset rows (`rounded-lg bg-surface-inset px-3 py-2.5 ring-1 ring-border`) for `Wage room freed` (if known) and `Approval required?` (`No (within authority)` in `text-success-text` vs `Yes (requires approval)` in `text-warning-text` / `Over budget · approval required` in `text-danger-text`).
- In `CounterForm.tsx`:
  - Add optional `onDraftFeeChange?: (fee: number | null) => void` prop; invoke it in a `useEffect` whenever the parsed permanent `fee` input changes (and call `onDraftFeeChange?.(null)` on unmount/cancel).
- In `OfferDetailPage.tsx`:
  - Track `const [draftCounterFee, setDraftCounterFee] = useState<number | null>(null);` and pass `onDraftFeeChange={setDraftCounterFee}` to `<CounterForm>`.
  - **Desktop layout upgrade:** Move `<BudgetImpactCard />` into the **right column** (`<div className="space-y-4">`) directly **above** the sticky `Messages` card (on mobile/tablet `< 1024px`, keep it right below `<OfferStanding />`). This matches Screen 2 of the mockup — left 2/3 is the negotiation canvas (`StatusCard`, `OfferStanding`, `Tabs`/`OrderBook`/`Terms`), right column is live financial impact + Messages!
  - Pass `fairValue={fairValue}` and `side={side}` into `<OfferStanding>` and `<OfferStatusCard>`, and `side={side}` into `<OfferHeader>`.

**Step 2 Verification:**
- Frontend: `tsc -b`, then Vitest on `OfferDetailPage.test.tsx`, `OfferStatusCard.test.tsx`, `designSystem.test.ts` (`0 files {}`).
- Add a focused test in `OfferDetailPage.test.tsx` (or `BudgetImpactCard.test.tsx`) confirming `If you accept` / `If counter lands` recalculates projected transfer budget live.
- Commit: `"Visual polish Step 2: Offer Room trading-desk upgrade (confidence spectrum, focal status card & live budget impact)"`.

---

### Step 3 — Player Profile 3-Module Hero Band + Live `BudgetImpactCard` on `CreateOfferPage`

**Goal:** Bring Screen 3 of the mockup (`PlayerMarketDetailPage` + `FactsStrip`) to life with the 3-module above-the-fold hero band (Valuation Range Bar, Contract Urgency + Form Visual, Promoted AI Squad Fit) and bring live budget impact into `CreateOfferPage`.

#### 3.1 Upgrade `frontend/src/components/players/ledger/FactsStrip.tsx` into the 3-Module Hero Band
- Add optional props to `FactsStrip`:
  - `myOffer?: { id: string; feeAmount: number | null; isLoan: boolean } | null` — when the viewer has an active permanent offer for this player, plot their bid pin on the valuation spectrum and show their `% vs model` pill (`Your offer +24.5%`)!
  - `heroSlot?: ReactNode` — optional 3rd module rendered in the `lg:grid-cols-3` hero band (used by `PlayerMarketDetailPage` to promote `<PlayerFitCard />` above the fold for club viewers!).
- Layout:
  - Top grid: `grid grid-cols-1 gap-4 ${heroSlot ? "lg:grid-cols-3" : "lg:grid-cols-2"}`:
  - **Module 1 — Model Valuation Card (`rounded-xl bg-surface p-4 ring-1 ring-border shadow-[0_1px_2px_rgba(16,24,40,0.05)] flex flex-col justify-between`):**
    - Top row: `"Model valuation"` (`text-caption font-semibold text-text-secondary`) + if `isMyPlayer`, own-club `"Yours: £XM"` editable button/inline editor right in the header!
    - Headline row: Big `text-title font-bold tabular-nums text-text` fair value (`£26.5M`), plus optional spread pill if `myOffer?.feeAmount` exists (`Your offer +24.5%` in `bg-warning-bg text-warning-text` if above model >10%, `bg-success-bg text-success-text` if below model, `bg-surface-inset text-text-secondary` otherwise) or `"Free transfer likely"` badge.
    - **Visual Range Spectrum** (shown whenever `fairValue && !fairValue.free_transfer_likely && fairValue.fair_value_low != null && fairValue.fair_value_high != null && fairValue.fair_value_high > fairValue.fair_value_low`):
      - Calculate track bounds spanning `[Math.min(low, bid ?? low), Math.max(high, bid ?? high)]`.
      - Bar: `h-2.5 rounded-full bg-surface-inset ring-1 ring-border relative` with an inner highlighted model span (`bg-accent-bg-strong rounded-full`) from `low` to `high`.
      - **Model dot:** `h-3.5 w-3.5 rounded-full bg-text ring-2 ring-surface` at `pos(fair_value)%`.
      - **Your offer pin** (when `myOffer && !myOffer.isLoan && myOffer.feeAmount != null`): `h-3.5 w-3.5 rounded-full bg-accent ring-2 ring-surface` at `pos(feeAmount)%` with floating label `Bid £33M` (`text-caption font-bold text-accent tabular-nums`).
      - Footer scale: `flex justify-between text-caption text-text-muted tabular-nums` showing `£14.6M low` · `£26.5M mid` · `£38.5M high`.
  - **Module 2 — Contract & Form Card (`rounded-xl bg-surface p-4 ring-1 ring-border shadow-[0_1px_2px_rgba(16,24,40,0.05)] grid grid-cols-2 gap-3`):**
    - **Left half (Contract, `border-r border-rule-faint pr-3 flex flex-col justify-between`):**
      - Label: `"Contract"` (`text-caption font-semibold text-text-secondary`)
      - Value: `Jun 2027` (`text-headline font-bold tabular-nums text-text`)
      - Urgency pill: calculate months remaining (`monthsLeft`).
        - `≤ 6 months`: `bg-danger-bg text-danger-text ring-1 ring-danger-ring` (`6 mo left · Expiring`)
        - `7–12 months`: `bg-warning-bg text-warning-text ring-1 ring-warning-ring` (`10 mo left · Leverage`)
        - `> 12 months`: `bg-surface-inset text-text-secondary` (`2 yr 6 mo left`)
        - For own player with `start_date`: subtle `Started Jul 2024` line underneath.
    - **Right half (Form, `pl-1 flex flex-col justify-between`):**
      - Label: `"Form (recent)"` (`text-caption font-semibold text-text-secondary`)
      - Score + trend: big `text-title font-bold tabular-nums text-text` score (`54`) + signed trend badge (`▲ +10` in `text-success-text` / `▼ −4` in `text-danger-text`).
      - **5-bar form visual:** Five rounded vertical bars (`h-6 flex items-end gap-1.5`) reflecting form tier/momentum (pure CSS height steps using `bg-border-quiet`, `bg-accent-soft`, `bg-success` — no raw opacity tints, `aria-hidden="true"`).
  - **Module 3 (`heroSlot`):** Rendered directly in the 3rd column when provided!
  - **Secondary populated facts strip (below the 3 modules):**
    - Render any **populated** optional facts (`Last transfer`, `Market value`, `Wage`, `Release clause`, own-club `Your valuation` if not already inline) as a clean compact horizontal pill/cell strip (`rounded-xl bg-surface ring-1 ring-border`).
    - Keep all **unknown/empty** optional facts collapsed into the single compact muted metadata line below (`"Last transfer: No fee on record · Market value: Not on record · Wage: Not public · Release clause: None on record"`) so existing `FactsStrip.test.tsx` assertions stay happy!

#### 3.2 Upgrade `frontend/src/pages/market/PlayerMarketDetailPage.tsx` & `PlayerFitCard`
- Pass `myOffer` into `<FactsStrip>` when `myOffer` is active (`SENT` or `COUNTERED`).
- Pass `heroSlot` into `<FactsStrip>`:
  - When `isAuthenticated && user?.user_type === "CLUB" && !isMyPlayer`: render `<PlayerFitCard playerId={player.id} />` in `heroSlot` (and remove the duplicate `<PlayerFitCard />` from the lower right rail so it is rendered once, **above the fold**!).
  - Inspect `frontend/src/components/ai/PlayerFitCard.tsx`: give its card shell a subtle AI tint (`bg-ai-bg ring-1 ring-ai-ring h-full flex flex-col justify-between`) and clean primary CTA (`✦ Analyse squad fit`) so Module 3 visually stands out just like Screen 3 of the mockup (strictly respecting `designSystem.test.ts` — no `bg-accent text-white`, no opacity tints!).
- Check `PlayerActionNote`: when `myOffer` is active, style the active-offer note cleanly with `bg-accent-bg ring-1 ring-accent-ring` + `<DirectionBadge direction="BUY" />` + `"Open offer room →"` link!
- **CRITICAL test compatibility:** Verify `PlayerMarketDetailPage.test.tsx` and `FactsStrip.test.tsx` pass cleanly!

#### 3.3 Add Live `<BudgetImpactCard />` to `frontend/src/pages/offers/CreateOfferPage.tsx`
- Fetch `myClub` via `useQuery<Club>({ queryKey: ["clubs", "me"], ... })` (already cached in React Query!).
- On desktop (`lg:`), widen the page container from `max-w-2xl` to `max-w-5xl` and use a 2-column grid (`grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-6 items-start`) when `myClub?.finance` is loaded:
  - Left column: existing Offer form card (unchanged fields & validation).
  - Right column (`lg:sticky lg:top-20`): live `<BudgetImpactCard finance={myClub.finance} side="buyer" feeAmount={dealType === "LOAN" ? (parseFloat(loanFee) || 0) : (parsedFeeValue ?? 0)} clubName={myClub.name} />` that updates instantaneously as the buyer types a transfer fee or loan fee!
- Verify `CreateOfferPage.test.tsx` still passes (and add a test asserting `BudgetImpactCard` updates live as you type a fee!).

**Step 3 Verification:**
- Frontend: `tsc -b`, then Vitest on `FactsStrip.test.tsx`, `PlayerMarketDetailPage.test.tsx`, `CreateOfferPage.test.tsx`, `designSystem.test.ts` (`0 files {}`).
- Commit: `"Visual polish Step 3: Player Profile 3-module hero band & live BudgetImpactCard on CreateOfferPage"`.

---

### Step 4 — Mobile Table-to-Card Polish (`SeasonLedger`, `AdminDealsPage`, `AdminJobsPage`) & Final Polish

**Goal:** Eliminate the remaining mobile table clipping on `PlayerMarketDetailPage`'s stats ledger and Admin operations tables.

#### 4.1 Mobile Competition Cards in `frontend/src/components/players/ledger/SeasonLedger.tsx`
- Use `useMediaQuery("(min-width: 640px)")` (matching `SquadTable`, `BoardPage`, and `AgentPipelinePage` so only the active layout renders in the DOM — zero duplicate-element issues in tests!).
- From `640px` (`sm:`) up: render the existing crisp tabular grid (unchanged).
- Below `640px` (`< sm:`): render stacked competition cards (`divide-y divide-rule-faint`):
  - **Row 1:** Season + Club (`row.club`) on left; if `highlightLast` is true and the last cell is present (Rating / Yellows), render it as a crisp right-aligned badge (`rounded-md bg-surface-inset px-2 py-0.5 text-caption font-bold tabular-nums text-text`); plus expand chevron `▸`/`▾` when `row.sub?.length`.
  - **Row 2:** Clean 4-column mini-grid (`grid-cols-4 gap-2 rounded-lg bg-surface-inset p-2 text-center tabular-nums`) rendering the first 4 headers/values cleanly with `text-caption text-text-muted` label and `text-small font-semibold text-text` value (if >4 stat headers, show remaining cells in a compact 2nd row inside the grid).
  - **Expanded sub-rows (`open && row.sub`):** Indented compact competition cards inside `bg-surface-quiet` showing each competition (`Premier League`, `Champions League`, etc.) with its own mini stat grid.
  - **Career footer:** Compact highlighted summary card at the bottom.

#### 4.2 Mobile Cards for `AdminDealsPage.tsx` & `AdminJobsPage.tsx`
- Check both files for raw `<table>` elements that clip at `390px`.
- Convert to `<ResponsiveTable>` (already used in `TransferActivityPage`, `ShortlistDetailPage`, etc.) with clean mobile `renderCard`:
  - `AdminDealsPage`: Player + Stage badge + Fee on Row 1; Seller → Buyer + Updated date + Action link on Row 2.
  - `AdminJobsPage`: Job name + Status badge on Row 1; Started/Duration + Trigger/Run button on Row 2.

**Step 4 Verification:**
- Frontend: `tsc -b` (container 1) and **full** `vitest run` (container 2) — confirm all test files pass and `designSystem.test.ts` prints `design allowlist: 0 files {}`.
- Commit: `"Visual polish Step 4: SeasonLedger mobile cards & responsive Admin Deals/Jobs tables"`.

---

### Step 5 — Docs Sync & Local Docker Rebuild

1. Update `docs/CHANGELOG.md`, `docs/IMPLEMENTATION_STATUS.md`, and `docs/SESSION_HANDOVER.md`, and mark this spec's `status: Implemented <date>`.
2. Commit docs on the branch.
3. Rebuild and restart local Docker:
   - `docker compose up -d --build frontend` (and `docker compose restart api` if `DashboardItem.side` was added in Step 1).
4. Report exact verification results (`tsc -b`, full Vitest count, `designSystem.test.ts` `0 files {}`, backend pytest count) and ask the user whether to push and open a PR.

---

## 3. Acceptance Checklist (Verify Before Finishing)

- [ ] **Dashboard (`/`):** Tinted blue dismissible `<SetupLine />` banner at top; every `Waiting on you` and `In progress` row shows a color-coded `<DirectionBadge />` (`BUY` / `SELL` / `LOAN`) + position badge + cash-flow hint.
- [ ] **Offer Room (`/offers/:id`):** Header has `<DirectionBadge />`, expiry pill, and fee/type pill; `Your move` status card has 2px focal ring + live dot + inset fee-change bar + `% vs model` pill; `Where it stands` shows shaded confidence range, dashed dark `Model £XM` anchor, blue progression fill, and spread badge; `BudgetImpactCard` sits in the right rail with `If you accept / If counter lands` toggle, `Wage room freed` (for sellers), and live recalculation while typing in `CounterForm`.
- [ ] **Create Offer (`/offers/new`):** Live `<BudgetImpactCard />` in the right rail updates as the buyer types a fee; submitting updates `active-for-player` cache immediately so navigating back to the player never flashes a stale `"Make an offer"` button.
- [ ] **Player Profile (`/players/market/:id`):** 3-module hero band above the fold — Model valuation card with visual low–mid–high range bar + active bid pin, Contract urgency + Form visual card, and promoted `bg-ai-bg` `PlayerFitCard` for club viewers; unknown facts collapsed into one muted line; `SeasonLedger` renders crisp zero-clipping competition cards below `640px`.
- [ ] **Queues & Mobile:** `<DirectionBadge />` wired in `BoardColumns`, `TransferRow`, `BoardHistoryPage`, `DeadlinePage`, and `LiteOffersPage`; `AdminDealsPage` and `AdminJobsPage` render clean mobile cards at `390px`.
- [ ] **Guardrails:** `TransferEx` branding intact everywhere; marketing page untouched; all confirmation dialogs intact; dark mode verified; `tsc -b` 0 errors; full Vitest suite 100% green; `designSystem.test.ts` prints `0 files {}`.
