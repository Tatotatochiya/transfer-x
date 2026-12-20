---
title: "Canonical Club Routing, World Team Hygiene & Real-World Arrivals"
last_updated: 2026-12-20
status: Implemented 2026-12-20
owner: "TODO — assign a Product Owner"
---

# Canonical Club Routing, World Team Hygiene & Real-World Arrivals

**Target branch:** Create a new branch `canonical-club-and-arrivals` from `origin/main` (after PR #117 is merged; if PR #117 is not yet merged, branch from `feedback-fixes-dec20` and note the base branch in the PR).
**Build order:** Follow Steps 1–5 strictly in order, **one commit per step**, verifying tests at the end of each step before moving on.

---

## 0. Problem Statement & Worked Diagnosis

Every playable Premier League club on TransferEx currently exists in **two separate places** that disagree with each other:

1. **`Club` (`/club` and `/clubs/{club_id}`):** the TransferEx club with registered contracts, budgets, and staff (`Player.current_club_id == club.id`). For Chelsea locally: **34 players** (seeded 2026-08-18).
2. **`WorldTeam` (`/world/teams/{world_team_id}`):** the API-Football reference team (`Player.world_team_id == team.id`). For Chelsea locally: **43 players** (those 34 **plus** 9 `EXTERNAL` players such as E. Emegha, Geovany Quenda, M. Penders, A. Anselmino, O. Subuloye).

This causes four concrete product bugs surfaced during testing:

1. **Two conflicting pages for the same club, one falsely stamped *"Not on TransferEx"*:**
   - Clicking **Chelsea** (or Liverpool, Arsenal, Man City) in `FixturesPanel` calls `/world/teams/by-vendor/{vendorId}` and always navigates to `/world/teams/{id}`, where `WorldTeamDetailPage.tsx` hardcodes `<Badge variant="neutral">Not on TransferEx</Badge>`.
   - Clicking **Chelsea** on an `EXTERNAL` player's profile (e.g. E. Emegha) also links to `/world/teams/{world_team_id}` instead of `/clubs/{club_id}`.
2. **`bring-in` API has no server-side guard for playable clubs:**
   - PR #117 hid the "Ask TransferEx to bring them in" button in the UI when `on_platform_club_id` is set, but `POST /players/{id}/bring-in` (`backend/app/world/bring_in.py`) still only checks `player.status != EXTERNAL` and would allow a direct API call to request bringing Chelsea onto TransferEx.
3. **Real-world arrivals at TransferEx clubs are invisible everywhere (ADR 0009 gap):**
   - `backend/app/players/real_world.py:check()` only inspects **departures** (`Player.status == CONTRACTED and Player.current_club_id is not None`).
   - Players who joined a playable TransferEx club in real life from outside (or were promoted from the academy) — e.g. **E. Emegha** (2025 stats: Strasbourg; 2026 stats: Chelsea, 3 Premier League apps / 3 goals; `status = EXTERNAL`, `current_club_id = NULL`, `world_team_id = Chelsea`) — are stuck in permanent limbo across **17 playable clubs (~110 players)**:
     - Shown in Chelsea's `WorldTeam` page,
     - Missing from Chelsea's `My Club` / `ClubDetailPage`,
     - Invisible in `Browse Players` (`buyable=true`),
     - **Invisible in `Admin → Real-world moves`**, so staff never see or apply them.
4. **External `WorldTeam` squads still list players already transferred onto TransferEx:**
   - `players_service.list_world_team_squad` queries `Player.world_team_id == team_id` without excluding players who now hold an active TransferEx contract (`current_club_id IS NOT NULL`), so a player bought onto a TransferEx club also lingers on their old external club's squad page.

---

## 1. Non-Negotiable Product & Engineering Guardrails

Read before editing any file:

1. **Never auto-register players during nightly sync ([ADR 0001](../../architecture/decisions/0001-vendor-data-never-overrides-transferx-contract.md), [ADR 0009](../../product/decisions/0009-real-world-moves-flagged-applied-by-staff.md)):**
   - A club's registered squad, contracts, and wage bill must never mutate silently in the background. Arrivals are **flagged** for TransferEx staff and applied explicitly with an audited reason (creating an unconfirmed contract for the club's *"Check your squad"* flow, with zero money moved).
2. **Never register an incoming real-world loan as a permanent TransferEx contract:**
   - If API-Football says an `EXTERNAL` player joined a playable TransferEx club **on loan** (`kind == "loan"`), applying him as `CONTRACTED` would give that club ownership and let them sell a player they do not own. Incoming loans **must** be `apply_blocked` with a clear explanation; staff can only dismiss them.
