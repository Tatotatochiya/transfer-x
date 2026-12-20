---
title: "Brand Unification (TransferEx) & Enterprise Marketing Page Tightening"
last_updated: 2026-12-20
status: Implemented 2026-12-20
owner: "TODO — assign a Product Owner"
---

# Brand Unification (TransferEx) & Enterprise Marketing Page Tightening

**Target branch:** `brand-unification-and-marketing` (branched from latest `origin/main` after PR #112).

**Goal:**
1. **Unify every user-facing surface under one brand: `TransferEx`** — replacing the legacy `TransferX` name and blue lightning-bolt icon across the full portal, Lite mode, auth screens, browser/PWA metadata, emails, push notifications, AI copy, exports, and docs.
2. **Tighten the public marketing page (`/`, `/welcome`) from 10 repetitive sections into 6 high-level, enterprise-grade sections** — visually seamless with the signed-in portal, focused on institutional trust and outcomes, without exposing an exhaustive 12-feature blueprint or internal deal-room choreography to competitors, and without repeating previews or value strips.

---

## 0. Before you start

1. Follow `AGENTS.md` and `session-lifecycle`:
   - Read `docs/PRODUCT_SPEC.md`, `docs/SESSION_HANDOVER.md`, `docs/design-system/TOKENS.md`, and `docs/design-system/RESPONSIVE.md`.
   - Start from an up-to-date `main`:
     ```bash
     git fetch origin
     git checkout -b brand-unification-and-marketing origin/main
     ```
2. **Design-system guard (`frontend/src/test/designSystem.test.ts`) is non-negotiable:**
   - Zero raw Tailwind text sizes (`text-xs`, `text-sm`, `text-lg`, `text-[14px]`, etc.) — use semantic type roles (`text-caption`, `text-small`, `text-body`, `text-section`, `text-headline`, `text-title`, `text-title-sm`, `text-display`, `text-display-sm`, `text-hero*`, `text-lead`).
   - Zero `uppercase` classes outside `eyebrow`.
   - Zero colour-opacity tints (e.g. `bg-accent/10`).
   - Zero `font-extrabold` / `font-black` outside `src/pages/lite/` and `src/components/lite/`.
   - Zero `bg-accent text-white` pairs (use `text-on-accent`).
   - **`brand-mark` colour rule:** `text-brand-mark` / `bg-brand-mark` / `fill-brand-mark` / `--color-brand-mark` may ONLY appear in files listed in `BRAND_MARK_FILES` inside `frontend/src/test/designSystem.test.ts`. Importing `<TransferExLogo />` anywhere is always valid because `brand-mark` lives inside `TransferExLogo.tsx`.
   - Keep `design allowlist: 0 files {}`.
3. **Container memory rule (`AGENTS.md`):** Always run frontend `tsc -b` and `vitest run` in **separate** Docker containers (running both in one container can OOM with exit 137).
4. **Build in the exact order of §4, one commit per step.** Commit as `git -c user.name=Tatotatochiya -c user.email=aashishpradhan@outlook.com commit ...`. Do not push unless asked.

---

## 1. Scope & Non-Goals (Do NOT Break Existing State)

| Change (`TransferX` → `TransferEx`) | Keep unchanged (technical/internal identifiers) |
|---|---|
| All visible UI logos, wordmarks, favicons, PWA app name & icons | `localStorage` keys (`transferx-theme`, `transferx-board-side`, etc.) — changing these resets users' saved preferences |
| All visible frontend UI strings (copy, labels, aria-labels, tooltips, placeholders, toasts, titles) | Environment variable names & DB defaults in `backend/app/config.py` (`postgres_db`, `postgres_user`, `transferx_enable_anti_sniping`, `transferx_sniping_*`, `transferx_bid_rate`, `transferx_deal_fees_enabled`, `smtp_from_email`) |
| All user-facing backend strings (emails, email subjects, `smtp_from_name`, push payloads, digests, AI system prompts & answers, API error messages, Excel export default title/filename `transferex.xlsx`, FastAPI app `title="TransferEx API"`) | API JSON field names & enum/case strings that act as wire contracts (e.g. `on_transferx` in `backend/app/world/schemas.py`, `behind_transferx` / `transferx_move` in `backend/app/players/real_world.py` & `RealWorldMoveBanner.tsx`) |
| Public marketing page layout, sections, copy, and previews | Git repo name, Docker container/volume names, Alembic revision history, existing seed emails (`*@transferx.com`) |
| Core product docs (`PRODUCT_SPEC.md`, `CHANGELOG.md`, `IMPLEMENTATION_STATUS.md`, `SESSION_HANDOVER.md`, `marketing-page/README.md`) | Historical ADRs and older archived specs (only update active core docs) |

---

## 2. Part 1 — Brand Unification (`TransferX` → `TransferEx`)

### 2.1 Visual Identity: Replace Blue Bolt + `TransferX` with `<TransferExLogo />`

Reuse [TransferExLogo.tsx](file:///home/aashish/PycharmProjects/transfer-x/frontend/src/components/brand/TransferExLogo.tsx) everywhere — do not invent a second logo component.

First, check `TransferExLogo.tsx` size prop:
- Currently accepts `size?: 24 | 26 | 28 | 30`.
- Extend `size` to `20 | 22 | 24 | 26 | 28 | 30` if needed so compact bars (e.g. 52px sidebar header, 56px mobile header) look crisp and balanced without crowding.

Update every shell and auth screen:

1. **Desktop & drawer sidebar — `frontend/src/components/layout/Sidebar.tsx`** (around lines 476–483):
   - Replace the blue `bg-accent` bolt tile + `"TransferX"` text with:
     ```tsx
     <Link to="/" aria-label="TransferEx home" className={`flex-1 min-w-0 rounded no-underline ${FOCUS}`}>
       <TransferExLogo size={22} />
     </Link>
     ```
   - Keep `<NotificationBell />` right-aligned in the 52px header bar.
   - Verify no horizontal overflow inside the `232px` desktop sidebar.

2. **Mobile & tablet top app bar — `frontend/src/components/layout/AppShell.tsx`** (around line 73):
   - Replace `<span className="hidden text-body font-bold text-text shrink-0 min-[400px]:inline">TransferX</span>` with:
     - On `≥ 400px` (`min-[400px]:inline-flex`): `<TransferExLogo size={20} />` (or `markOnly` below `400px` so the brand mark is still visible on 375px phones without crowding the bar!).
     - Ensure `aria-label` is not duplicated if inside a non-link span (note `TransferExLogo` already has `role="img" aria-label="TransferEx"`).

3. **Lite mode shell — `frontend/src/components/lite/LiteLayout.tsx`** (around lines 52–59):
   - Replace the blue bolt tile + `<span className="text-lite-body font-extrabold text-text">TransferX</span>` with `<TransferExLogo size={24} />` inside `<Link to="/lite" aria-label="TransferEx Lite home" ...>`.
   - Keep the club name (`identity.name`) beside it on `sm:inline` with a subtle muted separator if helpful.
   - Remember: Lite scales root `font-size` (`text_scale`). Because `TransferExLogo` uses inline `px` for `width`/`height`/`fontSize`, it will stay clean and proportional in the header.

4. **All 7 auth pages — `frontend/src/pages/auth/`**:
   - `LoginPage.tsx`
   - `RegisterPage.tsx`
   - `AcceptInvitePage.tsx`
   - `ForgotPasswordPage.tsx`
   - `ResetPasswordPage.tsx`
   - `JoinClubPage.tsx`
   - `JoinPlayerPage.tsx`
   - In every one of these 7 files, replace the centered blue `<Icon name="bolt" ... />` + `<p className="text-caption font-semibold text-accent">TransferX</p>` block with `<TransferExLogo size={28} />` (wrapped in a `<Link to="/welcome">` or centered `<div>` so users can also return to the marketing page cleanly from Login/Register).
   - Remove unused `Icon` imports where `bolt` was the only icon used.

### 2.2 Browser Metadata, Favicon & PWA Assets

1. **`frontend/index.html`:**
   - `<link rel="icon" type="image/svg+xml" href="/transferex-mark.svg" />` (replacing `/tx.svg`; `transferex-mark.svg` already exists in `frontend/public/`).
   - `<meta name="apple-mobile-web-app-title" content="TransferEx" />`
   - `<title>TransferEx</title>`
   - Update the HTML comment referencing Q3 / TransferX.
   - **Keep** `localStorage.getItem("transferx-theme")` unchanged!

2. **`frontend/public/manifest.webmanifest`:**
   - `"name": "TransferEx"`
   - `"short_name": "TransferEx"`

3. **`frontend/public/sw.js`:**
   - Update the top comment from `TransferX` → `TransferEx`.

4. **PWA PNG icons (`frontend/public/apple-touch-icon.png`, `frontend/public/icons/icon-192.png`, `frontend/public/icons/icon-512.png`, `frontend/public/icons/maskable-512.png`, `frontend/public/icons/badge-72.png`):**
   - Regenerate these PNGs cleanly from the `TransferEx` `⇄` mark geometry in `frontend/public/transferex-mark.svg` (`#14171f` upper arrow + `#0b7a69` lower arrow on `#ffffff` background, with safe padding — ~20% margin on `icon-*`/`apple-touch-icon`, ~30% safe-zone margin on `maskable-512.png`, and monochrome white silhouette on transparent for `badge-72.png`).
   - Generate via a short Python script using `Pillow` (`PIL.Image` + `PIL.ImageDraw` polygon drawing matching the exact 50×40 SVG coordinates) inside the `api` container or host Python so no extra npm dependencies are introduced. Do **not** leave the generated script in the repo (put any scratch script in `/tmp` or delete after generating).
   - Keep `frontend/public/tx.svg` or update it to match `transferex-mark.svg` so any bookmarked/cached favicon URL never 404s.

### 2.3 Frontend User-Facing Copy Unification

Audit and replace every **user-facing** `TransferX` string with `TransferEx` across all frontend files (78 non-test files identified via `grep -rli transferx frontend/src/`). Key patterns:

| Old string | New string |
|---|---|
| `Ask TransferX` | `Ask TransferEx` |
| `TransferX staff` | `TransferEx staff` |
| `on TransferX` / `On TransferX` / `Buyable on TransferX` / `Not on TransferX` | `on TransferEx` / `On TransferEx` / `Buyable on TransferEx` / `Not on TransferEx` |
| `TransferX Lite` | `TransferEx Lite` |
| `TransferX account` / `TransferX team` | `TransferEx account` / `TransferEx team` |
| `Add TransferX to your Home Screen` | `Add TransferEx to your Home Screen` |
| `View in TransferX` / `Open TransferX` | `View in TransferEx` / `Open TransferEx` |

**Files requiring special care (keep internal identifiers intact!):**
- `frontend/src/components/players/RealWorldMoveBanner.tsx`: keep `move.case === "behind_transferx"` and `move.transferx_move` wire keys untouched; update visible text `"On TransferEx..."`, `"TransferEx staff..."`, `"after his TransferEx move"`.
- `frontend/src/pages/admin/AdminBringInPage.tsx` & `frontend/src/types/api.ts`: keep `on_transferx` wire field untouched; update visible copy `"on TransferEx"`.
- `frontend/src/context/ThemeContext.tsx`, `frontend/src/pages/board/BoardPage.tsx`, `frontend/src/store/auth.ts`, `frontend/src/store/preferences.ts`: keep `localStorage` keys (`transferx-theme`, `transferx-board-side`, etc.) untouched!
- `frontend/src/pages/ask/AskPage.tsx` & `frontend/src/pages/lite/LiteAskPage.tsx`: update visible headings, labels, placeholders, and external-LLM disclosure copy to `TransferEx`.
- `frontend/src/components/marketing/content.ts`: remove the stale `// §16 #1: the portal is still TransferX` comment.

Update matching frontend test assertions across the ~18 frontend test files referencing `TransferX` (e.g. `Sidebar.test.tsx`, `AskAboutButton.test.tsx`, `activeFilterChips.test.ts`, `PushSettingsCard.test.tsx`, `PushSoftAsk.test.tsx`, `RealWorldMoveBanner.test.tsx`, `PlayerMarketDetailPage.test.tsx`, `AdminBringInPage.test.tsx`, `AdminAuditLogPage.test.tsx`, `LiteBuyPage.test.tsx`, `ForYouCard.test.tsx`, `playerSituation.test.ts`, etc.).

### 2.4 Backend User-Facing Copy Unification

Update every **user-facing** `TransferX` string in `backend/app/` to `TransferEx`:

1. **App & config:**
   - `backend/app/main.py`: `title="TransferEx API"`.
   - `backend/app/config.py`: `smtp_from_name: str = "TransferEx"` (leave `postgres_db`, `postgres_user`, `smtp_from_email`, and `transferx_*` env fields untouched).
2. **Emails, digests & push notifications:**
   - `backend/app/notifications/email.py`: header wordmark (`TransferEx`, using `#0b7a69` or `#14171f` + `#0b7a69` for `Ex` so emails match the brand!), CTA `"View in TransferEx"`, footer `"TransferEx notification preferences"`, all invitation/reset/notification subjects (`"TransferEx — ..."`), and body copy.
   - `backend/app/notifications/digest.py`: subject `"… waiting on you — TransferEx"` and body copy.
   - `backend/app/notifications/push.py`: test push copy `"This is how TransferEx will reach you on this device."` and any visible push titles/bodies.
   - `backend/app/notifications/tiers.py`: `HIDDEN_BODY = "Open TransferEx to see the details."`
   - `backend/app/lite/email_actions.py`: any email/decision copy referencing `TransferX`.
3. **AI assistant, analyst & exports:**
   - `backend/app/ai/prompts.py`: system prompts identifying the assistant as `TransferEx`.
   - `backend/app/ai/assist.py`: user-facing answers, fallback strings (`"TransferEx"`, `"on TransferEx"`, `"No club on TransferEx..."`).
   - `backend/app/ai/analyst/agent.py`, `tools.py`, `tools_b.py`: system instructions and user-facing strings.
   - `backend/app/ai/schemas.py` & `backend/app/ai/router.py`: Excel export default title `"TransferEx"`, sheet title `"TransferEx"`, default filename `"transferex.xlsx"`.
4. **Auth, privacy, sales, deals, world, clubs, admin, players:**
   - `backend/app/auth/router.py`, `service.py`, `privacy.py`: registration refusal messages, `READ_ONLY_DETAIL`, GDPR export `"about"` & account-close messages.
   - `backend/app/sales/service.py`, `backend/app/world/bring_in.py`, `backend/app/admin/deal_tools.py`, `backend/app/players/router.py`, `backend/app/clubs/service.py`, `backend/app/lite/service.py`, `backend/app/deals/service.py`, `backend/app/demo/service.py`, `backend/app/demo/router.py`, `backend/app/reminders/service.py`: user-facing error details, notification texts, and audit descriptions.
   - **Keep wire fields untouched:** `on_transferx`, `behind_transferx`, `transferx_move`.
5. **Backend tests:**
   - Update assertions in `backend/tests/` that check exact user-facing strings containing `"TransferX"` (e.g. `test_push_copy.py`, `test_push.py`, `test_privacy.py`, `test_bring_in.py`, `test_club_invitations.py`, `test_player_invitations.py`, `test_ai_assist.py`, `test_ask_grounding.py`, `test_admin_deal_tools.py`, `test_lite_ask.py`, `test_p0_agent_mandates.py`, etc.).

---

## 3. Part 2 — Enterprise Marketing Page Tightening (10 Sections → 6 Sections)

### 3.1 Product & Design Principles

1. **Enterprise B2B positioning, not a public feature spec:**
   - Busy Sporting Directors, CEOs, Finance Directors, and FIFA-licensed agents scan the homepage in 30–60 seconds to answer four questions: *What is this? Can we trust it? Is it built for us? How do we see it?*
   - **Do NOT** list a 12-card inventory of every internal feature (Lite mode, quiet hours, deadline-day timers, AI scout reports, daily briefings, exact natural-language prompts) or publish the full 6-step internal deal-room state machine. Save detailed product choreography for the booked demo.
2. **Zero repetition:**
   - `OrderBookPreview` appears **once** (in the Hero) — never repeated in a second section.
   - Generic corporate values (*Integrity, Transparency, Efficiency, Innovation, Community*) are **removed** from the Hero band, Vision band, and Footer, replaced by concrete institutional trust pillars right below the Hero.
3. **Confidentiality accuracy:**
   - Never imply on the marketing page that one club's internal valuation or private figures are visible to another club (removes the misleading `AskPreview` line *"his club has him valued below your limit"*).
   - Every claim on the page must be true of the product today (e.g. listings and transfer activity are members-only, club & agent onboarding is invitation-only, Finance role & approvals exist).
4. **Visual consistency with the portal:**
   - Use only existing design-system tokens (`bg-surface`, `bg-page`, `ring-border`, `text-text`, `text-text-secondary`, `text-text-muted`, `text-accent`, `bg-accent`, `text-on-accent`), existing marketing type roles (`text-hero*`, `text-section*`, `text-lead`), and existing `<Button>` / `buttonClasses()` / `<Container>` / `<Section>` primitives.
   - Full light + dark mode parity and clean responsiveness at `375px`, `768px`, `1024px`, `1280px`, and `1440px`.
   - Keep `LandingPage` lazy-loaded with zero imports from `AppShell`, TanStack Query data hooks, charts, or AI code.

### 3.2 New 6-Section Architecture

| # | Section | Band (`bg`) | Anchor ID | Purpose |
|---|---|---|---|---|
| 1 | **Hero** (`Hero.tsx`) | `surface` | `#top` / `hero-title` | Institutional headline, crisp 2-sentence lead, `Book a demo` + `See the platform`, `Log in to the portal →`, and the single product visual (`OrderBookPreview` + `YourMovePreview` over subtle pitch markings). |
| 2 | **Enterprise Trust Strip** (`TrustStrip.tsx` — replaces `Values.tsx`) | `page` (`border-y`) | `#trust` | 4 concrete institutional guarantees in a compact 4-column bar (2×2 on phone/tablet, 4×1 on laptop): **Invitation-only network**, **Confidential by default**, **Role-based governance**, **Complete audit trail**. |
| 3 | **Platform Overview** (`PlatformOverview.tsx` — replaces `Exchange.tsx`, `Features.tsx`, `HowItWorks.tsx`, `Spotlights.tsx`) | `surface` | `#platform` | High-level summary of the platform in **3 clean capability pillars** (1 column on phone, 3 columns on laptop): **1. Direct price discovery**, **2. Structured deal execution**, **3. Live budget & market intelligence** — outcome-focused, concise, zero repeated OrderBook, zero exhaustive 12-card grid, zero internal step-by-step choreography. |
| 4 | **Who It's For** (`WhoItsFor.tsx`) | `page` (`border-y`) | `#who` | Clean 2-card split (**Clubs** vs **Agents and intermediaries**), tightened to 3 concise, high-level bullets per card + respective CTA (`Book a club demo` / `Get in touch`). |
| 5 | **Executive FAQ** (`Faq.tsx`) | `surface` | `#faq` | 4 crisp `<details>` Q&As addressing what directors & legal actually ask first: confidentiality & access, who can join, how clubs & agents work together, and how onboarding works. |
| 6 | **Book a Demo + Compact Footer** (`DemoSection.tsx`, `MarketingFooter.tsx`) | `page` (`border-y`) then `surface` | `#demo` | Existing validated contact/demo form (`POST /public/contact-requests`, unchanged backend), paired with a clean 30-minute walkthrough pitch and compact footer (single crisp vision/tagline line, no repeated values strip). |

### 3.3 Navigation & Footer Links (`content.ts`)

- **`NAV_LINKS` (3 clean links in `MarketingHeader`):**
  ```ts
  export const NAV_LINKS = [
    { label: "Platform", href: "#platform" },
    { label: "Clubs & agents", href: "#who" },
    { label: "FAQ", href: "#faq" },
  ];
  ```
- **`FOOTER`:**
  - Keep 3 compact link columns (`Platform` → `#platform`, `#who`, `#faq`; `Company` → `#trust`, `#demo`; `Legal` → `/privacy`).
  - Keep `<TransferExLogo size={28} football />`, concise tagline, `Log in to the portal` secondary button, and bottom bar `© {year} TransferEx` + short institutional line (e.g. `"Invitation-only digital transfer exchange for professional football."` — dropping the repeated 5-word values list).

### 3.4 Exact Copy Guide (`frontend/src/components/marketing/content.ts`)

All copy stays plain, short, sentence-case, with no hype or buzzwords:

1. **`HERO`:**
   - `eyebrow`: `"For professional football clubs, agents and intermediaries"`
   - `headline`: `"Bringing financial-market trading technology into the professional football transfer market."`
   - `lead`: `"TransferEx is an invitation-only exchange where clubs and registered agents run direct negotiations, govern spend, and close transfers with a full audit trail."`
   - Primary CTA: `"Book a demo"` → `#demo` (calls `openDemo("demo")`)
   - Secondary CTA: `"Explore the platform"` → `#platform`
   - Member line: `"Already on TransferEx? Log in to the portal →"` → `/login`

2. **`TRUST_PILLARS` (4 items for `TrustStrip.tsx`):**
   - **Invitation-only access** (`shieldCheck`): `"Every club and intermediary is verified before joining the exchange."`
   - **Confidential by default** (`lock`): `"Offers, counters and budgets stay private to the parties involved. Buyers can approach anonymously until agreement."`
   - **Governance & approvals** (`approval`): `"Role-based access across sporting directors, finance and ownership, with threshold sign-off built in."`
   - **Full audit trail** (`record`): `"Every offer, counter, approval and signature is timestamped in one permanent record."`

3. **`PLATFORM` (heading + 3 pillars for `PlatformOverview.tsx`):**
   - `kicker`: `"The platform"`
   - `title`: `"Built like an exchange, tailored for football transfers"`
   - `lead`: `"Replace fragmented calls, spreadsheets and email chains with one structured environment — from initial approach to completed registration."`
   - **3 Pillar cards** (each with an `<IconTile>`, bold `text-headline` title, short 2-sentence summary, and 3 concise `<Ticks>` items — high-level outcomes, no internal UX blueprint):
     1. **Direct price discovery** (`chart`):
        - Summary: `"Run private, structured club-to-club negotiations with live market context beside every bid."`
        - Ticks:
          - `"List players as open to offers with club and league exclusions"`
          - `"Compare bids in a live order book, with optional anonymous bidding"`
          - `"Keep every offer, counter and deadline in a single private room"`
     2. **Structured deal execution** (`clipboard`):
        - Summary: `"Take agreed transfers from handshake to completion with clear accountability at every stage."`
        - Ticks:
          - `"Coordinate clubs, registered agents and players in one deal room"`
          - `"Track agreements, medicals, registration and transfer windows"`
          - `"Maintain a complete timestamped record for legal and compliance"`
     3. **Budget & market intelligence** (`wallet`):
        - Summary: `"Give sporting directors, recruitment and finance the same live picture before committing capital."`
        - Ticks:
          - `"Monitor transfer budgets, wage room and commitments in real time"`
          - `"Benchmark fees against independent model valuations and form"`
          - `"Use AI-assisted analysis scoped strictly to your club's own data"`

4. **`WHO` (2 cards for `WhoItsFor.tsx`):**
   - **Clubs** (`shieldCheck`):
     - Text: `"For ownership, sporting directors, recruitment and finance teams."`
     - Ticks (3 concise bullets):
       - `"Manage incoming and outgoing negotiations from one controlled workspace"`
       - `"Enforce internal spending thresholds and role-based permissions"`
       - `"Align sporting decisions with live transfer budgets and wage room"`
     - Button: `"Book a club demo"` (`mode: "demo"`, `variant: "primary"`)
   - **Agents and intermediaries** (`people`):
     - Text: `"For licensed agents representing players across professional leagues."`
     - Ticks (3 concise bullets):
       - `"Operate on verified mandates with clear representation records"`
       - `"Negotiate client terms and commissions directly inside the deal room"`
       - `"Track every active mandate and deal without chasing email threads"`
     - Button: `"Get in touch"` (`mode: "contact"`, `variant: "secondary"`)

5. **`FAQ` (4 executive Q&As):**
   - Q1: `"Who can see our listings, offers and budgets?"`
     A1: `"Access to the exchange is invitation-only for verified clubs and registered intermediaries. Offers, counters and messages are visible only to the parties involved, internal budgets never leave your club, and buyers can bid anonymously until an offer is accepted."`
   - Q2: `"How do clubs and agents join TransferEx?"`
     A2: `"Every organisation is onboarded by invitation. Book a demo with our team and we will verify your club or agency, configure roles and permissions, and get your staff running cleanly."`
   - Q3: `"Can agents and players take part in negotiations?"`
     A3: `"Yes. Registered agents operate through their own portal to manage client mandates and participate in commission and personal-terms steps, while players can review and consent to their own terms directly."`
   - Q4: `"How does TransferEx support governance and audit?"`
     A4: `"Clubs assign distinct permissions across ownership, sporting directors, transfer managers, finance and scouts, with approval thresholds on high-value commitments and a timestamped audit trail on every action."`

6. **`DEMO`:**
   - `kicker`: `"Book a demo"`
   - `title`: `"See TransferEx in a private walkthrough"`
   - `lead`: `"A 30-minute session tailored for your sporting director, finance lead or agency partners. We walk through a live window and show how TransferEx fits your governance."`

### 3.5 Files to Add, Update, and Remove in `frontend/src/components/marketing/`

- **Create:**
  - `TrustStrip.tsx` (compact 4-column institutional trust bar on `bg-page border-y border-border`).
  - `PlatformOverview.tsx` (3-column high-level capability pillar grid on `bg-surface`, using `<Section>`, `<IconTile>`, and `<Ticks>`).
- **Update:**
  - `LandingPage.tsx`: render the 6 sections in order (`Hero` → `TrustStrip` → `PlatformOverview` → `WhoItsFor` → `Faq` → `DemoSection`).
  - `Hero.tsx`: keep the single `OrderBookPreview` + `YourMovePreview` visual; remove `<Values />` from inside the hero section (Hero becomes its own clean `<section aria-labelledby="hero-title" className="relative overflow-hidden bg-surface">`).
  - `content.ts`: replace old `VALUES`, `EXCHANGE`, `FEATURES`, `HOW`, `DEAL_ROOM`, `ASK`, `VISION` exports with `TRUST_PILLARS`, `PLATFORM` (with `pillars`), updated `NAV_LINKS`, `WHO`, `FAQ`, `DEMO`, `FOOTER`.
  - `MarketingFooter.tsx`: use updated `FOOTER` copy (no repeated values list).
- **Remove (unused dead components once replaced):**
  - `Values.tsx`, `Exchange.tsx`, `Features.tsx`, `HowItWorks.tsx`, `Spotlights.tsx`, `Spotlight.tsx`, `Vision.tsx`
  - `previews/DealRoomPreview.tsx`, `previews/AskPreview.tsx` (keep `OrderBookPreview.tsx`, `YourMovePreview.tsx`, and `PreviewCard.tsx`, which are used in `Hero.tsx`!)
  - Check `icons.tsx` and remove any icon entries that are no longer referenced anywhere (keep clean TypeScript types).
- **Update design-system guard:**
  - `frontend/src/test/designSystem.test.ts`: remove `"src/components/marketing/Vision.tsx"` from `BRAND_MARK_FILES` (leaving `TransferExLogo.tsx` and `Hero.tsx`) and update the comment/test name to `"is used only by the logo and the hero dot"`.
- **Update tests:**
  - `frontend/src/pages/marketing/LandingPage.test.tsx`: update `NAV_LINKS` anchor expectation to `["#platform", "#who", "#faq"]`, assert `OrderBookPreview` renders **once** (`toHaveLength(1)`), verify the 6 sections render cleanly, and keep all routing/menu/privacy/login assertions passing.
  - `frontend/src/components/marketing/ContactForm.test.tsx`: verify still passes unchanged.

---

## 4. Build Steps (One Commit Per Step)

Follow these 5 steps strictly in order:

### Step 1 — Brand logos, shells, auth pages & PWA assets
- Extend `TransferExLogo` sizes if needed (`20 | 22 | 24 | 26 | 28 | 30`).
- Update `Sidebar.tsx`, `AppShell.tsx`, `LiteLayout.tsx`, and all 7 auth pages in `frontend/src/pages/auth/` to use `<TransferExLogo />`.
- Update `frontend/index.html`, `frontend/public/manifest.webmanifest`, `frontend/public/sw.js`, `frontend/public/tx.svg`, and regenerate the 5 PWA PNG icons (`apple-touch-icon.png`, `icons/icon-192.png`, `icons/icon-512.png`, `icons/maskable-512.png`, `icons/badge-72.png`) from the `TransferEx` mark.
- Run `tsc -b` + related Vitest suites (`Sidebar.test.tsx`, `LiteLayout.test.tsx`, `TransferExLogo.test.tsx`, `designSystem.test.ts`).
- Commit: `"Brand: unify shells, auth pages, metadata and PWA icons to TransferEx"`.

### Step 2 — Frontend user-facing copy unification (`TransferX` → `TransferEx`)
- Update all remaining user-facing `TransferX` copy across `frontend/src/` (preserving `localStorage` keys and API wire field names per §1).
- Update matching frontend test assertions.
- Run `tsc -b` (container 1) and full `vitest run` (container 2).
- Commit: `"Brand: unify frontend user-facing copy to TransferEx"`.

### Step 3 — Backend user-facing copy unification (`TransferX` → `TransferEx`)
- Update `backend/app/main.py` (`title`), `backend/app/config.py` (`smtp_from_name`), and all user-facing backend strings in emails, digests, push, AI prompts/answers/exports, auth/privacy, sales, deals, world, clubs, lite, admin, and reminders (preserving env vars and wire keys per §1).
- Update matching backend test assertions.
- Run all affected backend pytest files in Docker (`test_push.py`, `test_push_copy.py`, `test_notifications.py`, `test_privacy.py`, `test_bring_in.py`, `test_club_invitations.py`, `test_player_invitations.py`, `test_ai_assist.py`, `test_ask_grounding.py`, `test_admin_deal_tools.py`, `test_lite_ask.py`, `test_p0_agent_mandates.py`, `test_p3_1_lite_safety.py`, `test_p3_2_ai_pricing_and_scoping.py`, `test_p3_3_notifications_and_demo.py`).
- Commit: `"Brand: unify backend emails, push, AI, exports and copy to TransferEx"`.

### Step 4 — Tighten marketing page to 6 high-level enterprise sections
- Update `content.ts`, `LandingPage.tsx`, `Hero.tsx`, `WhoItsFor.tsx`, `Faq.tsx`, `DemoSection.tsx`, `MarketingFooter.tsx`.
- Add `TrustStrip.tsx` and `PlatformOverview.tsx`.
- Remove unused components (`Values.tsx`, `Exchange.tsx`, `Features.tsx`, `HowItWorks.tsx`, `Spotlights.tsx`, `Spotlight.tsx`, `Vision.tsx`, `DealRoomPreview.tsx`, `AskPreview.tsx`).
- Update `BRAND_MARK_FILES` in `frontend/src/test/designSystem.test.ts` and assertions in `frontend/src/pages/marketing/LandingPage.test.tsx`.
- Run `tsc -b` (container 1) and full `vitest run` (container 2) — verify `designSystem.test.ts` reports `design allowlist: 0 files {}`.
- Commit: `"Marketing: tighten landing page to 6 high-level enterprise sections"`.

### Step 5 — Sync documentation & rebuild local Docker
- Update `docs/PRODUCT_SPEC.md`, `docs/CHANGELOG.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/SESSION_HANDOVER.md`, and `docs/feature_spec/marketing-page/README.md` (recording the simplified 6-section layout and completed brand unification).
- Commit: `"Docs: sync brand unification to TransferEx and tightened marketing page"`.
- Rebuild and restart local Docker (`docker compose up -d --build frontend` + ensure `api` picks up backend copy changes).

---

## 5. Verification & Acceptance Checklist

- [ ] **Zero stray user-facing `TransferX` strings:**
  - `grep -rni 'transferx' frontend/src/ frontend/index.html frontend/public/` returns **only** intentional technical identifiers (`localStorage` keys like `transferx-theme`/`transferx-board-side`, wire fields `on_transferx`/`behind_transferx`/`transferx_move`, and comments explicitly noting legacy keys).
  - `grep -rni 'transferx' backend/app/` returns **only** intentional technical identifiers (`postgres_db`/`postgres_user`, `transferx_*` config flags, `smtp_from_email`, wire fields `on_transferx`/`behind_transferx`/`transferx_move`).
- [ ] **Logo consistency:** Sidebar, mobile top bar, Lite top bar, all 7 auth pages, marketing header/footer, browser tab favicon, and PWA manifest all display the `TransferEx` brand and `⇄` mark.
- [ ] **Marketing page checks:**
  - Signed-out `/` and signed-in `/welcome` render the 6-section layout (`Hero`, `TrustStrip`, `PlatformOverview`, `WhoItsFor`, `Faq`, `DemoSection` + `MarketingFooter`).
  - `OrderBookPreview` renders once (Hero only).
  - No 12-card feature catalogue, no 6-step deal-room choreography, no repeated 5-value strips, and no copy implying rival club valuations are visible.
  - `POST /public/contact-requests` demo/contact form and `/privacy` page continue working identically.
  - Responsive cleanly at `375px`, `768px`, `1024px`, `1280px`, and `1440px` in both light and dark modes (zero horizontal overflow).
- [ ] **Automated checks (all green):**
  - Frontend typecheck: `./node_modules/.bin/tsc -b` → 0 errors.
  - Frontend tests (separate container): `./node_modules/.bin/vitest run` → 100% passing, `designSystem.test.ts` prints `design allowlist: 0 files {}`.
  - Backend tests: affected pytest suites + `tests/test_p05_security_baseline.py` + `tests/test_p3_1_lite_safety.py` + `tests/test_p3_2_ai_pricing_and_scoping.py` + `tests/test_p3_3_notifications_and_demo.py` → 100% passing.
  - Local Docker rebuilt and serving updated `TransferEx` UI at `http://localhost:5173` and API at `http://localhost:8001`.
