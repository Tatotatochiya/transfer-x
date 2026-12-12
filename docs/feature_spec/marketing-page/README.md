---
title: "TransferEx marketing page (light, portal theme)"
last_updated: 2026-12-12
status: Implemented 2026-12-12, for internal demos (deviations in §17)
owner: "TODO — assign a Product Owner"
---

# TransferEx marketing page (light, portal theme)

Written against `Tatotatochiya/transfer-x` `main` at `a0cff86` (12 Dec 2026), and checked against it the same day (§15).

> **For internal demos first.** The page is built to look as good as it can. Some lines describe what TransferEx will do, not what it does today, and the product inside still says TransferX. Every such gap is listed in **§16 (before a public launch)**. Each one is either built or its copy removed before the page goes public.

**What this is.** A public marketing page for **TransferEx**, the product's new name. It's what a signed-out visitor sees at `/`. It shows:
- the brand from the team's TransferEx banner: logo, tagline, five values, vision
- what the product does
- "Log in" to the portal
- "Book a demo" / "Get in touch", through a form that reaches the TransferEx team

It uses **the portal's own theme** (Inter, the app's colour tokens and type roles, blue for every button and link), so logging in feels like the same product.

**Scope:**
- **Frontend:**
  - a new lazy-loaded `LandingPage` and its components under `frontend/src/pages/marketing/` and `frontend/src/components/marketing/`
  - a `TransferExLogo` component
  - three marketing-only type roles
  - a change to the `/` route for signed-out visitors
  - meta tags in `index.html`
- **Backend:** a public `POST /public/contact-requests` endpoint, a `contact_requests` table, a staff email, and an admin list.

**Not in scope:**
- renaming the portal from TransferX to TransferEx (Q3)
- a separate marketing domain (Q1)
- analytics, cookies or a CMS

**Design reference.** [`TransferEx - Marketing Page Light.dc.html`](./TransferEx%20-%20Marketing%20Page%20Light.dc.html) in this folder. It needs `support.js` beside it (also here) and a network connection. It shows the full page at 1440 wide and at 390 wide. **Tablet isn't drawn: §5 defines it.** Where this README and the mock disagree, **this README wins** (§14).

---

## 0. Before you start

1. Follow `session-lifecycle`. Read:
   - `docs/PRODUCT_SPEC.md`
   - `docs/SESSION_HANDOVER.md`
   - `docs/design-system/TOKENS.md` (type roles, colour roles)
   - `docs/design-system/RESPONSIVE.md`
   - §16 of this file, so you know which lines are ahead of the product
2. Apply `product-principles` and `engineering-standards`. Branch `marketing-page`. Build in the order in §12.
3. **Use the app's tokens and components** (`Button`, `Input`, `Select`, the type roles, `bg-page`, `bg-surface`, `text-text-secondary`, `ring-border`, …). Add only the three marketing type roles in §4.1 and the brand colour in §4.2. `designSystem.test.ts` must stay green with no allowlist entries.
4. **Claims and the product.** For the internal demo the copy in §6 is kept as written, including the lines marked in §16 that are ahead of the product. Don't quietly reword them. If you find another line the app doesn't support, keep it and **add it to §16**, saying what's missing.
5. **No testimonials, logos of real clubs, usage numbers or real players.** The previews use made-up clubs and players (§7).

---

## 1. Success criteria

- [ ] **Routing:**

  | Visitor | `/` |
  |---|---|
  | Signed out (no access or refresh token) | Renders `LandingPage` |
  | Signed in | Behaves exactly as today (`SmartRedirect`) |

  `/welcome` always renders the page, signed in or not. `/login`, `/register` and every app route are unchanged.
- [ ] **Sections, in this order:** header, hero, values, built like an exchange, platform features, how it works, deal room spotlight, Ask TransferEx spotlight, who it's for, vision, FAQ, book a demo, footer. Each section matches §6 at laptop (≥ 1024), tablet (640–1023) and phone (< 640).
- [ ] **"Log in"** goes to `/login`, from:
  - the header at every width
  - the hero ("Already on TransferEx? Log in to the portal →")
  - the demo section
  - the footer

  **"Book a demo"** goes to `#demo` and focuses the form's first field.
- [ ] **The form posts to `POST /public/contact-requests`** with client and server validation, a honeypot, and rate limiting. It shows a success state on 201 and an error message on failure, and keeps what was typed. Staff get an email when SMTP is configured. Requests are listed in the admin panel.
- [ ] **No horizontal scroll at 320px.** Nothing under 13px.
- [ ] **Every interactive element is a real `<a>` / `<button>` / `<input>` / `<select>` / `<textarea>` with a label.** Visible focus. 44px targets.
- [ ] **Light and dark** both read well. The page uses tokens, so dark mode comes for free; §4.2 gives the brand colour in dark.
- [ ] **The landing chunk doesn't pull in the app.** No `AppShell`, TanStack Query data hooks, charts or AI code in its import graph.
- [ ] **Performance:** with throttled "Fast 4G" at 390 × 844, Largest Contentful Paint < 2.5s and Cumulative Layout Shift < 0.05 in Lighthouse.
- [ ] Typecheck, `vitest` and backend tests pass. (Lint can't run until eslint is added to the frontend; that's not part of this build.) Checked by hand at 375, 768, 1024, 1280 and 1440, in light and dark.
- [ ] **A privacy notice exists before the form collects anything** (D7): a `/privacy` page, linked from the form's fine print and the footer.

---

## 2. Decisions