3. **Playable clubs only (`Club.playable.is_(True)`):**
   - Relegated / non-playable clubs (`Club.playable == False`, e.g. West Ham, Wolves, Burnley in the Championship) are not active on TransferEx this season. `WorldTeam → Club` canonical routing and arrival detection apply **only** to `Club.playable.is_(True)`.
4. **No database migration required:**
   - All `WorldTeam → Club` resolution reuses the existing squad-vote + case-insensitive name mapping (`real_world.club_teams()` filtered to playable clubs). No new tables or columns are needed.
5. **PostgreSQL & SQLite compatibility:**
   - All SQL queries must run cleanly on both PostgreSQL (local/Railway) and SQLite (the pytest suite).
6. **Design system guard (`src/test/designSystem.test.ts` must stay at `0 files {}`):**
   - Only semantic type roles (`text-caption`, `text-small`, `text-body`, `text-input`, `text-section`, etc.) — no `text-xs`/`text-sm`/`text-base`/`text-lg`.
   - No `uppercase` class (use `eyebrow` or sentence-case).
   - No opacity tints (`bg-accent/10`, etc.) — use opaque tokens (`bg-accent-bg`, `bg-surface-inset`, etc.).
   - No `font-extrabold`/`font-black` outside Lite; pair `bg-accent` with `text-on-accent`.
   - Brand is always **`TransferEx`**.
7. **Test & Git commands (`AGENTS.md`):**
   - Backend targeted tests:
     `docker compose run --rm --no-deps -T api python -m pytest -q -p no:cacheprovider -W ignore <test_files>`
   - Frontend checks (always in **separate** containers to avoid OOM exit 137):
     `docker run --rm -v "$PWD/frontend":/app -v txfe_nm:/app/node_modules -w /app node:20-alpine sh -c "./node_modules/.bin/tsc -b"`
     `docker run --rm -v "$PWD/frontend":/app -v txfe_nm:/app/node_modules -w /app node:20-alpine sh -c "./node_modules/.bin/vitest run <paths>"`
   - Commit as `git -c user.name=Tatotatochiya -c user.email=aashishpradhan@outlook.com commit ...`. Never commit to `main`. Never push unless asked.

---

## 2. Shared Resolution Design (`WorldTeam ↔ Playable Club`)

Today two modules independently match `WorldTeam` to `Club`:
- `backend/app/players/real_world.py:club_teams(db)` matches `{club_id: vendor_team_id}` by squad majority vote, falling back to `lower(Club.name) == lower(WorldTeam.name)` — across **all** clubs (playable or not).
- `backend/app/players/router.py:player_market_detail` matches `Club` by `lower(Club.name) == lower(ext_name)` with `Club.playable.is_(True)`.

To keep a single source of truth with zero N+1 queries:

### Helper in `backend/app/world/service.py`
Add two small helpers:

```python
async def playable_club_by_vendor_id(db: AsyncSession) -> dict[str, uuid.UUID]:
    """{vendor_team_id: club_id} for every playable TransferEx club.

    Uses squad majority vote (which handles club/vendor name spelling
    differences), falling back to case-insensitive name match against
    world_teams. Filtered strictly to Club.playable == True.
    """
```
Implementation details:
- Query all `playable_ids = set((await db.execute(select(Club.id).where(Club.playable.is_(True)))).scalars())`. If empty, return `{}`.
- Call `all_teams = await real_world.club_teams(db)` (or inline the exact same 2-query vote + name logic scoped to `playable_ids` so there is no circular dependency — **prefer scoping directly in `world/service.py` or accepting `playable_only: bool = False` on `real_world.club_teams(db, playable_only=False)`**!).
- **Recommended:** Add `playable_only: bool = False` parameter to `real_world.club_teams(db, *, playable_only: bool = False)` (default `False` preserves existing behaviour everywhere). Then `world/service.py` exposes:
  - `playable_vendor_to_club(db) -> dict[str, uuid.UUID]`: calls `club_teams(db, playable_only=True)` and inverts `{vendor_id: club_id}`.
  - `resolve_playable_club_ids(db, teams: list[WorldTeam]) -> dict[uuid.UUID, uuid.UUID]`: maps `{wt.id: club_id}` for every `wt` in `teams` whose `wt.vendor_id` is in `playable_vendor_to_club(db)` (with a case-insensitive `wt.name` fallback against playable `Club.name` in case a brand-new playable club has 0 players yet and a differently-keyed vendor row).
  - `resolve_playable_club_for_player(db, player) -> uuid.UUID | None`: for an `EXTERNAL` player, checks `player.world_team` via `resolve_playable_club_ids`, else falls back to case-insensitive `Club.name == player.team_name` where `Club.playable.is_(True)`.

