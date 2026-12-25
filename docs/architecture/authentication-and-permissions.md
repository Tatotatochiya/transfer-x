---
title: "Authentication & Permissions"
last_updated: 2026-12-25
status: Active
owner: "TODO — assign a Technical Lead"
---

# Authentication & Permissions

## Purpose

Documents **how** authentication and authorization are technically implemented. For **what is and isn't protected** — the risk/confidentiality posture rather than the mechanism — see [`../security-and-compliance/permissions-model.md`](../security-and-compliance/permissions-model.md). That split is deliberate: this document is implementation-facing, that one is risk-facing, and each has a single owner concern.

## Scope

In scope: authentication mechanism (JWT), the role/type model, and how authorization is enforced in code.
Out of scope: which specific endpoints have permission gaps today (tracked in the live backlog and summarized in [`../security-and-compliance/permissions-model.md`](../security-and-compliance/permissions-model.md), not duplicated here).

## Table of Contents

- [Authentication](#authentication)
- [Account types](#account-types)
- [Club roles](#club-roles)
- [Authorization pattern](#authorization-pattern)
- [Related documents](#related-documents)

## Authentication

JWT-based. Verified against `app/auth/` and `frontend/src/store/auth.ts` on 2026-12-22.

**Tokens**
- **Access token:** 60 minutes (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`), held in memory on the frontend.
- **Refresh token:** 30 days (`JWT_REFRESH_TOKEN_EXPIRE_DAYS`), kept in `localStorage`. `api.ts` uses it to fetch a new access token when a request gets 401. Two tabs refreshing at once no longer sign each other out.

**Sessions.** Each sign-in is a session (`sid` claim, `RefreshToken.session_id`). Account settings → Signed-in devices lists them. Signing out a device, or "Sign out everywhere else", takes effect at once: `get_current_user` checks the session on every request.

**Sign-in.**
- By email, or by username (the part before the "@"). A username shared by two accounts gets the same answer as a wrong password, so the answer doesn't say which usernames exist (TX-05).
- **Throttle (TX-05).** Five wrong passwords for one account, or thirty from one address, in 15 minutes, and further attempts get 429 for the rest of the window. The counts live in Postgres (`rate_limit_hits`, `app/common/rate_limit.py`), so they survive deploys and hold across processes. The password-reset limit (five per address and per email in 15 minutes) uses the same table. So does a limit of five wrong codes in 15 minutes on turning two-factor on or off and on making new recovery codes. Rows older than a day are deleted daily.
- Accounts come from invitations: clubs at `/join`, staff from the club's Team page, players from their club at `/join/player`. Self-registration is refused unless the `ALLOW_*_SELF_REGISTRATION` settings are on, which they are only in tests.

**Password reset.** A one-time link (hashed, 24 hours) that signs the person out everywhere once used.

**Two-factor sign-in (TX-05, `app/auth/two_factor.py`).** Authenticator-app codes (TOTP, RFC 6238: six digits, 30 seconds, one step of clock drift either way).
- **Who.** Anyone can turn it on in Account settings. When `TWO_FACTOR_REQUIRED_FOR_APPROVERS` is on (off by default, and off in production for now), club owners, staff roles with `APPROVE_ACTIONS` (Sporting Director, Finance) and TransferEx staff are asked to. With it off, no one is asked, held at set-up, or stopped from turning it off. The first time they're asked (sign-in or `/auth/me`) starts a 14-day grace period; after it, until it's on, `get_current_user` refuses everything except `/auth/me`, `/auth/2fa/*` and `/auth/logout` (403, header `X-Two-Factor: required`) and the app goes to set-up. They can't turn it off.
- **Set-up.** `POST /auth/2fa/setup` gives a secret and an `otpauth://` link; `POST /auth/2fa/enable` with a code turns it on and returns ten one-time recovery codes, shown once (stored as bcrypt hashes). `POST /auth/2fa/recovery-codes` replaces them; `POST /auth/2fa/disable` takes the password and a code.
- **Sign-in.** With it on, `POST /auth/login` returns a five-minute `two_factor_challenge` instead of tokens; `POST /auth/login/2fa` with the challenge and a code (or a recovery code) returns them. A code can't be used twice. Wrong codes are throttled like passwords.
- **Secrets** are encrypted with a key derived from `JWT_SECRET_KEY`: rotating that secret locks out everyone with two-factor on, recovery codes included, until staff reset theirs (Admin → Users). Not fixed yet (review S-02).
- **Lost phone and recovery codes.** TransferEx staff reset it from Admin → Users ("Reset two-factor", `POST /admin/users/{id}/two-factor/reset`). It needs a reason (audited as `user.two_factor_reset`), signs the person out everywhere, and emails them. Their 14 days start again. Staff can't reset their own; another member of staff does.

> **TODO (TX-05, deferred):** move the refresh token from `localStorage` to an HttpOnly, SameSite cookie. In production the app and API are on different `*.up.railway.app` sites, which browsers treat as third-party, so the cookie would be blocked. Do it once both are on one custom domain (decided 2026-12-22).

## Account types

Every `User` has a type: **Club**, **Agent** or **Player**. TransferX staff are superusers (`is_superuser`); `UserType.STAFF` exists but is never assigned. See [`../product/personas.md`](../product/personas.md) for what each role means at a product level.

## Club roles

A club is a team, not a login. The club's primary account is the **OWNER** (a `User`, not a `ClubStaff` row); staff members are separate `User` accounts (always `user_type = CLUB` — `UserType.STAFF` is a reserved, deliberately unassigned value) linked via a `ClubStaff` row carrying one of four roles. Capabilities are enumerated in a single static matrix in `app/clubs/capabilities.py` — the only source of truth; the frontend consumes it via `GET /clubs/me/membership` and never re-derives it.

| Capability | OWNER | SPORTING_DIRECTOR | MANAGER | SCOUT | READONLY |
|---|---|---|---|---|---|
| View club data (squad, finance, listings, offers, deals) | ✓ | ✓ | ✓ | ✓ | ✓ |
| `SCOUTING_WRITE` — shortlists, player interest | ✓ | ✓ | ✓ | ✓ | ✗ |
| `MARKET_WRITE` — sales, bids, offers (incl. negotiation messages), squad edits | ✓ | ✓ | ✓ † | ✗ | ✗ |
| `DEAL_WRITE` — deal lifecycle, terms, clauses, instalments, deal-room writes | ✓ | ✓ | ✓ † | ✗ | ✗ |
| `CLUB_ADMIN` — club profile edit, verification request | ✓ | ✓ | ✗ | ✗ | ✗ |
| `TEAM_MANAGE` — invite/remove staff, change roles, approval policy | ✓ | ✗ | ✗ | ✗ | ✗ |
| `APPROVE_ACTIONS` — decide pending spending approvals | ✓ | ✓ | ✗ | ✗ | ✗ |

† MANAGER money-committing market actions (place bid, create/accept offer, accept bid) at or above the club's optional `approval_threshold` are captured as pending approvals instead of executing — see the approvals flow below.

Viewing is not a capability — club data visibility comes with membership itself. Enforcement is `require_club_capability(cap)` (a FastAPI dependency) on club-only endpoints, or an inline `ensure_club_capability` call inside the club branch of mixed-caller endpoints (e.g. deal advance, personal terms). Shared surfaces like the deal room use `ensure_capability_if_club_member`, which no-ops for agents/players (they're authorized by the participant check instead). Check order everywhere: superuser bypass first, then owner → all capabilities, then staff → matrix, else 403.

**Staff onboarding** is invitation-based provisioning, never open signup: the owner invites by email + role; a single-use token (sha256-hashed at rest, 7-day expiry) is emailed and returned exactly once in the create response; the invitee sets their own password at `POST /auth/invitations/{token}/accept` and is logged straight in. Removal deletes the `ClubStaff` row **and** deactivates the `User` (`is_active=False`, checked on every request) — access dies immediately, live JWT or not. Removal also clears what the club left on the person's account rather than the club's (`clubs/service.py::_clear_club_work`): their notifications, push devices and deliveries, unused one-tap email decisions, Lite actions still waiting to be sent, and Lite's resume link. A removed staff member can later accept an invitation from another club on the same account (P2.2), and none of the old club's data follows them (TX-03). Their own settings (time zone, notification preferences) stay.

**Spending approvals** (per-club, single-amount policy on `ClubFinance.approval_threshold`, null = off): a captured action stores its validated payload in `pending_approvals` — nothing reserved, nothing executed. OWNER/SPORTING_DIRECTOR approve (re-executing with everything re-validated fresh; domain failures land `APPROVED_FAILED` with reason) or reject; the requester may cancel; requests last 24 hours: an hourly job expires them, and approving one past its time expires it instead of carrying it out. The approval row records both requester and decider.

## Authorization pattern

Two layers, applied together:

1. **Route-level gates**, via FastAPI dependency injection — `get_current_user` (any authenticated user), role-specific variants (`get_seller_user`, `get_buyer_user`), and per-resource helpers that resolve "is this caller a legitimate party to resource X" before the handler body runs (e.g. `room_service.is_deal_participant(db, deal, current_user)` for a deal — true for the buyer/seller club, the transferring player, staff, or an agent — resolved via *either* an existing `AgentNegotiation` row *or* a live `AgentDealInvitation`, so an invited agent isn't locked out of the deal room before their first negotiation write creates the negotiation record). A caller who fails this gets `403`, never a `404` that would misleadingly imply the resource doesn't exist.
2. **Response-level field-scoping**, for resources where different legitimate participants shouldn't see every field — e.g. `AgentNegotiation`'s club-side terms are hidden from the player and vice versa; `Deal`'s commission fields are hidden from the player. Built by passing the caller's role into the response-builder function (`_build_neg_response`, `_build_deal_response`, `_build_personal_terms_response`) rather than a separate serializer per role.

A resource with a real ownership concept (e.g. a `Player`) is validated the same way on writes that create or transfer that ownership — see `players_service.get_owning_club_id`.

Two further, narrower patterns layered on top of the above:

- **Staff bypass takes priority over role-specific checks, not just over the party check.** `advance_deal`'s router checks `current_user.is_superuser` first, before even looking at `user_type` — a superuser account has no club, agent, or player profile of its own (`scripts/create_superuser.py` creates a bare `User` row), so any check that assumes an underlying club/agent/player profile must be skipped for staff, not merely satisfied by one.
- **Who answers personal terms for the player** (product ADRs [0002](../product/decisions/0002-single-capture-point-for-personal-terms.md), [0006](../product/decisions/0006-buying-club-records-consent-for-unrepresented-player.md), [0007](../product/decisions/0007-players-join-by-invitation-agents-can-answer.md)):
  - the player himself, if he has an account;
  - his mandated agent, **whether or not** the player has an account;
  - with neither, the buying club, which records the answer and attaches the signed terms.

## Related documents

- [`../product/personas.md`](../product/personas.md) — what these roles mean at a product level
- [`../security-and-compliance/permissions-model.md`](../security-and-compliance/permissions-model.md) — confidentiality posture and known gaps
- [`backend-architecture.md`](./backend-architecture.md) — the `auth` module this document describes

## TransferX staff (admin panel) safeguards

Added 2026-10-03. Every admin endpoint requires a superuser (`get_current_superuser`). On top of that:

- **Audit trail.** Every change made from the admin panel writes an `AuditEvent` with an `admin.` action (`app/admin/audit.py`), in the same transaction as the change. That covers:
  - users: deletes, (de)activation, staff rights, reset links;
  - clubs: create, edit, delete and budgets;
  - club invitations, players, staff, broadcasts and imports;
  - cancelled sales and withdrawn offers;
  - transfer windows, verification decisions and AI prompt overrides.

  Vendor syncs keep their own record (`vendor_sync_runs`, with who started each run). Deal staff actions were already audited in the deals service.
- **Reasons.** Destructive actions require a reason of at least 5 characters, stored in the event's payload:
  - deleting a user or club;
  - deactivating a user, or granting or removing staff rights;
  - cancelling a sale, or withdrawing an offer;
  - changing a budget;
  - deleting a transfer window.
- **Lockout guards.** Nobody can deactivate themselves or remove their own staff rights. The last active staff account can't be deactivated, demoted or deleted.
- **Passwords.** Staff never set or see a password. They create a one-time reset link (`password_reset_tokens`, hashed, 24 hours, migration 0089). It is emailed when SMTP is set and shown to copy otherwise. Using it sets the password (8+ characters) and deletes every refresh token, signing the person out everywhere.
- **No bare accounts.** The admin "Create user" endpoint is removed: accounts come from invitations, so each arrives with its club, staff role or player record.
- **Staff are invited, not created.** "Invite staff" on a club's admin page sends the same `ClubStaffInvitation` as the club's own Team page (`POST /admin/clubs/{id}/staff`, `{email, role}`); the person chooses their password from the link. The old typed-password staff creation is gone.
- **View as this club** (`POST /admin/clubs/{id}/view-as`, reason required, audited as `admin.club.viewed_as`) mints a 30-minute access token as the club's owner with `ro` (read-only) and `act` (the staff member) claims, and no refresh token.
  - `get_current_user` and `get_optional_user` refuse every non-GET request on such a token with 403, before any endpoint runs.
  - The frontend opens it in a new tab via the URL fragment (`/view-as#view_as=…`), holds it in memory only, never touches the stored refresh token, and shows a read-only banner. `/auth/me` returns `viewed_by`.
- **Staff accounts.** `/auth/me` returns `has_club`. A superuser with no club gets the admin sidebar, and the app skips club-only requests for them (`/clubs/me`, membership, dashboard), which used to 404 or 403 on every page.
- **Audit log page.** `/admin/audit` (`GET /admin/audit-log`, `/facets`, `/export.xlsx`) lists every audit event, filterable. The Excel export (up to 50,000 rows) is itself audited.