- **D1. Same app, at `/` for signed-out visitors.** It needs no second deploy and no second set of styles. It shares the app's tokens, and "Log in" is a client-side link. `/welcome` lets signed-in people (and staff) see it.
- **D2. The portal theme, not the banner's dark theme.** The page is light, using tokens.
  - The brand teal appears **only in the logo** (the ⇄ mark's lower arrow and the "Ex").
  - Blue (`accent`) is every button and link.
  - Red (`danger`) appears only inside the product previews, for "your move".
  - Violet (`ai`) appears only for Ask TransferEx.
- **D3. The banner's content is the brand:**
  - **Headline:** "Bringing financial-market trading technology into the professional football transfer market."
  - **Values:** Integrity, Transparency, Efficiency, Innovation, Community.
  - **Vision:** as written on the banner.
  - Keep their wording exactly (§6.3, §6.10).
- **D4. The previews are static React markup** styled like the app (§7). No API calls. Each is a `<figure>` with a text alternative, and its insides are `aria-hidden`.
- **D5. One form, two modes.** "Book a demo" (default) and "Get in touch" share one endpoint with a `kind` field. No third-party form service.
- **D6. Copy is in one file** (`components/marketing/content.ts`): values, features, steps, FAQ and footer links, as typed arrays. Sections render from it, so wording changes don't touch layout. Lines listed in §16 carry a `// §16: …` comment in `content.ts`, so they're easy to find.
- **D7. A privacy notice before the form goes live.** The form stores names, work emails and organisations from anonymous visitors. Add a short `PrivacyPage` at `/privacy` (public, outside any shell): who we are, what the form collects and why, how long it's kept (D8), and how to ask for it to be deleted (the contact email). Its wording is a placeholder for legal review; say so at the top of the page in a comment, not on screen.
- **D8. Contact requests are kept 12 months.** A daily job deletes `contact_requests` older than 365 days (`purge_contact_requests`, registered with the scheduler and `JOB_LABELS`).
- **D9. The brand teal in three places.** The logo, the hero pill's dot and the vision card's globe use `brand-mark`; nothing else does. The design-system guard enforces it (§4.2).

### Open questions (build the default unless told otherwise)

- **Q1. Separate marketing domain** (e.g. `transferex.com` for the page, `app.transferex.com` for the portal). **Default:** no, same app (D1). If you choose a split, the page builds as its own Vite entry, and "Log in" becomes an absolute URL from `VITE_PORTAL_URL`.
- **Q2. Values: five or four?** The team's two banners differ on Community. **Default:** five. Remove Community from `content.ts` to change it; the grid adapts (§6.3).
- **Q3. Renaming the portal to TransferEx** (`index.html` title, `smtp_from_name`, sidebar logo, emails, "Ask TransferX"). **Decided (12 Dec):** not here. The marketing page and its meta tags say TransferEx, including "Ask TransferEx". The portal keeps TransferX for now, so a visitor who logs in sees the old name. That's fine for internal demos and is the first item in §16.
- **Q4. Loading Inter.** The app's CSS names Inter but doesn't load it, so visitors without Inter installed get the system font. **Default:** self-host Inter for the whole app with `@fontsource-variable/inter` (weights 400–800, `font-display: swap`), imported once in `main.tsx`. That changes the app's look slightly on machines without Inter; say so in the PR.
- **Q5. Contact email.** The page shows `hello@transferex.com` as a sample. **Default:** read it from `VITE_CONTACT_EMAIL`, and hide the line if it's unset.

---

## 3. Routing and meta

- **`App.tsx`:**
  - Add `const LandingPage = lazy(() => import("./pages/marketing/LandingPage"));`
  - In `SmartRedirect`, replace `if (!accessToken && !refreshToken) return <Navigate to="/login" replace />;` with `if (!accessToken && !refreshToken) return <LandingPage />;`.
  - Add `<Route path="/welcome" element={<LandingPage />} />` next to `/login`, outside any shell.
- **Bootstrapping:** while `isBootstrapping`, `SmartRedirect` keeps showing `LoadingScreen`, as today. A returning user with a refresh token never sees the landing page flash.
- **`document.title`:** the page sets it on mount to "TransferEx · The digital transfer exchange for football" and restores the previous title on unmount.
- **`index.html`:** add a `<meta name="description">` and Open Graph tags (`og:title`, `og:description`, `og:type=website`, `og:image` → `/og-transferex.png`, 1200 × 630, made from the hero; Q: who makes it). Description: "TransferEx brings financial-market trading technology to the football transfer market: one exchange where clubs and agents list players, run offers and close deals." Leave `<title>` as it is (Q3).
- **Anchors:** sections have ids `top`, `values`, `exchange`, `platform`, `how`, `who`, `faq`, `demo`.
  - Use `html { scroll-padding-top: 72px }` (the sticky header's height) and smooth scrolling, except under `prefers-reduced-motion`.
  - Links are `<a href="#platform">`, and work without JavaScript.
  - On `/welcome#demo` or `/#demo`, scroll to the form on load.

---

## 4. Tokens

### 4.1 Marketing type roles (`index.css` `@theme`, marketing pages only)

| Role | Utility | Size / line height | Weight | Use |
|---|---|---|---|---|
| Hero | `text-hero` | 48 / 52 | 700, `tracking-[-0.025em]` | The hero `h1`, laptop |
| Hero, small | `text-hero-sm` | 34 / 40 | 700, `tracking-[-0.02em]` | The hero `h1`, tablet 40 / phone 34 (see below) |
| Section, large | `text-section-lg` | 36 / 42 | 700, `tracking-[-0.02em]` | Each section's `h2`: laptop 36, tablet 32, phone 30 |

- Add the in-between sizes too, so no arbitrary sizes are needed:
  - `--text-hero-md`: 40 / 46 (tablet)
  - `--text-section-md`: 32 / 38 (tablet)
  - `--text-section-sm`: 30 / 36 (phone)
- **Use them as:**
  - hero `h1`: `text-hero-sm sm:text-hero-md lg:text-hero`
  - section `h2`: `text-section-sm sm:text-section-md lg:text-section-lg`
- **Everything else uses the existing roles:**

  | Role | Use |
  |---|---|
  | `text-body` (15) | Body |
  | `text-small` | Card text |
  | `text-caption` | Fine print |
  | `text-section` (17) | Card titles |
  | `text-headline` (20) | "Who it's for" card titles |

- **Lead paragraphs:** add `--text-lead: 17px` / 28 (`text-lead`). Use it for the hero lead and the lead under every section title. It's 17px everywhere; the mock's 18px hero lead rounds down.
- Document these roles in TOKENS.md as **marketing-only** (§13).

### 4.2 Brand colour (logo only)

Add a token pair used **only** by `TransferExLogo`:

| Token | Light | Dark |
|---|---|---|
| `--brand-mark` | `#0b7a69` | `#2de2c0` |

Map it as `--color-brand-mark` in `@theme inline`. Light is 5.25:1 on white; dark is the banner's original teal. Add it to the contrast test's pairs (`brand-mark` on `surface`).

- **Only three places may use `brand-mark`** (D9): `components/brand/TransferExLogo.tsx`, the hero's pill dot (`components/marketing/Hero.tsx`) and the vision globe (`components/marketing/Vision.tsx`).
  - The guard has no "allowed only in these files" rule today. Add one: a rule `brand-mark` matching `\b(bg|text|ring|border|fill|stroke)-brand-mark\b`, failing in any file outside those three. It's not part of the ratchet allowlist.
- **`ai`, `danger`, `success` and `accent`** keep their meanings (TOKENS.md colour roles).

---

## 5. Breakpoints and layout grid

| Name | Width | Content width | Gutter | Section padding (top/bottom) |
|---|---|---|---|---|
| **Phone** | < 640 | 100% | 20px | 64px |
| **Tablet** | 640–1023 | 100% | 32px | 80px |
| **Laptop** | ≥ 1024 | `max-w-[1200px]` centred | 48px | 96px |

- The mock's desktop is 1440 wide. At 1024–1279 the laptop layout still fits: the hero preview scales (§6.2).
- Bands (section backgrounds) always run full width. Content sits in a `Container` (`mx-auto max-w-[1200px] px-5 sm:px-8 lg:px-12`).
- **Backgrounds alternate:** `bg-surface` (white) and `bg-page` (`#f6f7f9` light), with `border-y border-border` on the grey bands, in this order:

  | Section | Background |
  |---|---|
  | Hero | surface |
  | Exchange | page |
  | Platform | surface |
  | How | page |
  | Spotlights | surface |
  | Who | page |
  | Vision | surface |
  | FAQ | surface |
  | Demo | page |
  | Footer | surface |

---

## 6. Sections

Each section is a component in `components/marketing/` taking its content from `content.ts`. Sizes below use the app's type roles (§4.1).

### 6.1 Header (`MarketingHeader.tsx`)

- **Sticky** (`sticky top-0 z-30`), `bg-surface/95 backdrop-blur` (an overlay; allowed by D7 of the type-and-colour spec), and `border-b border-border` once the page has scrolled more than 8px (a scroll listener sets a data attribute). Height 72px laptop, 64px tablet and phone.
- **Logo:** `TransferExLogo` (§8), linking to `#top` with `aria-label="TransferEx home"`.

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Logo size | 30px mark | 26px | 24px |
| Section links | Platform · How it works · Clubs and agents · Our values · FAQ (`text-body font-medium text-text-secondary`, gap 28) | in the menu | in the menu |
| Log in | `Button variant="secondary"` | secondary, `sm` | secondary, `sm` |
| Book a demo | `Button variant="primary"` | primary, `sm` | in the menu |
| Menu button | — | 44px icon button, `aria-expanded`, `aria-controls` | same |

- **Menu** (tablet and phone): a panel under the header (not a full-screen overlay), with the five links stacked (`min-h-12 text-body`) and, on phones, a full-width "Book a demo" button. It closes on link click, Escape or outside click, and returns focus to the menu button.

### 6.2 Hero (`Hero.tsx`)

- **Background:** `bg-surface`, with faint pitch markings: an inline SVG of a pitch outline, halfway line, centre circle and both penalty boxes, stroke `text-border` (`#e4e7ec`), `aria-hidden`, absolutely positioned behind the preview. Laptop only (hidden below 1024).
- **Text column:**
  - **Eyebrow pill:** `bg-surface-inset rounded-full px-3.5 py-1.5 text-small font-semibold text-text-secondary` with an 8px `bg-brand-mark` dot (decorative, the logo's colour; allowed as part of the brand mark). Text: "For clubs, agents and intermediaries".
  - **`h1`:** the D3 headline, `text-hero-sm sm:text-hero-md lg:text-hero font-bold text-text`, max 14 words a line (`max-w-[620px]`).
  - **Lead** (`text-lead text-text-secondary max-w-[580px]`): "TransferEx is one exchange where clubs and agents list players, run offers and close deals, with live pricing, a full audit trail and every budget and deadline in view."
  - **Buttons** (`Button size="lg"`): "Book a demo →" (primary, to `#demo`) and "See the platform" (secondary, to `#platform`).
  - **Member line** (`text-body text-text-muted`): "Already on TransferEx?" + "Log in to the portal →" (`text-accent font-semibold`, to `/login`).
- **Preview column:** `OrderBookPreview` (§7.1) with `YourMovePreview` (§7.2) overlapping its lower edge.

| | Laptop (≥ 1024) | Tablet | Phone |
|---|---|---|---|
| Layout | `grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] gap-14 items-center`, `py-[72px]` | One column: text, then previews centred, max 560 wide, `pt-12 pb-16` | One column, `pt-7 pb-10` |
| Order book | 440px wide | 100% of 560 | 100% |
| Your move card | 400px, `absolute left-16 top-[318px]`, overlapping | 88% wide, `-mt-6 ml-auto` (overlapping) | 100%, stacked under with 12px gap |
| Buttons | side by side | side by side | stacked, full width |

At 1024–1279 the preview column is narrower than 440px: the cards are `w-full max-w-[440px]` and the "your move" card is `max-w-[400px]`, positioned `left-[14%]`.

### 6.3 Values (`Values.tsx`), inside the hero band

- An `h2` "Our values" is visually hidden (`sr-only`) so the section has a heading.
- **Each value** is a card: `bg-page rounded-2xl p-5`, with:
  - the icon in a 48px white tile (`bg-surface ring-1 ring-border rounded-xl`, icon 26px, `text-text`)
  - the title (`text-section font-bold`)
  - the description (`text-small text-text-secondary`)
- **Icons:** shield-check, eye, lightning bolt, light bulb, people. There's no icon library in the app, so draw them as inline SVGs in `components/marketing/icons.tsx` (stroke 1.9, `currentColor`, `aria-hidden`), as in the mock. Use the same file for every icon on the page.
- **Copy:** exactly the banner's.

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Grid | `grid-cols-5 gap-4` | `grid-cols-3 gap-4`; with five values the last two sit in row 2 | `grid-cols-2 gap-3`; the fifth spans both columns |
| Card padding | 20px | 20px | 16px |

With four values (Q2): laptop `grid-cols-4`, tablet `grid-cols-2`, phone `grid-cols-2`.

### 6.4 Built like an exchange (`Exchange.tsx`)

- **Kicker** (`text-body font-semibold text-accent`): "Built like an exchange". **`h2`:** "The discipline of a trading desk, for transfers". **Lead:** "Trading floors solved price discovery, fair access and audit decades ago. TransferEx brings the same ideas to the transfer market, in a product made for sporting directors, finance and agents."
- **Three points**, each a 44px white icon tile (`ring-1 ring-border`), a title (`text-section`) and a line (`text-body text-text-secondary`):
  1. **Live order book:** "Every bid on a player ranked best first, with the model value and asking price beside it."
  2. **Fair and private:** "Offers are seen only by the two clubs and the people you choose. Buyers can bid anonymously until the deal is accepted."
  3. **A record you can trust:** "Every offer, counter, approval and signature is timestamped and stays with the deal."
- **Art:** `OrderBookPreview` in a well (`bg-surface rounded-3xl p-10 ring-1 ring-border`; `p-4` on phones).

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Layout | Two columns, text left, art right, `gap-16` | One column, text then art (art max 560, centred) | One column |

### 6.5 Platform features (`Features.tsx`)

- **Kicker:** "The platform". **`h2`:** "Everything a transfer needs, in one place". **Lead:** "From the first search to the registration form, every step happens in TransferEx, with the same numbers in front of everyone who signs off."
- **Twelve cards** from `content.ts`, in this order. Each card: a 44px icon tile (`bg-surface-inset text-text`; Ask TransferEx uses `bg-ai-bg text-ai-text`), the title (`text-section font-bold`) and the text (`text-body text-text-secondary`). Cards are `rounded-2xl bg-surface ring-1 ring-border p-[22px]`, not links.

| # | Title | Text |
|---|---|---|
| 1 | Live player market | Browse players with model values, form and contracts. List your own at a fixed price or open to offers, with a reserve. |
| 2 | Order book | Every bid on a player ranked best first. Buyers can stay anonymous until you accept. |
| 3 | Offer room | Offers, counters and messages in one thread, with deadlines and whose move it is always clear. |
| 4 | Deal room | From fee agreed to agent commission, personal terms, medical and registration, step by step. |
| 5 | Transfers board | Every transfer by stage, buying and selling, with what's waiting on you at the top. |
| 6 | Budgets and wages | Transfer budget and wage room update as you bid, so the board always sees what's left. |
| 7 | Team roles and approvals | Owners, directors, scouts and finance each see what they need. Big offers go through approval first. |
| 8 | Ask TransferEx | AI scout reports, a daily briefing and search in plain words: "left-back under £3M, contract ending 2027". |
| 9 | TransferEx Lite | A phone-first view for directors: approve, answer and sign off from anywhere. |
| 10 | Alerts and digest | Notifications when it's your move, and a daily email of what changed overnight. |
| 11 | Windows and deadline day | Transfer windows by country, with countdowns that keep deadline day calm. |
| 12 | Full audit trail | Every offer, counter, approval and signature timestamped and kept with the deal. |

Before shipping, **check each row against the app** (§0.4), e.g. that list-at-fixed-price, reserves, anonymous bids and digest emails exist as described.

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Grid | `grid-cols-4 gap-4` (3 rows) | `grid-cols-2 gap-4` | One column, `gap-3` |
| Card | Icon above title | Icon above title | Icon left (44px), title and text right: `grid-cols-[44px_1fr] gap-x-3.5`, `p-[18px]` |

### 6.6 How it works (`HowItWorks.tsx`)

- **Kicker:** "How it works". **`h2`:** "From a squad gap to a registered player".
- **An ordered list (`<ol>`) of five steps.** Each step is a card (`bg-surface rounded-2xl ring-1 ring-border p-5`) with:
  - **The board's stage bars:** reuse `StageSteps` from `components/board/`, passing the board's column keys in order: `talking`, `offers`, `fee_agreed`, `terms`, `paperwork`, with the step's title as `label`. It then looks exactly like the Transfers board.
  - "Step {n}" (`text-caption font-semibold text-text-muted`)
  - the title (`text-section font-bold`)
  - the text (`text-body text-text-secondary`)
- **Steps:**
  1. **List or search:** "Put a player on the market, or find the profile you're missing in the live market."
  2. **Offer and counter:** "Bids and counters in one room. The order book shows where you stand."
  3. **Agree the fee:** "Accept the best offer. The deal room opens with the agreed terms."
  4. **Agent and player terms:** "Agree the agent's commission and the player's personal terms."
  5. **Paperwork and complete:** "Sign the agreement, record the medical, submit the registration."

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Grid | `grid-cols-5 gap-4` | `grid-cols-3 gap-4` (3 + 2) | One column, `gap-3` |

### 6.7 Spotlights (`Spotlight.tsx`, used twice)

Each spotlight is two columns: text, and art in a well (`bg-page rounded-3xl p-10 ring-1 ring-border`; `p-4` on phones).

- **Deal room** (art left on laptop):
  - **Kicker:** "Deal room". **`h2`:** "Agreed is not done. TransferEx takes it to the finish."
  - **Lead:** "Once the fee is agreed, the deal room walks both clubs, the agent and the player through commission, personal terms, the transfer agreement, the medical and registration, so nothing stalls on deadline day."
  - **Ticks:** "Each step shows whose move it is" · "Agents and players take part in their own steps" · "Deadlines and reminders keep the deal moving".
  - **Art:** `DealRoomPreview` (§7.3).
- **Ask TransferEx** (art right):
  - **Kicker:** "Ask TransferEx", in `text-ai-text`. **`h2`:** "An analyst that knows your squad and the market".
  - **Lead:** "Ask in plain words and get players you can bid on. Generate a scout report on your squad's gaps, or start the day with a briefing on what moved overnight."
  - **Ticks** (violet): "Search in plain words, not filter menus" · "Scout reports on gaps, risks and needs" · "A daily briefing on your transfers".
  - **Art:** `AskPreview` (§7.4).
- **Tick list:** a `<ul>`. Each item has a 19px circle with a check: `bg-success-bg` + `text-success-text` for the deal room, `bg-ai-bg` + `text-ai-text` for AI. `text-body`.

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Layout | Two columns, `gap-16`, 88px between the two spotlights | One column, text first, then art (max 560, centred); 72px between | One column, text first; 64px between |

### 6.8 Who it's for (`WhoItsFor.tsx`)

- **Kicker:** "Who it's for". **`h2`:** "Made for everyone at the table".
- **Two cards** (`bg-surface rounded-[20px] ring-1 ring-border p-[30px]`; `p-6` on phones). Each has an icon tile, a title (`text-headline font-bold`), a line (`text-body text-text-secondary`), four ticks, and a button at the bottom (the cards' buttons align: `flex flex-col` + ticks `flex-1`).
  - **Clubs:** "Sporting directors, heads of recruitment, finance and owners."
    - Ticks: "List players and run every offer in one place" · "Budgets, wages and approvals built in" · "Sporting director, finance and scouts on the same numbers" · "Lite on the phone for directors".
    - Button: "Book a club demo" (primary) → `#demo` with mode demo.
  - **Agents and intermediaries:** "Registered agents representing players across leagues."
    - Ticks: "Represent your players on the same market the clubs use" · "Agree commission and personal terms in the deal room" · "Follow every deal your players are in" · "No chasing numbers by phone and email".
    - Button: "Get in touch" (secondary) → `#demo` with mode contact.

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Layout | Two columns, `gap-5` | Two columns, `gap-4` | One column, buttons full width |

### 6.9 Vision (`Vision.tsx`)

- **One card:** `bg-page rounded-3xl ring-1 ring-border px-10 py-8`, with:
  - a 72px white globe disc (`ring-1 ring-border`, globe icon 40px in `text-brand-mark`, decorative, part of the brand set)
  - a 1px divider
  - the `h2` "Our vision" (`text-display-sm font-bold`, 28px)
  - a divider
  - the banner's sentence (`text-headline font-normal text-text-secondary`, 19–20px): "To establish TransferEx as the leading global digital sports transfer exchange, starting with professional football and expanding into other professional sports."
- **Under it, centred:** the values line "Integrity | Transparency | Efficiency | Innovation | Community" (`text-body font-semibold text-text-secondary`, the bars in `text-border`). Sentence case, not capitals: TOKENS.md bans uppercase outside `eyebrow`.

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Card | One row: globe, divider, heading, divider, sentence | One row: globe, then heading over sentence; dividers hidden | Stacked: globe, heading, sentence; `p-6`; dividers hidden |
| Values line | One line | One line | Wraps; the bars become spaces between items, `leading-8` |

### 6.10 FAQ (`Faq.tsx`)

- **Kicker:** "FAQ". **`h2`:** "Questions clubs ask". Max width 900.
- **Four `<details>` / `<summary>` items.** The first is open by default. Each `summary` is a 44px+ row with the question (`text-headline font-semibold`; `text-section` on phones) and a 28px plus/minus disc (`bg-surface-inset`), drawn in CSS and `aria-hidden`. Answer in `text-body text-text-secondary`.
  1. **Who can see our offers and listings?** Listings are visible to verified clubs and registered agents. Offers, counters and messages are visible only to the two clubs involved and the people you give access to in your own club. A buyer can bid anonymously until the offer is accepted.
  2. **Can agents and intermediaries use TransferEx?** Yes. Agents get their own account to represent players, take part in commission and personal-terms negotiations, and follow the deals their players are in.
  3. **Does it work on a phone?** Every page works on phones and tablets, and TransferEx Lite gives directors a simpler phone view for approving and answering on the go.
  4. **How do we get started?** Book a demo. We set up your club, budgets and team roles with you, and your staff can start working in the portal straight away.
- The same at every width, except the summary text size on phones.

### 6.11 Book a demo / get in touch (`DemoSection.tsx`, `ContactForm.tsx`)

**Text column:**
- **Kicker:** "Book a demo". **`h2`:** "See TransferEx with your own squad and budget".
- **Lead:** "A 30-minute session with your sporting director and finance lead. We set up your club and walk through a live window with you."
- **Three points**, each with an icon in `text-text`:
  - calendar: "**30 minutes**, online or at your training ground"
  - people: "**Your people**: directors, finance, recruitment, agents"
  - mail: "**Prefer to write?** {VITE_CONTACT_EMAIL}", shown as text, with a `mailto:` link; hidden if unset (Q5)
- **Member line:** "Already a member?" + "Log in to the portal →" (`/login`).

**Form** (`bg-surface rounded-[20px] ring-1 ring-border p-7`; `p-5` on phones):

1. **Mode switch:** `SegmentedControl` with "Book a demo" / "Get in touch" (`aria-pressed` or the control's own radiogroup semantics). It changes:

   | Field | Book a demo | Get in touch |
   |---|---|---|
   | Message label | "What would you like to see?" | "How can we help?" |
   | Message | optional | required |
   | Role | required | optional |
   | Submit button | "Book my demo" | "Send message" |

   Links that point here with a mode (the agents card, §6.8) set it through `?mode=contact` or a context setter, then focus "Full name".
2. **Fields** (`Input` and `Select` from `components/ui`, labels above, 16px text on phones). There's no `Textarea` component: add `components/ui/Textarea.tsx` with the same label, error and size props as `Input`, plus a test.

   | Field | Name | Type | Rules |
   |---|---|---|---|
   | Full name | `name` | text, `autocomplete="name"` | required, 2–120 chars |
   | Work email | `email` | email, `autocomplete="email"` | required, valid email, max 254 |
   | Club or agency | `organisation` | text, `autocomplete="organization"` | required, 2–160 |
   | Your role | `role` | select | Sporting director · Head of recruitment · Finance · Owner or board · Agent or intermediary · Other. Required for demo |
   | Message | `message` | textarea, 3 rows | max 2,000 chars. Required for contact |
   | (honeypot) | `website` | text | visually hidden (`sr-only`), `tabIndex={-1}`, `autoComplete="off"`, `aria-hidden`. Must be empty |

   Laptop: name and email side by side, then organisation and role side by side (`grid-cols-2 gap-3.5`). Tablet: the same. Phone: one column.
3. **Submit:** a full-width primary `Button size="lg"`.
   - While sending: disabled, with a spinner and "Sending…".
   - **201:** replace the form with a success panel (`role="status"`, focus moved to it): "Thanks, {first name}. We'll reply within one working day." with "Send another" (resets the form).
   - **422:** show field errors under each field (`text-caption text-danger-text`, `aria-describedby`) and focus the first invalid field.
   - **429:** "You've sent a few already. Please try again in an hour, or email us."
   - **Network or 5xx:** "That didn't send. Please try again." Keep everything typed.
4. **Fine print** (`text-caption text-text-muted`, centred): "We'll reply within one working day. We use your details only to arrange the demo." with "Privacy" linking to `/privacy` (D7).

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Layout | Two columns, `gap-16`, text left, form right | One column: text, then form (max 640) | One column |

### 6.12 Footer (`MarketingFooter.tsx`)

- **Brand column:** `TransferExLogo` with "FOOTBALL" under the wordmark, then "The digital transfer exchange for professional football." (`text-body text-text-secondary`), then "Log in to the portal" (secondary `Button size="sm"`, to `/login`).
- **Three link columns** (`h3` `text-small font-bold`; links `text-body text-text-secondary`, 44px tap rows on phones):
  - **Platform** (anchors): Live market → `#platform` · Offer and deal rooms → `#exchange` · Transfers board → `#platform` · Ask TransferEx → `#platform` · TransferEx Lite → `#platform`
  - **Company:** About → `#values` · Our values → `#values` · Contact → `#demo`. Leave Careers out until there's a page.
  - **Legal:** Privacy (`/privacy`, D7). Terms, Security and Cookies are left out until those pages exist, not linked to `#` (§16).
- **Bottom row** (`border-t border-border`, `text-small text-text-muted`): "© {current year} TransferEx" and "Integrity. Transparency. Efficiency. Innovation. Community."

| | Laptop | Tablet | Phone |
|---|---|---|---|
| Grid | `grid-cols-[1.6fr_1fr_1fr_1fr] gap-10` | Brand full width, then three columns | Brand full width, then two columns (Platform │ Company), Legal below |
| Bottom row | One row, space between | One row | Stacked |

---

## 7. Product previews (`components/marketing/previews/`)

These are static, typed components with made-up data. They are styled with the **app's** classes, so they look like the portal. They aren't the real components (those need API data and routers).
- Each is a `<figure>` with a visually hidden `<figcaption>` describing it. The card inside is `aria-hidden="true"`.
- No buttons inside are focusable: they're `<span>`s styled as buttons.
- **Sample data, with no real clubs or players:**
  - **clubs:** Meridian FC, Castlebrook, Ashfield United, Northgate Rovers, "A Championship club"
  - **players:** Marcus Webb, Yannick Sorel, Rasmus Ege, Nils Bergström, Owen Castillo
  - **agent:** K. Adeyemi

### 7.1 `OrderBookPreview`

- **Header:** "Marcus Webb", with "MID · Meridian FC" (`text-small text-text-muted`) and a pill "Order book · 3" (`bg-surface-inset`).
- **Price ladder:** a 6px track (`bg-surface-inset` → `bg-border`) with three markers:

  | Marker | Position | Label position | Style |
  |---|---|---|---|
  | Model £4.0M | 50% | below | `bg-text-muted` dot |
  | Best bid £4.2M | 66% | above | `bg-text` dot |
  | Asking £4.5M | 88% | below | hollow, `ring-2 ring-text-secondary` |

  Labels in `text-caption font-semibold text-text-secondary`. Labels must not overlap: below/above alternate as listed.
- **Three rows** (photo initials 34px, club, status, fee):

  | Club | Status | Fee | Badge |
  |---|---|---|---|
  | Ashfield United | "Countered · your move" (`text-danger-text font-semibold`) | £4.2M | "Best" (`bg-success-bg text-success-text`) |
  | Castlebrook | "New offer" | £3.9M | |
  | A Championship club (initials "?") | "Anonymous · new offer" | £3.6M | |

- **Figcaption:** "Order book for Marcus Webb: three offers, best £4.2M from Ashfield United, against a model value of £4.0M and an asking price of £4.5M."

### 7.2 `YourMovePreview`

- **Heading:** "Waiting on you", with a `bg-danger` dot.
- **Body:** "Ashfield United countered" (`text-body font-bold`) over "£4.2M for Marcus Webb · reply in 2 days" (`text-small text-text-secondary`).
- **A `bg-accent text-on-accent` "Respond" pill.**
- **Card:** `ring-1 ring-danger-ring`.

### 7.3 `DealRoomPreview`

- **Header:** "Deal · Yannick Sorel", with "Castlebrook → Meridian FC" and a pill "Fee agreed" (`bg-success-bg text-success-text`).
- **Six rows** with a 22px status circle, a title (`font-semibold`) and a sub-line:

  | Step | Status | Sub-line |
  |---|---|---|
  | Fee agreed | done (`bg-success`, white ✓) | "£4.2M + £0.6M add-ons" |
  | Agent commission | done | "Agreed with K. Adeyemi" |
  | Personal terms | **current** (ring and dot `danger`, row `bg-diff-changed-bg`) | "Player's side received · your move" in `text-danger-text font-semibold` |
  | Transfer agreement | open circle | "Both clubs sign" |
  | Medical | open circle | "Record the result" |
  | Registration | open circle | "Submit to the league" |

### 7.4 `AskPreview`

- **Query row:** `bg-ai-bg text-ai-text font-semibold`, ✦ icon, "left-back under £3M, contract ending 2027".
- **Answer** (`text-small text-text`): "3 players fit. Rasmus Ege is the closest match: two seasons as a starter, and his club has him valued below your limit."
- **Three rows** with a 34px "LB" tile (`bg-surface-inset`):

  | Player | Sub-line | Fee |
  |---|---|---|
  | Rasmus Ege | Northgate Rovers · contract to Jun 2027 | £2.1M |
  | Nils Bergström | Ashfield United · listed | £2.8M |
  | Owen Castillo | Meridian FC · contract to Jun 2027 | £1.4M |

**Sizes:** previews are `w-full max-w-[440px]`, with `text-body` names and `text-small` sub-lines. **Nothing under 13px**, the ladder labels included.

---

## 8. Logo (`components/brand/TransferExLogo.tsx`)

- **The ⇄ mark** as inline SVG (`viewBox="0 0 50 40"`), as drawn in the mock:
  - upper arrow pointing right, `fill="currentColor"` (`text-text`)
  - lower arrow pointing left, `fill` from `var(--color-brand-mark)`
- **A 2px divider** (`bg-input-border`).
- **The wordmark:** "Transfer" `text-text` + "Ex" `text-brand-mark`, weight 800, tracking −0.02em.
- **Props:**
  - `size` (the mark's height: 24 / 26 / 28 / 30)
  - `football?: boolean` (adds "FOOTBALL" under the wordmark, 11px is **not** allowed: use `text-caption` 13px with `tracking-[0.5em]` and weight 700)
  - `markOnly?: boolean`
- **The wrapper** has `role="img"` and `aria-label="TransferEx"`. Its inner text is `aria-hidden`, so screen readers say one word.
- **The mark is redrawn from the banner.** When the team supplies the final SVG, replace the paths only.
- Also add the mark as `public/transferex-mark.svg` for the Open Graph image and future favicon (the favicon stays as it is; Q3).

---

## 9. Backend: contact requests

### 9.1 Model and migration

New module `backend/app/marketing/` (`models.py`, `schemas.py`, `service.py`, `router.py`), registered in `main.py`.

```python
class ContactRequestKind(str, enum.Enum):
    DEMO = "DEMO"
    CONTACT = "CONTACT"

class ContactRequest(Base):
    __tablename__ = "contact_requests"
    id: Mapped[uuid.UUID]            # pk, default uuid4
    kind: Mapped[ContactRequestKind]
    name: Mapped[str]                # 2–120
    email: Mapped[str]               # 254, lower-cased
    organisation: Mapped[str]        # 2–160
    role: Mapped[str | None]         # one of the six labels, or None for CONTACT
    message: Mapped[str | None]      # ≤ 2000
    created_at: Mapped[datetime]     # server default now()
    ip_hash: Mapped[str]             # sha256(ip + settings.jwt_secret_key)[:32], for rate limiting/abuse only
    handled_at: Mapped[datetime | None]
    handled_by_user_id: Mapped[uuid.UUID | None]  # FK users.id, SET NULL
```

The Alembic migration creates the table, the `contactrequestkind` enum and an index on `created_at`. The downgrade drops all three.

### 9.2 `POST /public/contact-requests` (no auth)

- **Body:** `ContactRequestCreate` with `kind`, `name`, `email` (`EmailStr`), `organisation`, `role`, `message` and `website` (the honeypot).
  - Validation as §6.11 (role required for DEMO, message required for CONTACT; role must be one of the six labels).
  - Strip whitespace. Reject control characters.
- **Honeypot:** if `website` is non-empty, return **201 with the normal body** and store nothing (don't tell bots).
- **Rate limit:** 5 requests an hour per IP, and 20 a day per email. Over that: **429** with `{"detail": "Too many requests"}`.
  - **The IP is `app/common/client_ip.client_ip(request)`,** which honours `trusted_proxy_hops`. Behind Railway's proxy the raw request IP is the proxy's, so keying on it would block everyone after five requests.
  - **The window:** an in-memory sliding window in `app/marketing/rate_limit.py`, keyed by IP hash and by email. `app/ai/rate_limit.py` is the pattern, but it's keyed by user id, so it can't be reused as it is. Document that it's per-process (one replica on Railway today).
  - **In tests:** there's no `ENVIRONMENT` setting. Clear the limiter's buckets in an autouse fixture in `test_contact_requests.py`, and test the 429 explicitly.
- **On success:**
  1. Insert the row.
  2. If `settings.contact_requests_to` (new, `str | None`) and SMTP are set, send one email with `notifications/email._send_sync` in a background task. Subject: "New demo request: {organisation}" or "New message: {organisation}". The body lists the fields, HTML-escaped.
  3. Return **201** `{"ok": true}`.
- **Never echo stored data** in the response. Log the id only, not the person's details.
- **CORS:** same origin as the app (D1). Nothing to add.

### 9.3 Admin list

- `GET /admin/contact-requests?handled=false&page=` (superuser only) and `POST /admin/contact-requests/{id}/handled`.
- In the admin panel, a "Contact requests" page under the existing admin nav: a table with date, kind, organisation, name, email, role, message (truncated, full in a row expander), and a "Mark handled" button.
- Use the admin pages' existing table pattern. Keep it minimal.

### 9.4a Retention (D8)

- `purge_contact_requests(db)` deletes rows with `created_at` older than 365 days and returns the count.
- Run it daily from the scheduler in `main.py`, with a `JOB_LABELS` entry ("Purge old contact requests").
- Test: a 366-day-old row goes, a 364-day-old one stays.

### 9.4 Tests (`backend/tests/test_contact_requests.py`)

- A valid demo request → 201, a row stored, an email queued when configured.
- A valid contact request with no role → 201.
- Demo without role → 422. Contact without message → 422. A bad email → 422. A 2,001-character message → 422.
- Honeypot filled → 201 and **no row**.
- 6th request in an hour from one IP → 429.
- Admin list: superuser only (a club user gets 403). Mark handled sets `handled_at` and `handled_by_user_id`.
- Rate limit keys on `client_ip`: two requests with different `X-Forwarded-For` (with `trusted_proxy_hops=1`) count separately.

---

## 10. Component layout

| File | What |
|---|---|
| `pages/marketing/LandingPage.tsx` | Composes the sections; sets the title; handles `#demo` on load; no data fetching |
| `components/marketing/content.ts` | All copy arrays (D6) |
| `components/marketing/Container.tsx` | The width and gutter wrapper (§5) |
| `components/marketing/Section.tsx` | Band background, padding and the kicker / `h2` / lead header |
| `components/marketing/MarketingHeader.tsx`, `MarketingFooter.tsx` | §6.1, §6.12 |
| `components/marketing/Hero.tsx`, `Values.tsx`, `Exchange.tsx`, `Features.tsx`, `HowItWorks.tsx`, `Spotlight.tsx`, `WhoItsFor.tsx`, `Vision.tsx`, `Faq.tsx`, `DemoSection.tsx`, `ContactForm.tsx` | §6 |
| `components/marketing/previews/*.tsx` | §7 |
| `components/marketing/icons.tsx` | Inline icons (the app has no icon library) |
| `components/ui/Textarea.tsx` (+ test) | Matches `Input` (§6.11) |
| `components/brand/TransferExLogo.tsx` | §8 |
| `lib/contactRequests.ts` | `submitContactRequest(body)` using `lib/api`. The page only shows to visitors with no tokens, so no auth header is sent, and the endpoint never returns 401. The interceptor needs no special case |
| `pages/marketing/PrivacyPage.tsx` | D7. Public, outside any shell, reusing `MarketingHeader` and `MarketingFooter` |

---

## 11. Frontend tests

- **`LandingPage.test.tsx`:**
  - signed out, `/` renders the hero `h1` with the D3 headline
  - signed in, `/` redirects as today (existing tests still pass)
  - `/welcome` renders signed in
  - every "Log in" link has `href="/login"`
  - header links point to the right anchors
  - the mobile menu opens and closes, and has `aria-expanded`
- **`ContactForm.test.tsx`:**
  - switching mode changes the labels and the button text
  - demo requires role, contact requires message
  - honeypot is present but hidden and out of tab order
  - submit posts the right body (mock api)
  - 201 shows the success panel with focus
  - 422 maps field errors
  - 429 shows the rate-limit message
  - a network error keeps the input
- **`TransferExLogo.test.tsx`:** one accessible name, "TransferEx", and the `football` prop.
- **`content.test.ts`:** 5 values (or 4, Q2), 12 features, 5 steps, 4 FAQs. Nothing in `content.ts` mentions a real club or player (a small denylist: the demo-data clubs, e.g. Arsenal, Chelsea and Liverpool).
- **`designSystem.test.ts`** passes. Add the `brand-mark` rule (§4.2).

---

## 12. Build order (one commit each)

1. Tokens (§4) + `TransferExLogo` + its test. Inter (Q4) if you choose it.
2. Backend `marketing` module, migration, endpoint and tests (§9.1, §9.2, §9.4).
3. `LandingPage` skeleton, `Container`, `Section`, header, footer, routing (§3) + routing tests.
4. Hero + previews (§6.2, §7).
5. Values, Exchange, Features, How it works (§6.3–§6.6).
6. Spotlights, Who it's for, Vision, FAQ (§6.7–§6.10).
7. Demo section and form + tests (§6.11).
8. Admin list (§9.3), retention job (§9.4a) and the privacy page (D7).
9. `index.html` meta, Open Graph image (§3).
10. Docs (§13).

---

## 13. Docs (`documentation-standards`)

- **`docs/design-system/TOKENS.md`:**
  - the marketing type roles (§4.1), marked marketing-only
  - `brand-mark` (§4.2), with the rule that only the logo uses it
- **`docs/design-system/SCREENS.md`:** a "Marketing page" entry with the section order and the three layouts.
- **`docs/design-system/RESPONSIVE.md`:** the marketing breakpoints (§5), noting that "laptop" starts at 1024 here, not 1280 as in the app, because the page has no sidebar. It's deliberate.
- **API docs:** `POST /public/contact-requests` and the admin endpoints.
- **`docs/CHANGELOG.md`** and **`docs/feature_spec/README.md`** (add this spec).
- **`.env.example`:** `VITE_CONTACT_EMAIL`, `CONTACT_REQUESTS_TO`.
- **§16 of this file:** keep it current. Add any line found to be ahead of the product, and remove items as they're built or cut.
- **This file:** `status: Implemented {date}` with deviations.

---

## 14. Where the mock differs (this README wins)

- **Tablet isn't drawn.** §5–§6 define it.
- **Kickers.** The mock's are 15px semibold blue. Use `text-body font-semibold text-accent` (15px), as in the mock. Don't make them uppercase.
- **The mock's "FOOTBALL" under the logo is 11px.** Use 13px (§8), so nothing is under 13px.
- **The mock's values line at the bottom of the vision** is sentence case with bars. Keep that. Don't uppercase it (§6.9).
- **The mock's hero lead is 18px** and its section titles 36px. Use the roles in §4.1: lead 17px, titles 36 / 32 / 30.
- **The mock's form tabs are plain buttons.** Use `SegmentedControl` (§6.11).
- **The mock's footer links include Careers and all four legal pages** with `#` targets. Link only to pages that exist (§6.12). After this build that's Privacy (D7). Terms, Security and Cookies stay out until they exist.
- **The mock's demo form has no success, error or validation states.** Build them as §6.11 says.
- **The mock's previews use some 12.5–13.5px text.** Use the app's roles: 13px minimum (§7).
- **The mock's sample contact email** is `hello@transferex.com`. Read it from `VITE_CONTACT_EMAIL` (Q5).

---

## 15. Review (12 Dec 2026)

Checked against `main` at `a0cff86` before building.

**Checked and unchanged:**
- **Routing:** `SmartRedirect` is as §3 describes (one line to change); bootstrapping already avoids a flash of the landing page.
- **Components:** `Button` (`sm`/`md`/`lg`), `Input`, `Select`, `SegmentedControl` (tab semantics) and `StageSteps(column, label)` exist; `Textarea` doesn't (§6.11 adds it).
- **Tokens:** every token the spec uses exists, except the new ones it adds.
- **Backend:** `notifications/email._send_sync` and the approval thresholds exist.
- **Font:** Inter is named but not loaded (Q4).
- **No legal pages exist.**
- **Claims that hold:** listings at a fixed price or open to offers, with a reserve; anonymous bids; offer add-ons; the deal room's steps; Lite approvals; windows by country; the audit trail; the AI briefing.

**Changed from the handoff:**
- **For internal demos (decided 12 Dec).** The copy stays as written, and the lines ahead of the product are tracked in §16.
- **TransferEx on this page only (Q3).**
- **A privacy notice (D7) and 12-month retention (D8),** since the form collects personal data from anonymous visitors.
- **The brand teal (D9).** The handoff said "logo only" but also used it for the hero dot and vision globe. Decided: all three, enforced by a new guard rule.
- **Rate limit:**
  - keyed on `client_ip()` (Railway's proxy);
  - its own limiter, because the AI one is keyed by user;
  - reset in tests, because there's no `ENVIRONMENT` setting.
- **The API client** needs no special case (§10).
- **Lint** removed from the criteria until eslint is a dependency.
- **"Laptop at 1024"** noted as deliberate in RESPONSIVE.md.

---

## 16. Before a public launch

The page is for internal demos until every item here is built, or its copy removed. Keep this list current (§13).

| # | On the page | True today? | To do: build it, or change the copy |
|---|---|---|---|
| 1 | The name **TransferEx**, and "Ask TransferEx" | No. The portal is TransferX, with "Ask TransferX" | Rename the portal (Q3): title, sidebar logo, emails (`smtp_from_name`), the AI panels |
| 2 | FAQ 1: "Listings are visible to verified clubs and registered agents" | No. The market and listings are public: a signed-out `GET /sales` returns them, and no check requires a verified club | Make listings members-only (verified clubs and registered agents), or change the answer to "Anyone can browse the market and listings. Offers, counters and messages are seen only by the two clubs involved…" |
| 3 | Feature 7 "Owners, directors, scouts **and finance**", and the clubs' tick "Sporting director, **finance** and scouts on the same numbers" | No. Staff roles are Sporting Director, Manager, Scout and Read-only, with no Finance role | Add a Finance role (budgets and wages, no deal actions), or say "owners, sporting directors, managers and scouts" |
| 4 | Feature 10 "a daily email of **what changed overnight**" | No. The digest lists what's waiting on you, and only when something is. "What changed overnight" is the AI briefing | Add overnight changes to the digest, or say "a morning email of what's waiting on you" |
| 5 | FAQ 3 "**Every page** works on phones and tablets" | Not for the admin panel | Say "everything clubs and agents use works on phones and tablets", or make the admin panel responsive |
| 6 | Footer: Terms, Security, Cookies | No pages | Write them, then link them (§6.12) |
| 7 | The Open Graph image `/og-transferex.png` | Not made; `og:image` is left out of `index.html` until it is | Someone makes it from the hero (1200 × 630), then add `og:image` |
| 8 | The privacy notice wording (D7) | A placeholder | Legal review |
| 9 | "Book a demo: we set up your club, budgets and team roles with you" (FAQ 4) | A promise of a service, not a feature | Someone owns the demo requests (`CONTACT_REQUESTS_TO`) and replies within one working day, as the page says |

---

## 17. As built (2026-12-12)

Built on branch `marketing-page`, one commit per step in §12. Where it differs from this spec:

- **Any section anchor works on load**, not only `#demo` (§3): the page is lazy-loaded, so the browser's own jump comes before the section exists.
- **`og:image` is left out** until the image exists (§16 #7), rather than pointing at a missing file.
- **The logo's wordmark** sets weight 800 inline: the design-system guard bans `font-extrabold` outside Lite.
- **The marketing header and footer take a `home` prefix** so `/privacy`'s section links lead back to `/welcome`.
- **`Input`, `Select` and the new `Textarea`** tie an error to the field (`aria-invalid`, `aria-describedby`), across the app.
- **The retention function is `marketing.service.purge_old`** (§9.4a called it `purge_contact_requests`); the job id is `purge_contact_requests`.
- **The admin list** pages 50 at a time and offers To handle / Handled / All.