This guarantees that `FixturesPanel`, `WorldTeamDetailPage`, `PlayerMarketDetailPage` (`on_platform_club_id`), `bring_in.py`, and `real_world.py` **all agree 100%** on whether a team is a playable TransferEx club.

---

## 3. Step-by-Step Build Plan

### Step 1 — Backend: Canonical `WorldTeam → Club` resolution, `WorldTeam` squad hygiene & `bring_in` guard

**Files to modify:**
1. **`backend/app/players/real_world.py`**
   - Update `club_teams(db: AsyncSession, *, playable_only: bool = False) -> dict[uuid.UUID, str]`:
     - When `playable_only=True`, filter the squad-vote query by `Club.playable.is_(True)` (joining `Club` on `Player.current_club_id == Club.id`) and filter the `unmatched` clubs query by `Club.playable.is_(True)`.
     - Default `playable_only=False` keeps all existing callers identical.
2. **`backend/app/world/service.py`**
   - Add `playable_vendor_to_club(db)`, `resolve_playable_club_ids(db, teams)`, and `resolve_playable_club_for_player(db, player)` as specified in §2.
3. **`backend/app/world/schemas.py`**
   - Add `club_id: uuid.UUID | None = None` to `WorldTeamResponse`.
4. **`backend/app/world/router.py`**
   - Remove the duplicate `from app.vendor.client import VENDOR` at line 46 (already imported at line 18).
   - Add a tiny helper `_serialize_world_teams(db, teams)` that calls `service.resolve_playable_club_ids(db, teams)` once and sets `resp.club_id = mapping.get(t.id)` on each `WorldTeamResponse`.
   - Use `_serialize_world_teams` in:
     - `GET /world/teams`
     - `GET /world/teams/by-vendor/{vendor_id}`
     - `GET /world/teams/{team_id}`
5. **`backend/app/world/bring_in.py`**
   - In `outside_team(db, player)`: after loading `team`, check `await world_service.resolve_playable_club_ids(db, [team])`. If `team.id` maps to a playable `Club`, raise `ValueError("His club is on TransferEx already; TransferEx staff still need to confirm his squad registration.")`.
6. **`backend/app/players/router.py`**
   - In `player_market_detail`: replace the inline `Club.name` query for `data.on_platform_club_id` with `await world_service.resolve_playable_club_for_player(db, player)` (only called when `player.status == PlayerStatus.EXTERNAL`).
7. **`backend/app/players/service.py`**
   - In `list_world_team_squad`: add `.where(Player.current_club_id.is_(None))` so players who are registered to a TransferEx `Club` do not also appear in an external `WorldTeam`'s squad list.

**Tests to add / run:**
- Create `backend/tests/test_canonical_club_routing.py` covering:
  1. `GET /world/teams/by-vendor/{vendor_id}` and `GET /world/teams/{team_id}` and `GET /world/teams` return `club_id` when a playable `Club` matches (by squad vote or name), and `club_id = None` when no club exists OR when the matching `Club` has `playable = False`.
  2. `GET /world/teams/{team_id}/players` returns `EXTERNAL` players linked to that `WorldTeam` and **excludes** players who have `current_club_id` set (e.g. transferred onto a TransferEx club).
  3. `POST /players/{id}/bring-in` returns `400`/`409` (via `ValueError`) when an `EXTERNAL` player's `WorldTeam` matches a playable `Club`, and still succeeds when the `WorldTeam` is genuinely outside TransferEx.
  4. `GET /players/market/{player_id}` returns `on_platform_club_id` via the shared resolver (both by `world_team` vendor match and by `team_name` fallback) and `None` for non-playable clubs.
- Run:
  `docker compose run --rm --no-deps -T api python -m pytest -q -p no:cacheprovider -W ignore tests/test_canonical_club_routing.py tests/test_p0_public_leaks.py tests/test_players.py tests/test_real_world.py`
- Check if any existing test in `tests/` fails because `list_world_team_squad` now filters `current_club_id.is_(None)` (grep for `world/teams/` in `backend/tests/` and verify!).

**Commit 1 message:** `Resolve playable club_id on WorldTeam endpoints, guard bring-in, and exclude contracted players from world team squads`

---

### Step 2 — Frontend: Canonical Club Routing (`FixturesPanel`, `WorldTeamDetailPage`, `PlayerMarketDetailPage`)

