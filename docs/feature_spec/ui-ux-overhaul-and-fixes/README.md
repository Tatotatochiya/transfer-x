---
title: "TransferEx UI/UX Overhaul, Responsive Polish & Live Bug Fixes"
last_updated: 2026-12-20
status: Implemented 2026-12-20
owner: "TODO — assign a Product Owner"
---

# TransferEx UI/UX Overhaul, Responsive Polish & Live Bug Fixes

**Target branch:** `ui-ux-overhaul` (branch from `origin/main` **after PR #113** `brand-unification-and-marketing` is merged so `TransferEx` branding and the 6-section marketing page are on `main`).

**Origin:** Synthesises the vetted P0–P3 findings from `~/Downloads/transferx_ui_ux_fix_specification.md` and `~/Downloads/transferx_ui_redesign_mockups.html` **plus** the `My Club` / `SquadTable` laptop/tablet/mobile redesign — reconciled against `main` (post-PR #113), `docs/design-system/TOKENS.md`, `docs/design-system/RESPONSIVE.md`, and `product-principles`.

---

## 0. Non-Negotiable Guardrails (Read Before Writing Any Code)

1. **Brand is `TransferEx` — NEVER revert to `TransferX`.**
   - The HTML mockup in `~/Downloads` was drawn against an older snapshot that said `TransferX` and used the blue lightning-bolt icon. **Ignore that.** Use `TransferEx` and `<TransferExLogo />` everywhere (including `markOnly` on compact mobile headers).
   - **Do NOT touch the marketing page (`/`, `/welcome`)** — PR #113 already tightened it to 6 high-level enterprise sections.
2. **Design-system guard (`frontend/src/test/designSystem.test.ts`) MUST stay green with `design allowlist: 0 files {}`:**
   - **Never** copy raw Tailwind classes from the HTML mockup (`text-[10px]`, `text-[11px]`, `text-xs`, `text-sm`, `uppercase`, `font-extrabold` outside Lite, `bg-[#1D56C8] text-white`, `bg-blue-50/80`, `bg-amber-50`, `bg-slate-900`, etc.).
   - Use **semantic type roles** (`text-caption` 13px floor, `text-small` 14px, `text-body` 15px, `text-section` 17px, `text-headline` 20px, `text-title-sm` 22px, `text-title` 24px, `text-display-sm` 28px, `text-display` 32px; `eyebrow` for table headers/overlines).
   - Use **semantic colour tokens** from `frontend/src/index.css` (`bg-page`, `bg-surface`, `bg-surface-inset`, `bg-accent text-on-accent`, `text-text`, `text-text-secondary`, `text-text-muted`, `ring-border`, `bg-danger-bg text-danger-text`, `bg-success-bg text-success-text`, `bg-warning-bg text-warning-text`, `bg-ai-bg text-ai-text`).
   - Any **new semantic token** (e.g. directional `BUY` / `SELL` / `LOAN` badge tokens in §1.2) MUST be defined in BOTH `:root` (light) AND `[data-theme="dark"]` in `frontend/src/index.css`, exposed in `@theme inline`, and added to `PAIRS` in `frontend/src/test/designSystem.test.ts` so **4.5:1 contrast** is mechanically verified in both themes.
   - `brand-mark` teal stays restricted to `BRAND_MARK_FILES` (`TransferExLogo.tsx` and `Hero.tsx`).
3. **Enterprise product rules (`product-principles` & `RESPONSIVE.md`):**
   - **Full-app high-value actions always keep explicit confirmation dialogs.** Never replace the full-app Offer `Accept` confirm modal with a 1-click consumer undo toast (the 10s held-send is Lite-only, before the deal is created).
   - **One primary blue (`variant="primary"`) button per screen.** Top bars never have a solid blue button (`MarketActions` stays quiet/secondary).
   - **Never mislabel EUR Transfermarkt values as GBP (`£`).** `Player.market_value` is stored in `player.market_value_currency` (typically `EUR` from Transfermarkt), whereas TransferEx's own `price` / model value is in `GBP`. Keep currencies truthful!
   - **Keep `utils.ts`'s existing `formatCompact` (`£35M`, `£13.2M`, `£660K`)** — do not break `utils.test.ts` by forcing trailing `.0`. Apply `tabular-nums` on every financial figure, countdown, form score, and table number.
4. **Separate containers for frontend checks (`AGENTS.md`):**
   - Always run `tsc -b` and `vitest run` in **separate** Docker containers (combining them can OOM with exit 137).
5. **One commit per build step (§6)**, committed as `git -c user.name=Tatotatochiya -c user.email=aashishpradhan@outlook.com commit ...`. Do not push unless asked.

---

## 1. Design System Additions & Global Standards

### 1.1 Tabular Numerals & Formatting Consistency
- Ensure `tabular-nums` is applied on all financial amounts, budgets, wages, countdowns, form scores, and table metrics on every modified screen.
- Ensure backend compact money helpers (`backend/app/board/service.py::_money`, `backend/app/lite/service.py`, etc.) use capital `M` / `K` (`£35M`, `£660K`) matching `frontend/src/lib/utils.ts::formatCompact`.
- Dates displayed outside native `<input type="date">` always use `formatDate` / `formatDateTime` (`en-GB`, e.g. `19 Dec 2026`). Never render raw US `mm/dd/yyyy` display strings.

### 1.2 Directional Badge Tokens (`BUY`, `SELL`, `LOAN`)
Add semantic light + dark tokens to `frontend/src/index.css` (`@theme inline`, `:root`, `[data-theme="dark"]`) and verify 4.5:1 contrast in `frontend/src/test/designSystem.test.ts`:

| Token prefix | Meaning | Light (`bg` / `text` / `ring`) | Dark (`bg` / `text` / `ring`) |
|---|---|---|---|
| `dir-buy-*` | Incoming transfer / `BUY` | `#eff6ff` / `#1d4ed8` / `#bfdbfe` | `#172554` / `#93c5fd` / `#1e3a8a` |
| `dir-sell-*` | Outgoing transfer / `SELL` | `#fef3c7` / `#92400e` / `#fde68a` | `#451a03` / `#fcd34d` / `#78350f` |
| `dir-loan-*` | Loan transfer / `LOAN` | `#f5f3ff` / `#6d28d9` / `#ddd6fe` | `#2e1065` / `#c4b5fd` / `#4c1d95` |

Create a tiny shared component `frontend/src/components/transfer/DirectionBadge.tsx`:
- Props: `direction: "BUY" | "SELL" | "LOAN"`, optional `counterparty?: string | null`, optional `detail?: string | null`.
- Renders a compact `text-caption font-semibold` pill using `bg-dir-buy-bg text-dir-buy-text ring-1 ring-dir-buy-ring` (and matching `sell` / `loan` variants), e.g. `BUY ← Brentford`, `SELL → Tottenham`, `LOAN`.

---

## 2. Phase 1 (P0): Live Bugs & Data Consistency Fixes

### `P0-A` Fix Raw `PlayerPosition.DEF` Enum Serialization in Agent Portal
- **Files:**
  - `backend/app/mandates/router.py` (line ~56)
  - `backend/app/agents/router.py` (line ~64)
  - `backend/app/agents/service.py` (line ~258)
- **Bug:** All three use `str(player.position) if player.position else None`. In Python 3.12, `str(PlayerPosition.DEF)` produces `"PlayerPosition.DEF"` instead of `"DEF"`.
- **Fix:** Replace with `player.position.value if player.position else None` (or `getattr(p.position, "value", p.position)`).
- **Frontend check:** In `frontend/src/pages/agent/AgentDashboardPage.tsx` and `frontend/src/pages/agent/AgentClientPage.tsx`, render `player_position` with `<Badge variant={positionVariant(pos as PlayerPosition)}>` matching Club Portal pills (`GK`, `DEF`, `MID`, `FWD`).
- **Tests:** Add a regression test in `backend/tests/test_p0_agent_mandates.py` (or a new `tests/test_ui_ux_fixes.py`) asserting `player_position` on `/agents/me/players`, `/mandates/{id}`, and roster match candidates is `"DEF"` / `"MID"` / `"FWD"` / `"GK"`, never containing `"PlayerPosition."`.

### `P0-B` Hide Legacy Wage & Contract Rows on Permanent Club-to-Club Offers
- **Files:**
  - `frontend/src/components/offers/OfferTermsCard.tsx` (lines ~90–96)
  - `frontend/src/components/sales/BuyerOrderBook.tsx` (lines ~128–132)
  - `frontend/src/components/sales/SellerOrderBook.tsx` (lines ~130–134)
- **Bug:** Backend D2 already blocks `wage_weekly` and `contract_years` on new club-to-club offers/counters, but legacy/seeded permanent offers still render `Wage` and `Contract` rows in `OfferTermsCard` and both order-book rails — contradicting `CreateOfferPage`'s copy (*"Personal terms are agreed with the player in the Deal Room once a fee is agreed"*).
- **Fix:**
  - In `OfferTermsCard.tsx`: omit `Wage` and `Contract` rows when `offer.deal_type !== "LOAN"` (loans still show `Wage split` / `Loan duration`). Add a clean muted note at the bottom of terms for permanent offers: `"Personal terms (wages and contract length) are agreed with the player in the Deal Room once a fee is agreed."`
  - In `BuyerOrderBook.tsx` and `SellerOrderBook.tsx`: only show wage figures when `entry.deal_type === "LOAN"` (showing wage split % if present, never personal contract weekly wage on permanent bids).
- **Tests:** Update `OfferTermsCard` / `OfferStatusCard` / `OfferDetailPage` tests as needed to verify permanent offers do not render personal `Wage` or `Contract` rows.

### `P0-C` Canonical "Waiting on you" Counts & Lite Subtitle Math
- **Files:**
  - `backend/app/board/schemas.py` & `backend/app/board/service.py`
  - `backend/app/lite/service.py` (`_names` around line 125 & `home` subtitle around line 145)
  - `frontend/src/pages/board/BoardPage.tsx` & `frontend/src/components/board/types.ts`
- **Bug:**
  1. Dashboard, sidebar badge, and Lite count every distinct actionable item (e.g. `7` when one player has 2 incoming offers), whereas `BoardPage` counts cards (`6` players), creating an apparent `7` vs `6` discrepancy.
  2. Lite home subtitle uses `_names(waiting["club_names"])` (`"Chelsea, Newcastle and 4 more are waiting for you"` = 6 clubs when 7 items are waiting, or misleading when multiple items come from the same club).
- **Fix:**
  1. Add `your_move_items` (total individual actionable items across `top` + `other_items` where `whose_move == YOUR`) alongside `your_move` (cards) in `BoardResponse.counts` (defaulting to `your_move` for backward compatibility).
  2. On `BoardPage.tsx` header count: when `your_move_items != null && your_move_items !== your_move`, display `"{your_move_items} actions across {your_move} players waiting on you"` (otherwise `"{your_move} waiting on you"`), and show a crisp `"{1 + card.others} offers"` / `"{1 + card.others} items"` pill on multi-item cards.
  3. In `backend/app/lite/service.py`: pass total `count` into the subtitle helper so when `count > len(clubs)`, it reads e.g. `"Chelsea, Newcastle and 4 more clubs (7 items) are waiting for you."` (and when `count == len(clubs)`, `"Chelsea, Newcastle and 5 more are waiting for you."`). Never produce arithmetic that contradicts the badge number!
- **Tests:** Add backend unit test verifying `your_move_items` vs `your_move` on multi-offer players and Lite subtitle arithmetic.

### `P0-D` Finance Ledger Reconciliation Footer & Pending Counter Clarity
- **Files:**
  - `frontend/src/pages/club/FinancePage.tsx`
- **Issue:** `FinancePage` already reads `GET /clubs/me/commitments` (fixed in P1.5), which reflects actual `reserved_transfer_amount` + committed deals. However, there is no `Total` footer row in the commitments table for quick visual reconciliation, and when a seller counters higher than the buyer's reserved bid, finance leads want to see why the reserved figure matches their last bid rather than the seller's higher ask.
- **Fix:**
  - Add a bold `Total` summary footer row below the commitments table showing `Sum(Reserved)` + `Sum(Committed)` = `Total held` (`tabular-nums`), matching `finance.transfer_reserved + finance.transfer_committed` to the exact pound.
  - Show a subtle 1-line note under the table: `"Outgoing offers reserve your last bid amount until you counter higher or accept."`

### `P0-E` Currency Filter Clarity, Directional Copy & Demo Seed Polish
- **Files:**
  - `frontend/src/components/players/PlayerFilters.tsx` (line 221)
  - `frontend/src/pages/club/TeamPage.tsx` (line 190)
  - `backend/scripts/seed_demo.py` (if Arsenal demo wage budget is `50_000_000`) & `backend/app/demo/`
- **Fixes:**
  1. `PlayerFilters.tsx`: Label the Transfermarkt external-value filter honestly as `"Transfermarkt value (€ millions)"` (never mislabel EUR data as `£`) and make sure our GBP `"Price (£ millions)"` filter sits right above it as the primary GBP filter.
  2. `TeamPage.tsx:190`: Replace `"from the panel on the right"` with `"using the invite form"`.
  3. Check `backend/scripts/seed_demo.py` (or `reset_club_wages.py`) — if any seed sets a `£50M/wk` wage budget, cap seeded Premier League weekly wage budgets to realistic figures (~`£2.5M–£3.5M/wk`, or 30% above active squad payroll).

---

## 3. Phase 2 (P1): Mobile (`390px`), Tablet (`768px`) & `My Club` / `SquadTable` Overhaul

### `P1-A` Mobile Bottom Tab Bar & Clean Mobile App Header (`AppShell.tsx`)
- **Files:**
  - `frontend/src/components/layout/AppShell.tsx`
  - `frontend/src/components/layout/MobileBottomNav.tsx` (new)
  - `frontend/src/components/layout/MarketActions.tsx`
- **Bug:** Below `640px`, `AppShell` crams 7 items (`menu`, logo, waiting badge, `Players`, `Sell`, `Search`, `Bell`, `Avatar`) into a `375–390px` header.
- **Fix:**
  1. For signed-in **club** members (`isAuthenticated && userType === "CLUB" && hasClub`), render a fixed 5-item `<MobileBottomNav />` below `md:` (`< 768px`, `md:hidden`), height `60px` + `pb-[env(safe-area-inset-bottom)]`, `bg-surface border-t border-border`, 44px+ tap targets:
     - **Home** (`/dashboard`)
     - **Transfers** (`/board`, with `yourMoveCount` red badge when `> 0`)
     - **Market** (`/players/market`)
     - **Club** (`/club`)
     - **Ask** (`/ask`, in `text-ai-text` when active)
  2. Simplify `< 768px` top header in `AppShell.tsx`:
     - Left: Hamburger (`44×44`) + `<TransferExLogo size={20} />` (always full wordmark at `390px` now that `Players`/`Sell` aren't crowding it!).
     - Right: `<GlobalSearch />` (icon button) + `<NotificationBell size="touch" />` + `<Avatar />`.
     - Hide `<MarketActions compact />` below `md:` (`hidden md:flex lg:hidden`), keeping it on tablets (`768–1023px`) and full desktop (`≥ 1024px`).
  3. Add bottom padding `pb-20 md:pb-0` on `<main>` when `<MobileBottomNav />` is rendered (and ensure `CompareBar` / `PlayerActionBar` sit cleanly above it when present, or hide `MobileBottomNav` on routes with a dedicated sticky bottom action bar if needed — keep `PlayerMarketDetailPage`'s `bottomRoom` compatible!).
  4. On desktop top bar (`≥ 1024px`, `AppShell.tsx`):
     - Keep `Sell a player` quiet/secondary (NOT primary blue).
     - Remove redundant `Find players` from desktop `MarketActions` (already in the persistent sidebar under Market), and add a quiet **Lite mode** switcher button beside `Sell a player` + `GlobalSearch` (for eligible club roles), keeping `MarketActions.test.tsx` updated!

### `P1-B` Mobile Lite Mode Header & Un-Squished `LiteOffersPage` Cards
- **Files:**
  - `frontend/src/components/lite/LiteLayout.tsx`
  - `frontend/src/pages/lite/LiteOffersPage.tsx`
- **Fix:**
  1. In `LiteLayout.tsx`: below `sm:` (`< 640px`), render `<TransferExLogo size={24} markOnly />` (no wordmark truncation on 390px), keep `Home` (when not on `/lite`), keep `Full app` as a single-line `whitespace-nowrap` pill (`text-lite-caption`), and keep `<ProfileMenu />`. From `sm:` up, show full `<TransferExLogo size={24} />` + club name.
  2. In `LiteOffersPage.tsx`:
     - Remove the right-column `"Open →"` button below `sm:` (`hidden sm:flex`) so player names and club names never wrap vertically letter-by-letter on `390px` phones.
     - Structure each card cleanly for mobile:
       - **Row 1:** `<DirectionBadge />` / Kind pill + `"Your move"` / deadline pill on left, chevron `›` on right.
       - **Row 2:** Player photo (compact `h-11 w-11 sm:h-16 sm:w-16`) + Player Name · Counterparty on left, Amount (`tabular-nums font-extrabold`) right-aligned.
       - **Row 3:** Reason / next step sentence (`text-lite-caption sm:text-lite-body text-text-secondary`).
     - Whole card remains a single tappable `<Link>` with ≥ 64px height.

### `P1-C` `My Club` & `SquadTable` Laptop / Tablet / Mobile Redesign (CRITICAL!)
This directly resolves the user's feedback that `My Club` hides wages & valuations on smaller viewports and drops the rail on 13" laptops, while also fixing rival squads hiding public model values and contract dates:

- **Files:**
  - `frontend/src/pages/club/MyClubPage.tsx`
  - `frontend/src/components/players/SquadTable.tsx`
  - `frontend/src/components/clubs/ClubInfoPanel.tsx`
  - `frontend/src/pages/market/ClubDetailPage.tsx`
  - `frontend/src/pages/world/WorldTeamDetailPage.tsx`
- **Fixes:**
  1. **Mobile (`< 640px`) stacked cards in `SquadTable.tsx` (zero horizontal scroll!):**
     - Render the table grid from `md:` (`≥ 768px`) up, and render **stacked player cards** below `md:` (`< 768px`) grouped under the existing `<PositionBand />` headers:
       - **Row 1:** Avatar + `<PlayerLink />` + age/nationality on left; Form badge (`tabular-nums`) + Status / `Sell` / `InPlayLink` on right.
       - **Row 2 (own club — `showContractDetails=true`):** Compact 3-column metrics strip (`Contract` · `Wage/wk` · `Model / Yours` with tap-to-edit valuation button) — **all 4 key asset figures visible without swiping sideways!**
       - **Row 2 (other clubs / world teams — `showContractDetails=false`):** Compact 2-column strip (`Contract` · `Model value`).
  2. **Tablet (`768–1023px`) & Laptop (`1280px`) column fit in `SquadTable.tsx`:**
     - Combine `Model` and `Yours` into one tight `Valuation` column (showing `Yours` bold on top with gap `▲12%` and `Model £16M` muted underneath — or inline `£18M · Model £16M`), reducing `SQUAD_COLS` minimum width from `860px` to `~700px`!
     - Because the table now needs only `~700px`, `MyClubPage`'s main column (`flex-[999_1_680px]`) and right rail (`flex-[1_1_260px]`) **both fit side-by-side cleanly on a standard `1280px` laptop** (`680 + 24 + 260 = 964px ≤ 984px`) instead of dropping `Contract cliff`, `Wage bill by position`, and `Finances` below 30 squad rows!
  3. **Show public `Contract` expiry and `Model` valuation on OTHER clubs' & World Team squads (`showContractDetails=false`):**
     - `ClubDetailPage.tsx` and `WorldTeamDetailPage.tsx` ALREADY fetch `fairValues` via `GET /valuation/players` and pass them into `<SquadTable>`.
     - Update `SQUAD_COLS_PUBLIC` to show **Player · Contract · Model · Form · Status** (still strictly withholding private `Wage/wk` and internal `club_valuation`, which the API never returns for other clubs anyway!).
  4. **`MyClubPage.tsx` & `ClubInfoPanel.tsx` cleanup:**
     - Allow `can("MARKET_WRITE") || can("FINANCE_WRITE")` to edit `club_valuation` on `MyClubPage` (and verify backend `PATCH /clubs/me/players/{id}` allows `FINANCE_WRITE` for `club_valuation`-only edits, or keep `MARKET_WRITE` if backend requires it — check `backend/app/clubs/router.py` first and update backend permission cleanly if needed!).
     - Remove the duplicate blue `Buy a player` and `Sell a player` buttons from `MyClubPage`'s header (leaving **one** quiet primary action or relying on the top bar + row-level `Sell` + Listings tab `+ New listing`, respecting *"one primary blue button per screen"*).
     - In `ClubInfoPanel.tsx`: remove emojis (`🏆`, `📍`, `🌍`, `👥`, `🏷️`, `📅`, `🔖`) and remove the vestigial `"Buying & Selling"` (`club.role`) row — match the clean enterprise typography used everywhere else.

### `P1-D` Remaining Mobile Table-to-Card & Auto-List Upgrades
- **Files:**
  - `frontend/src/components/players/ledger/SeasonLedger.tsx` (below `sm:`, render competition summary cards showing Competition + Rating badge on Row 1 and 4-cell mini-grid `Apps | Min | G/A | G+A/90` on Row 2; keep table from `sm:` up).
  - `frontend/src/pages/transfers/TransferActivityPage.tsx` (switch raw `<table>` in `FeedTab` to `<ResponsiveTable>` with stacked mobile transfer cards: Player + Pos + Fee on Row 1; Seller → Buyer + DealType badge + Date on Row 2).
  - `frontend/src/pages/agent/AgentPipelinePage.tsx`:
    - Auto-default view mode to `"list"` when viewport `< 768px` (using `useMediaQuery("(min-width: 768px)")`), with horizontally scrollable stage-filter chips (`All`, `Negotiation`, `Personal terms`, `Paperwork`, `Confirmed`) so nothing pushes off-screen on 390px phones.
    - Convert the commissions `<table>` to `<ResponsiveTable>` with mobile cards.
  - `frontend/src/pages/admin/AdminUsersPage.tsx` (stack `Last active` below email on `< sm:` so long emails never collide with timestamps), `AdminDealsPage.tsx`, and `AdminJobsPage.tsx` (use `<ResponsiveTable>` or mobile cards so fees/schedules never clip at `390px`).
  - Add smooth horizontal scroll styling (`overflow-x-auto`) with proper padding on tab/chip bars in `PlayerMarketPage`, `MyClubPage`, `ClubDetailPage`, and `NotificationsPage` so labels never clip mid-word.

---

## 4. Phase 3 (P2): Trading-Desk Polish & High-Signal Screens

### `P2-A` Add Directional `BUY` / `SELL` / `LOAN` Badges Across Transfer Queues
- **Files:**
  - `frontend/src/components/dashboard/YourTransfersCard.tsx`
  - `frontend/src/components/board/BoardColumns.tsx` & `TransferRow.tsx`
  - `frontend/src/pages/board/BoardHistoryPage.tsx`
  - `frontend/src/pages/deadline/DeadlinePage.tsx`
  - `frontend/src/pages/lite/LiteOffersPage.tsx`
- **Fix:** Replace plain neutral `Buying` / `Selling` pills with `<DirectionBadge direction={...} counterparty={...} />` using the new accessible `dir-buy-*` / `dir-sell-*` / `dir-loan-*` tokens so sporting directors separate cash outflows from inflows instantly.

### `P2-B` Port Live "What this does to your money" Budget Impact Widget into Full App Offer Flows
- **Files:**
  - `frontend/src/components/offers/BudgetImpactCard.tsx` (new, reusable across `OfferDetailPage` & `CreateOfferPage`)
  - `frontend/src/pages/offers/OfferDetailPage.tsx`
  - `frontend/src/pages/offers/CreateOfferPage.tsx`
  - `frontend/src/components/offers/CounterForm.tsx`
- **Behaviour:**
  - Reads the club's live `finance` from `["clubs", "me"]` (already cached!) and `approval_threshold`.
  - Shows:
    - **Transfer budget free:** `£171M → £206M` (with signed delta `+£35M on completion` in `text-success-text` for sales, or `-£29M` in `text-text` / `text-danger-text` if over budget for buys).
    - **Weekly wage room impact** (for sales where player's contract wage is known to the selling club, or loan wage share).
    - **Approval status:** `"Within your authority"` vs `"Will go to approval"` (when buyer amount ≥ `approval_threshold` or over remaining budget).
  - **Live recalculation:** On `OfferDetailPage`, switching to Counter or typing a counter fee immediately recalculates projected budget & approval status in real time. On `CreateOfferPage`, typing the offer fee updates the card live.
  - **Never changes confirmation safety:** Full-app `Accept` still goes through the existing explicit confirmation dialog!

### `P2-C` Proportional Price Rail with Model Valuation Anchor (`OfferStanding.tsx`)
- **Files:**
  - `frontend/src/components/offers/OfferStanding.tsx`
  - `frontend/src/pages/offers/OfferDetailPage.tsx` (pass `fairValue` signal into `OfferStanding`)
- **Fix:** Upgrade `OfferStanding` so when a permanent transfer fee is being negotiated and a `fairValue` signal exists, it renders a clean proportional horizontal spectrum showing:
  - Subtle shaded model confidence range (`fair_value_low` – `fair_value_high`)
  - Vertical dashed **Model value** anchor (`Model £34M`)
  - Plotted nodes for `Opening bid`, `Current offer` (highlighted), and `Asking price` / `Counter`
  - Explicit spread badge (`+2.9% vs model`, side-aware colour matching `FairValueBadge` from P3.2)
  - Gracefully falls back to the existing round list when no model valuation exists or on loans/£0 offers.

### `P2-D` Compress Empty Player Profile Facts & Promote Valuation Range + AI Fit
- **Files:**
  - `frontend/src/components/players/ledger/FactsStrip.tsx`
  - `frontend/src/pages/market/PlayerMarketDetailPage.tsx`
- **Fix:**
  1. In `FactsStrip.tsx`:
     - Any optional attribute with no data (`Last transfer` when null, `Market value` when null, `Wage` when `"Not public"`, `Release clause` when null) is **not** given a full empty KPI cell.
     - Instead, collapse all unknown/empty items into a single compact muted metadata line below the strip (e.g. `"Wage: Not public · Release clause: None on record · Last transfer: No fee on record"`).
     - Keep populated high-signal cells (`Model value` with visual low–mid–high range bar + active offer pin if viewer has an offer, `Contract` with expiry urgency colour, `Form`, and `Club valuation` for own club) prominent and uncluttered.
  2. On `PlayerMarketDetailPage.tsx`, ensure `PlayerFitCard` sits high in the right column (above secondary blocks) for club viewers so it is visible near the fold on desktop.

### `P2-E` Browse Players Default Sort & Card Clarity
- **Files:**
  - `frontend/src/components/players/PlayerFilters.tsx`
  - `frontend/src/pages/market/PlayerMarketPage.tsx`
  - `frontend/src/components/players/PlayerCard.tsx`
- **Fix:**
  1. Change `DEFAULT_PLAYER_FILTERS` from `sort_by: "name", sort_dir: "asc"` to `sort_by: "price", sort_dir: "desc"` (highest model/asking value first — check `backend/app/players/service.py` to confirm `sort_by="price"&sort_dir="desc"` handles `NULLS LAST` cleanly on Postgres & SQLite!).
  2. In `PlayerCard.tsx`: show an explicit `"Form"` prefix beside the numeric form score (e.g. `Form 49`) on desktop cards so bare numbers aren't ambiguous, matching mobile rows.

### `P2-F` Deal Room Action Hierarchy & Decline Scope Clarification
- **Files:**
  - `frontend/src/components/deals/DealStatusCard.tsx` & `AgentNegotiationWorkspace.tsx` (check exact button styling)
- **Fix:**
  - Ensure strict hierarchy: Primary filled blue (`variant="primary"`) for `Accept` / primary progression; Secondary white outline (`variant="secondary"`) for `Counter`; subtle danger ghost (`variant="ghost"` with `text-danger-text`) for `Decline` / `Reject`.
  - Add a 1-line clarifying helper caption next to `Decline` in agent commission negotiation (e.g. `"Declining rejects this commission proposal without collapsing the club transfer"` vs collapsing the deal).

---

## 5. Phase 4 (P3): Workflow & Information Architecture Upgrades

### `P3-A` Inline-Editable Bulk `SquadCheckPage` & Promoted Onboarding Banner
- **Files:**
  - `frontend/src/pages/club/SquadCheckPage.tsx`
  - `frontend/src/pages/dashboard/DashboardPage.tsx` & `frontend/src/components/dashboard/SetupLine.tsx`
- **Fix:**
  1. Redesign `SquadCheckPage.tsx` into an **inline-editable spreadsheet grid** on desktop (`≥ 768px`) and stacked inline-editable cards on mobile (`< 768px`):
     - Columns: `Player` (with position pill + model value hint) | `Contract expiry` (`<input type="date">`) | `Wage/wk (£)` (`<CurrencyInput>`) | `Your valuation (£)` (`<CurrencyInput>`) | `Confirm` button (or `Confirmed` green badge).
     - Each row keeps local draft state and calls the existing `POST /clubs/me/squad-check/{player_id}/confirm` endpoint on `Confirm` (or `Enter`), plus a top `"Confirm filled rows"` bulk button that submits all ready unconfirmed rows sequentially with live progress count!
     - Remove duplicate `"No contract on TransferEx"` repetition (show once as a clean status dot/badge).
  2. On `DashboardPage.tsx`: move `<SetupLine />` from the bottom of the page up into a sleek, dismissible (session/localStorage) top banner right below `<ClubBand />` when setup is incomplete, linking straight to `/club/squad-check`.

### `P3-B` Listings Filter Bar & Shortlists Polish
- **Files:**
  - `frontend/src/pages/market/SaleListPage.tsx`
  - `frontend/src/pages/scouting/ShortlistListPage.tsx`
  - `frontend/src/pages/scouting/ShortlistDetailPage.tsx`
- **Fix:**
  1. `SaleListPage.tsx`: Add a compact filter/sort toolbar (`All positions`, `Transfer / Loan`, `Sort: Closing soon / Asking price`) and add a clear tooltip (or remove) any unexplained mini icon on `SaleCard`.
  2. `ShortlistListPage.tsx`: Move the exposed `Delete` button on each shortlist card into a `<MoreMenu>` (`⋯`) with confirmation so users can't accidentally hit Delete while opening a shortlist.
  3. `ShortlistDetailPage.tsx`: Batch-fetch `GET /valuation/players` (`fairValues`) for shortlisted players and display model valuation in the `Market value` column whenever `player.market_value` is null; add a quick `"View / Offer"` link on each row.

### `P3-C` Agent Portal Deduplication & Commission Rounding
- **Files:**
  - `frontend/src/pages/agent/AgentDashboardPage.tsx`
  - `frontend/src/pages/agent/AgentPipelinePage.tsx`
- **Fix:**
  1. Dedicate `AgentPipelinePage` to **Active Deals & Commissions**; format commission amounts with 2 decimals when in millions (e.g. `£1.68M + £1.47M = £3.15M` — or full `formatCurrency` in table rows) so row sums match the KPI total visually.
  2. Dedicate `AgentDashboardPage` to **Client Mandates & Intelligence**: replace the duplicated full deal-pipeline block with a compact 1-line summary banner (`"2 active deals in Pipeline →"`), keep `Client Intelligence`, and hide the `Deadline` column in `WaitingOnYouBand` when all rows have null deadlines (or display actual deal expiry dates).

### `P3-D` Grouped Collapsible Admin Sidebar
- **Files:**
  - `frontend/src/pages/admin/AdminLayout.tsx`
  - `frontend/src/components/layout/Sidebar.tsx` (verify `STAFF_GROUPS` stays aligned)
- **Fix:** Group the flat 21-item `NAV_LINKS` list in `AdminLayout.tsx` into 4 clean collapsible groups (dropping raw emojis in favour of clean `<Icon />` or text labels):
  1. **Overview & Marketplace:** Overview, Sales, Deals, Offers, Contact requests
  2. **Directory:** Users, Clubs, Players, Real-world moves, Bring them in, Demo
  3. **Operations:** Verification, Transfer windows, Audit log, Import
  4. **System:** Health, Jobs, Errors, Analytics, AI, Vendor sync

---

## 6. Build Steps (One Commit Per Step)

Follow these 6 steps strictly in order on branch `ui-ux-overhaul`:

### Step 1 — Phase 1 (P0) Live bugs & data consistency
- Fix `PlayerPosition` `.value` serialization (`mandates/router.py`, `agents/router.py`, `agents/service.py`) + agent position badges.
- Hide legacy personal-term wage/contract rows on non-loan offers (`OfferTermsCard`, `BuyerOrderBook`, `SellerOrderBook`).
- Reconcile canonical "Waiting on you" counts (`board/service.py`, `BoardPage.tsx`, `lite/service.py`).
- Add Finance commitments Total footer row + pending-counter note (`FinancePage.tsx`).
- Fix `PlayerFilters.tsx` Transfermarkt `€` label + `TeamPage.tsx` directional copy + backend compact money `M`/`K`.
- Add/update backend & frontend tests; run related pytest + `tsc -b` + Vitest (separate containers).
- Commit: `"Fix P0 UI/UX bugs: agent enum badges, legacy offer wages, waiting counts & finance totals"`.

### Step 2 — Phase 2a (P1) Mobile bottom nav, clean headers & Lite mobile cards
- Add `MobileBottomNav.tsx` and simplify `AppShell.tsx` mobile top bar + desktop top bar (`MarketActions`).
- Fix `LiteLayout.tsx` mobile `markOnly` header + `LiteOffersPage.tsx` full-width tappable cards.
- Add semantic `dir-buy-*` / `dir-sell-*` / `dir-loan-*` tokens in `index.css` + contrast pairs in `designSystem.test.ts` + `DirectionBadge.tsx`.
- Run `tsc -b` + Vitest (`Sidebar.test.tsx`, `MarketActions.test.tsx`, `LiteLayout.test.tsx`, `designSystem.test.ts`).
- Commit: `"P1 mobile shell: bottom tab bar, clean mobile/Lite headers & directional badge tokens"`.

### Step 3 — Phase 2b (P1) `My Club`, `SquadTable` & app-wide responsive tables
- Redesign `SquadTable.tsx` (mobile cards with Contract/Wage/Model/Yours, compact desktop `Valuation` cell so table + rail fit 1280px, public Contract + Model on other clubs' & world teams' squads).
- Clean up `MyClubPage.tsx` (remove duplicate primary Buy/Sell buttons, allow `FINANCE_WRITE` valuation edits if supported, fit rail at 1280px) & `ClubInfoPanel.tsx` (remove emojis & vestigial `club.role`).
- Convert `SeasonLedger.tsx`, `TransferActivityPage.tsx`, `AgentPipelinePage.tsx` (auto-List + stage chips `<768px`), and Admin tables (`AdminUsersPage`, `AdminDealsPage`, `AdminJobsPage`) to mobile-safe responsive layouts.
- Run `tsc -b` + Vitest (`SquadTable.test.tsx`, `designSystem.test.ts`, plus full suite check).
- Commit: `"P1 responsive tables: My Club SquadTable redesign & mobile cards across app"`.

### Step 4 — Phase 3 (P2) Trading-desk polish
- Roll out `<DirectionBadge />` across Dashboard, Transfers Board, Board History, Deadline Day, and Lite Offers.
- Build `BudgetImpactCard.tsx` and integrate live recalculation into `OfferDetailPage`, `CounterForm`, and `CreateOfferPage` (preserving explicit confirmation dialogs).
- Upgrade `OfferStanding.tsx` with proportional Model Valuation Anchor rail.
- Compress empty facts in `FactsStrip.tsx` & promote Valuation Range + AI Fit on `PlayerMarketDetailPage.tsx`.
- Change `PlayerMarketPage` default sort to `price` `desc` (`NULLS LAST`) + add explicit `Form` label on `PlayerCard.tsx`.
- Polish Deal Room button hierarchy & decline-scope helper copy.
- Run `tsc -b` + Vitest (including `OfferDetailPage.test.tsx`, `OfferStatusCard.test.tsx`, `FactsStrip.test.tsx`, `PlayerCard.test.tsx`, `DealDetailPage.test.tsx`, `designSystem.test.ts`) + backend test if `sort_by=price` nulls ordering needed a backend tweak.
- Commit: `"P2 exchange polish: live budget impact, valuation anchor rail, player hero & BUY/SELL badges"`.

### Step 5 — Phase 4 (P3) Workflow & IA upgrades
- Convert `SquadCheckPage.tsx` to an inline-editable bulk grid + promote dismissible `SetupLine` banner on `DashboardPage.tsx`.
- Add filter/sort bar to `SaleListPage.tsx`; move shortlist `Delete` into `<MoreMenu>` on `ShortlistListPage.tsx`; populate model valuations on `ShortlistDetailPage.tsx`.
- Deduplicate `AgentDashboardPage.tsx` vs `AgentPipelinePage.tsx` and reconcile commission rounding.
- Group `AdminLayout.tsx` sidebar into 4 collapsible sections without raw emojis.
- Run `tsc -b` + full `vitest run` (in separate containers).
- Commit: `"P3 workflows: inline bulk Squad Check, shortlists/listings polish, agent dedup & grouped admin nav"`.

### Step 6 — Sync docs & rebuild local Docker
- Update `docs/CHANGELOG.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/SESSION_HANDOVER.md`, and mark this spec `Implemented`.
- Commit: `"Docs: sync UI/UX overhaul and responsive fixes"`.
- Rebuild & restart local Docker (`docker compose up -d --build frontend` + ensure `api` picks up backend fixes).

---

## 7. Verification & Acceptance Checklist

- [ ] **Brand integrity:** Zero occurrences of `TransferX` introduced anywhere; marketing page remains the 6-section PR #113 design.
- [ ] **Zero raw enum/copy leaks:**
  - Agent portal responses never return `PlayerPosition.*`.
  - Permanent club-to-club offers & order books never render personal-term wages or contract years.
  - `TeamPage` no longer says `"from the panel on the right"`.
  - Transfermarkt external values remain honestly labelled in `€`, GBP prices in `£`.
- [ ] **Math reconciliation:**
  - `FinancePage` commitments table has a `Total` footer matching `transfer_reserved + transfer_committed`.
  - Dashboard / Sidebar / Board (`X actions · Y players`) / Lite waiting counts & subtitles reconcile mathematically.
  - Agent Pipeline commission rows reconcile cleanly to the KPI total.
- [ ] **Responsive & Design System:**
  - `tsc -b` exits 0.
  - Full `vitest run` passes 100% including `designSystem.test.ts` with `design allowlist: 0 files {}` and 4.5:1 light + dark contrast on all new `dir-*` tokens.
  - At `390px`: zero horizontal page overflow across Dashboard, Board, My Club Squad, Player Profile, Offer Room, Lite Offers, Recent Transfers, Agent Pipeline, and Admin tables.
  - At `1280px`: `My Club` SquadTable and right rail sit cleanly side by side without dropping the rail below the squad.
- [ ] **Backend pytest:** All modified/related backend suites pass.
- [ ] **Local Docker:** Rebuilt and serving updated app at `http://localhost:5173` and API at `http://localhost:8001`.