**Files to modify:**
1. **`frontend/src/types/api.ts`**
   - Add `club_id?: string | null;` to `WorldTeam`.
2. **`frontend/src/components/fixtures/FixturesPanel.tsx`**
   - Update `TeamBadge.handleClick`:
     ```ts
     const { data } = await api.get<{ id: string; club_id?: string | null }>(
       `/world/teams/by-vendor/${vendorId}`,
     );
     navigate(data.club_id ? `/clubs/${data.club_id}` : `/world/teams/${data.id}`);
     ```
3. **`frontend/src/pages/world/WorldTeamDetailPage.tsx`**
   - Import `Navigate` from `"react-router-dom"`.
   - Gate the squad query (`["world", "teams", id, "players", page]`) on `enabled: !!id && !!team && !team.club_id` so we don't fire unnecessary squad/form/valuation/stats requests when redirecting.
   - Immediately after the `isLoading` / `isError || !team` checks, add:
     ```tsx
     if (team.club_id) {
       return <Navigate to={`/clubs/${team.club_id}`} replace />;
     }
     ```
   - This guarantees **every** route or bookmark to `/world/teams/{id}` for a playable TransferEx club lands cleanly on `/clubs/{club_id}` and never renders `<Badge variant="neutral">Not on TransferEx</Badge>` for Chelsea or any other playable club.
4. **`frontend/src/pages/market/PlayerMarketDetailPage.tsx`**
   - Line ~570 (`metaItems`): change `<ClubLink id={player.current_club?.id} worldTeamId={player.world_team?.id} name={clubName} />` to:
     ```tsx
     <ClubLink
       id={player.current_club?.id ?? player.on_platform_club_id}
       worldTeamId={player.world_team?.id}
       name={clubName}
     />
     ```
   - Line ~619 (`clubPath`): change to:
     ```ts
     const resolvedClubId = player.current_club?.id ?? player.on_platform_club_id;
     const clubPath = resolvedClubId ? `/clubs/${resolvedClubId}`
       : player.world_team?.id ? `/world/teams/${player.world_team.id}`
       : clubName ? `/clubs?search=${encodeURIComponent(clubName)}` : null;
     ```

**Tests to add / run:**
- Create `frontend/src/components/fixtures/FixturesPanel.test.tsx`:
  - Clicking a fixture team whose `/world/teams/by-vendor/{id}` returns `{ id: "w1", club_id: "c1" }` navigates to `/clubs/c1`.
  - Clicking a fixture team whose `/world/teams/by-vendor/{id}` returns `{ id: "w2", club_id: null }` navigates to `/world/teams/w2`.
- Create `frontend/src/pages/world/WorldTeamDetailPage.test.tsx`:
  - Rendering `/world/teams/w1` when `GET /world/teams/w1` returns `club_id: "c1"` redirects to `/clubs/c1`, does NOT render `"Not on TransferEx"`, and does NOT call `/world/teams/w1/players`.
  - Rendering `/world/teams/w2` when `club_id: null` renders the world team header with `"Not on TransferEx"` and loads `/world/teams/w2/players`.
- Update `frontend/src/pages/market/PlayerMarketDetailPage.test.tsx`:
  - Add a test for an `EXTERNAL` player with `on_platform_club_id: "c-chelsea"` and `world_team: { id: "w-chelsea", name: "Chelsea", ... }`:
    - Header club link points to `/clubs/c-chelsea` (NOT `/world/teams/w-chelsea`),
    - Action note explains he isn't registered in Chelsea's TransferEx squad yet (and does NOT say *"Chelsea is not on TransferEx"* or show *"Ask TransferEx to bring them in"*).
- Run in separate containers:
  - `tsc -b`
  - `vitest run src/components/fixtures/FixturesPanel.test.tsx src/pages/world/WorldTeamDetailPage.test.tsx src/pages/market/PlayerMarketDetailPage.test.tsx src/lib/playerSituation.test.ts src/test/designSystem.test.ts`

**Commit 2 message:** `Route playable clubs canonically from fixtures, world team pages, and external player profiles`

---

### Step 3 — Backend: Detect, Apply & Dismiss Real-World Arrivals (`backend/app/players/real_world.py`)

**Goal:** Extend `real_world.py` symmetrically so staff also see `EXTERNAL` players who have joined a playable TransferEx club in real life (e.g. E. Emegha → Chelsea), and can apply or dismiss them with the exact same audit trail and safeguards as departures.

#### 3.1 Detection logic (`check()` and `_check_arrivals()`)
Keep departure detection intact for `CONTRACTED` players (`p.current_club_id is not None and p.status == PlayerStatus.CONTRACTED`). Add a clean companion path `_check_arrivals(db, external_players, *, today)` called from `check()` (so `check(db, [player])` works seamlessly for single-player lookups in `apply_move`, `dismiss_move`, and `player_market_detail` ledger too!):

For players in `players` with `p.status == PlayerStatus.EXTERNAL and p.current_club_id is None`:
1. Resolve playable club mapping: `playable_teams = await club_teams(db, playable_only=True)` → `team_to_club = {vendor_id: club_id for club_id, vendor_id in playable_teams.items()}`. If empty, return `{}`.
2. Exclude any player in an active demo deal (`active_demo_ids(db, "deals")`).
3. Batch-load for `ids`:
   - `WorldTeam` for every `p.world_team_id` (`world_team_vendor_by_id`)
   - Latest `PlayerTransfer` (`transfer_date IS NOT NULL`, ordered `transfer_date DESC`)
   - Current-season `PlayerStats` (`season == season`, `appearances > 0`, `team_vendor_id IS NOT NULL`, filtering out national teams & friendlies with the exact same `_countries` + `_YOUTH` filter used for departures)
   - `PlayerFixtureRating` max `fixture_date` (`fixture_date >= start`) grouped by `(player_id, team_vendor_id)`
   - Completed `Deal` rows where `Deal.status == DealStatus.COMPLETED` (`Deal.completed_at IS NOT NULL`, ordered `completed_at DESC`) — to avoid flagging a player whom a TransferEx deal **sold out of** that club after the evidence date
   - `RealWorldDismissal` rows for `ids`
   - `Club.name` and `WorldTeam.crest_url` / `WorldTeam.name` for display
4. For each external player `p`:
   - Build `evidence` list `(day, priority, kind, team_vendor_id, team_name, logo, fee, last_played)`:
     - From `played[p.id]` (current-season club appearances): priority `0`, `kind = "playing"`, `day = last_game or start`.
     - From latest transfer `t` if `t.team_in_vendor_id` and `t.transfer_date >= start`: priority `1`, `kind = _kind(t)` (`transfer`, `loan`, `loan_return`), `day = t.transfer_date`.
   - Pick the winning evidence:
     - If `evidence` is non-empty: `max(evidence, key=lambda e: (e[0], e[1]))`.
       - If the winning `team_vendor_id` is **NOT** in `team_to_club`: **skip** (his latest real-world move/game is at a non-TransferEx club — e.g. loaned out to Strasbourg — so he is NOT an arrival at Chelsea!).
     - Else (no current-season transfer or appearance yet):
       - Check `wt = world_teams.get(p.world_team_id)`. If `wt` exists and `wt.vendor_id in team_to_club`:
         - Treat as `kind = "squad"`, `team_vendor_id = wt.vendor_id`, `name = wt.name`, `logo = wt.crest_url`, `moved_on = None`, `fee = None`, `last_played = None`, `day = None`.
       - Else: skip.
   - Check dismissal: if `(p.id, team_vendor_id) in dismissed`, skip.
   - Check TransferEx deal contradiction: if `p` has a completed TransferEx deal where `deal.seller_club_id == team_to_club[team_vendor_id]` and (`day is None` or `_day(deal.completed_at) >= day`), skip (TransferEx already moved him out of that club).
   - Emit mismatch dict with the **same shape** as departures:
     ```python
     {
         "kind": kind,  # "transfer" | "loan" | "loan_return" | "playing" | "squad"
         "registered_club_id": None,
         "registered_club": None,
         "real_team_vendor_id": team_vendor_id,
         "real_club": name or club_names.get(target_club_id),
         "real_club_logo": logo or crests.get(team_vendor_id),
         "real_club_on_transferx_id": str(target_club_id),
         "moved_on": moved_on.isoformat() if moved_on else None,
         "fee": _fee(fee) if kind == "transfer" else None,
         "last_played": last_played.isoformat() if last_played else None,
         "season": season,
         "case": "arrival",
         "transferx_move": None,
         "open_deal": None,
     }
     ```

#### 3.2 Candidate query in `list_moves(db, *, today=None)`
- Keep the existing `CONTRACTED` query for departures.
- Add a tight candidate query for potential arrivals (do NOT load all 8,900 players unconditionally!):
  - Find `playable_teams = await club_teams(db, playable_only=True)` → `vendor_ids = set(playable_teams.values())`.
  - Candidate external player IDs = `EXTERNAL` players (`current_club_id IS NULL`) who match **at least one** of:
    1. `Player.world_team_id` in `select(WorldTeam.id).where(WorldTeam.vendor_id.in_(vendor_ids))`
    2. `Player.id` in `select(PlayerStats.player_id).where(PlayerStats.season == season, PlayerStats.appearances > 0, PlayerStats.team_vendor_id.in_(vendor_ids))`
    3. `Player.id` in `select(PlayerTransfer.player_id).where(PlayerTransfer.transfer_date >= start, PlayerTransfer.team_in_vendor_id.in_(vendor_ids))`
  - Pass `contracted_players + external_candidates` into `check(...)` (or call departure check + arrival check and merge dicts).
- Update `list_moves` return payload:
  - Sort rows cleanly by `(r["registered_club"] or r["real_club"] or "", r["name"])`.
  - Add counts:
    - `"squad": kinds["squad"]`
    - `"arrivals": sum(1 for r in rows if r["case"] == "arrival")`
    - `"departures": sum(1 for r in rows if r["case"] != "arrival")`
    - Keep all existing keys (`transfer`, `loan`, `loan_return`, `playing`, `to_transferx_club`, `in_deal`, `behind_transferx`) intact!

#### 3.3 Blockers (`_blockers`)
- Add constant:
  ```python
  LOAN_INCOMING = (
      "He is on loan from a club outside TransferEx. Registering him as contracted would let "
      "the club sell a player it doesn't own. Dismiss it to stop reporting."
  )
  ```
- In `_blockers`: when `m["case"] == "arrival" and m["kind"] == "loan"`, set `out[pid] = LOAN_INCOMING`.

#### 3.4 Applying an arrival (`apply_move`)
- `apply_move` already calls `check(db, [player])` and `_blockers(db, {player.id: move})`, so arrival moves flow straight through with minimal guards:
  - When `old_club_id is None` (arrival):
    - Skip closing offers/sales/enquiries/contracts (or let those loops naturally find 0 rows; still guard `if old_club_id is not None:` around `notif_service.notify_club(db, old_club_id, ...)`!).
    - Contract note: `"Started by TransferEx staff to match a real-world arrival; terms to confirm."` (when `old_club_id is None`) vs existing note when `old_club_id is not None`.
    - Audit description:
      - If `old_club_id is None`: `f"Registered {player.name} to {real} to match a real-world arrival"`
      - Else: existing `f"Moved {player.name} from {move['registered_club']} to {real} to match a real-world move"`
    - Audit details include `"case": move["case"]`, `"from_club_id": old_club_id` (`None`), `"to_club_id": new_club_id`.
    - Notify `new_club_id` with existing message (`"TransferEx staff added {player.name} to your squad. Check his contract details."`, link `"/club/squad-check"`).

#### 3.5 Dismissing an arrival (`dismiss_move`)
- Guard audit description when `move["registered_club"] is None`:
  - `f"Left {player.name} unregistered on TransferEx despite appearing at {move['real_club']}"`
- Everything else (`RealWorldDismissal` row with `player_id` + `real_team_vendor_id`) works out of the box!

#### 3.6 Viewer scoping (`for_viewer`) & Club alerts (`alert_clubs`)
- **`for_viewer(move, *, staff: bool)`:**
  - If `move["case"] == "arrival"` and not `staff`: return `None` (non-staff viewers already see the clean `on_platform_club_id` banner on `PlayerMarketDetailPage`; staff see the full arrival mismatch).
- **`alert_clubs(db, *, today=None)`:**
  - Skip `move["case"] == "arrival"` (and any move with `move["registered_club_id"] is None`) so `alert_clubs` never crashes on `None` and never sends `"API-Football has N of your players at other clubs"` for incoming players.

**Tests to add / run in `backend/tests/test_real_world.py`:**
1. External player with current-season appearances at a playable club (e.g. E. Emegha → Chelsea) is flagged with `case == "arrival"`, `kind == "playing"`, `registered_club_id is None`, `real_club_on_transferx_id == str(chelsea.id)`, `apply_blocked is None`.
2. External player with `world_team_id` matching a playable club and 0 appearances is flagged with `case == "arrival"`, `kind == "squad"`.
3. External player with `world_team_id = Chelsea` whose **newer** transfer or game is at an outside club (e.g. Strasbourg) is **NOT** flagged as a Chelsea arrival.
4. External player with a `loan` transfer into a playable club is flagged with `case == "arrival"`, `kind == "loan"`, and `apply_blocked == LOAN_INCOMING`; calling `apply_move` raises `ValueError`.
5. External player whose club is `playable = False` (e.g. West Ham in Championship) is **NOT** flagged.
6. Applying an arrival creates an active `Contract` at Chelsea, sets `status = CONTRACTED` and `current_club_id = chelsea.id`, records an audit entry, notifies Chelsea (`/club/squad-check`), and removes the player from subsequent `list_moves()`.
7. Dismissing an arrival inserts a `RealWorldDismissal`, records an audit entry, and suppresses the arrival from subsequent `list_moves()`.
8. `alert_clubs()` does not crash or notify Chelsea for an arrival.
9. `for_viewer(arrival_move, staff=False)` returns `None`; `for_viewer(arrival_move, staff=True)` returns the move.
- Run:
  `docker compose run --rm --no-deps -T api python -m pytest -q -p no:cacheprovider -W ignore tests/test_real_world.py`

**Commit 3 message:** `Detect, apply, and dismiss real-world arrivals for playable clubs in real_world.py`

---

### Step 4 — Frontend: Admin Real-World Moves UI for Arrivals

**Files to modify:**
1. **`frontend/src/types/api.ts`**
   - Update `RealWorldMove`:
     - `kind: "transfer" | "loan" | "loan_return" | "playing" | "squad";`
     - `registered_club_id: string | null;`
     - `case: "moved" | "behind_transferx" | "arrival";`
2. **`frontend/src/lib/realWorld.ts`**
   - Update `describeMove`:
     - Add `case "squad": return \`Listed in ${club}'s squad in external data.\`;`
   - Update `MOVE_KIND_LABEL`:
     - Add `squad: "In squad"`.
3. **`frontend/src/pages/admin/AdminRealWorldMovesPage.tsx`**
   - Update `MovesResponse["counts"]` to include `"squad" | "arrivals" | "departures"` (keep optional/default `0` fallback for safety).
   - Add `"squad"` to `KINDS` and `KIND_VARIANT` (`squad: "neutral"`).
   - Add a **Direction filter** segmented control right beside the kind filter:
     - `ALL` (`All`)
     - `DEPARTURES` (`Departures ({counts.departures})`) — `m.case !== "arrival"`
     - `ARRIVALS` (`Arrivals ({counts.arrivals})`) — `m.case === "arrival"`
   - Update the `clubs` dropdown options to collect **both** `m.registered_club` and (when `m.real_club_on_transferx_id` is set) `m.real_club`, and filter rows where `m.registered_club === club || m.real_club === club` so selecting `"Chelsea"` shows both departures from Chelsea and arrivals at Chelsea!
   - Update the summary line above the toolbar to mention arrivals when present (e.g. `"{departures} departures · {arrivals} arrivals into TransferEx clubs"`).
   - In the table's **`On TransferEx`** column:
     - When `m.case === "arrival"` (`!m.registered_club`), render `<Badge variant="neutral">External</Badge>` (instead of a bare `"—"`).
   - In `applyMoves(moves)`:
     - When applying a single arrival (`one && one.case === "arrival"`):
       - Title: `Register ${one.name} at ${one.real_club ?? "his new club"}`
       - Message: `${one.name} will be added to ${one.real_club ?? "the club"}'s TransferEx squad with an unconfirmed contract for the club to review. The club is told. No money moves.`
       - Confirm label: `"Register player"`
     - When bulk-applying a mix or multiple arrivals, use honest copy covering both departures and arrivals (`"Each player's TransferEx registration is updated to match API-Football..."`).
   - In `dismissMove(m)`:
     - When `m.case === "arrival"`:
       - Title: `Keep ${m.name} unregistered on TransferEx`
       - Message: `He stops being reported as an arrival at ${m.real_club ?? "that club"} until API-Football shows him at a different club.`
       - Confirm label: `"Dismiss arrival"`
   - Ensure full design-system compliance (`text-caption` / `text-small` / `text-body`, no `uppercase`, no opacity tints).

**Tests to add / run:**
- Create `frontend/src/pages/admin/AdminRealWorldMovesPage.test.tsx`:
  - Renders both departures and arrivals; shows `External` badge in `"On TransferEx"` column for arrivals.
  - Direction filter (`Arrivals` / `Departures`) and club filter (`Chelsea` matches both Chelsea departures and Chelsea arrivals) filter rows accurately.
  - Clicking `Apply` on an arrival calls `POST /admin/real-world-moves/apply` with the player ID and reason.
  - Incoming `loan` arrival has disabled checkbox, no `Apply` button, and displays the `apply_blocked` reason.
- Run in separate containers:
  - `tsc -b`
  - `vitest run src/pages/admin/AdminRealWorldMovesPage.test.tsx src/test/designSystem.test.ts`

**Commit 4 message:** `Support real-world arrivals in AdminRealWorldMovesPage`

---

### Step 5 — Docs Sync & Local End-to-End Verification

1. **Update docs (`documentation-standards` skill):**
   - `docs/product/decisions/0009-real-world-moves-flagged-applied-by-staff.md`: add an `## Update, 2026-12-20: real-world arrivals` section documenting arrival detection (`EXTERNAL` → playable TransferEx club), incoming loan blocking, and canonical `WorldTeam → Club` routing.
   - `docs/CHANGELOG.md`: add concise entries under `Added` / `Changed` / `Fixed`.
   - `docs/IMPLEMENTATION_STATUS.md`: note canonical `WorldTeam → Club` routing and real-world arrival review.
   - Mark this spec's frontmatter `status: Implemented YYYY-MM-DD` and update its row in `docs/feature_spec/README.md`.
   - Update `docs/SESSION_HANDOVER.md`.
2. **Rebuild local Docker containers & verify live:**
   - `docker compose up -d --build api frontend`
   - Verify via `curl`:
     - `GET http://localhost:8001/world/teams/by-vendor/49` returns Chelsea with `club_id: "970d5a8e-b6db-42a6-ae90-c16d4b38b7ac"`.
     - `GET http://localhost:8001/world/teams/by-vendor/529` (Barcelona) returns `club_id: null`.
     - `GET http://localhost:8001/world/teams/7b3ba282-904a-4f7a-a655-180ba9669ea8` returns Chelsea with `club_id`.
   - Verify in browser (`http://localhost:5173`):
     - Clicking **Chelsea** in any club's Fixtures tab navigates to `/clubs/970d5a8e-...` (NOT `/world/teams/...` and never shows *"Not on TransferEx"*).
     - Visiting `/world/teams/7b3ba282-904a-4f7a-a655-180ba9669ea8` directly redirects to `/clubs/970d5a8e-...`.
     - Opening **E. Emegha** shows Chelsea linking to `/clubs/970d5a8e-...`.
     - Opening `/admin/real-world-moves` as superuser shows **Arrivals** including **E. Emegha → Chelsea** (`Playing there`), with **Apply** / **Dismiss** actions working.

**Commit 5 message:** `Docs: document canonical club routing and real-world arrivals`

---

## 4. Acceptance Criteria Checklist

- [ ] No playable TransferEx club can ever be viewed on `/world/teams/:id` or display a `"Not on TransferEx"` badge.
- [ ] Clicking any playable TransferEx club in `FixturesPanel` navigates directly to `/clubs/{club_id}`; clicking an outside club (e.g. Barcelona, Bayern) still navigates to `/world/teams/{id}`.
- [ ] Visiting `/world/teams/{id}` directly for a playable club redirects (`replace`) to `/clubs/{club_id}` without fetching `/world/teams/{id}/players`.
- [ ] `POST /players/{id}/bring-in` rejects players whose `WorldTeam` matches a playable club.
- [ ] `GET /world/teams/{id}/players` excludes players who have an active TransferEx `current_club_id`.
- [ ] `GET /admin/real-world-moves` reports `EXTERNAL` players who have joined playable TransferEx clubs (including E. Emegha → Chelsea) under `case: "arrival"`.
- [ ] Incoming `loan` arrivals are `apply_blocked` and cannot be registered as permanent TransferEx contracts.
- [ ] Applying an arrival registers the player (`status = CONTRACTED`, active unconfirmed `Contract`, audited, club notified to `/club/squad-check`) with zero money moved.
- [ ] Dismissing an arrival suppresses it cleanly until API-Football points at a different club.
- [ ] `real_world.alert_clubs()` skips arrivals cleanly without error or misleading notifications.
- [ ] All backend tests (`test_canonical_club_routing.py`, `test_real_world.py`, `test_players.py`, `test_p0_public_leaks.py`) pass.
- [ ] Frontend `tsc -b` has 0 errors, all new & affected Vitest suites pass, and `designSystem.test.ts` reports `design allowlist: 0 files {}`.

---

## 5. Out of Scope

- **Do NOT** auto-register real-world arrivals during `stats-worker` / nightly refresh (violates ADR 0009).
- **Do NOT** add a database migration or FK column on `world_teams` (the shared `club_teams(playable_only=True)` resolver handles all 20 playable clubs cleanly without schema changes).
- **Do NOT** redirect non-playable clubs (`Club.playable == False`, e.g. relegated Championship clubs) to `/clubs/{id}` — they remain outside the active transfer pool until made playable.
- **Do NOT** automatically run `apply_move` against the local or production database as part of implementation — leave applying moves to staff (or user confirmation).
