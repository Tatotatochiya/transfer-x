---
title: "Permissions Model — Risk Posture"
last_updated: 2026-12-27
status: Active
owner: "TODO — assign a Security Owner"
---

# Permissions Model — Risk Posture

## Purpose

Describes what is and isn't protected in TransferX today from a confidentiality/access standpoint — the risk-facing view. For how authentication and authorization are technically implemented, see [`../architecture/authentication-and-permissions.md`](../architecture/authentication-and-permissions.md); this document doesn't repeat that mechanism, only assesses it.

## Scope

In scope: confidentiality boundaries between parties (e.g. clubs, agents, players), and known gaps.
Out of scope: implementation mechanism (see [`../architecture/authentication-and-permissions.md`](../architecture/authentication-and-permissions.md)).

## Table of Contents

- [Confidentiality boundaries](#confidentiality-boundaries)
- [Known gaps](#known-gaps)
- [Related documents](#related-documents)

## Confidentiality boundaries

**Verified 2026-07-04, rows updated 2026-10-11** against the code (see [`CHANGELOG.md`](../CHANGELOG.md) for the fixes that closed the gaps this table used to list as open).

| Entity / field | Who can see it | Enforced in |
|---|---|---|
| Sale `reserve_price`, `best_bid`, `bid_count` | Seller club, staff. `minimum_next_bid` stays visible to everyone — a bidder needs it to place a valid bid at all. | `GET /sales`, `GET /sales/{id}` |
| Deal medical check | Status (pending, passed, failed): buyer club, seller club, mandated agent, the player, staff. **Notes** (health data, TX-04): only the buying club's DEAL_WRITE roles (OWNER, SPORTING_DIRECTOR, MANAGER), the player and staff. The selling club, agents, and scouts, finance and read-only staff get `notes: null` | `GET /deals/{id}/medical-check`, `GET /deals/{id}` (`medical_check`), `deals/router.py::_can_read_medical_notes` |
| Deal personal terms | Same participants as above, but the selling club gets them redacted: whether they exist, consent state and whose proposal, never the wage, signing bonus, length or signed copy (D2, TX-02). The same applies to the deal's `agreed_wage_weekly`, `signing_bonus` and `contract_length_years`, the personal-terms rounds in `term_proposals`, the wage in the terms history and the wage in the order book. On a loan, the wage and its split stay visible to both clubs | `GET /deals/{id}/personal-terms`, `GET /deals/{id}`, `GET /deals/{id}/term-proposals`, `GET /deals/{id}/versions[/diff]`, `GET /sales/{id}/order-book` |
| Deal detail (stage, terms, notes, clauses, etc.) | Same participants as above | `GET /deals/{id}` |
| Deal commission terms (`agent_commission_pct`/`amount`, `commission_payer`, `commission_agent_id`) and `GET /deals/{id}/agent-negotiation` | Buyer club, mandated/invited agent, staff — **not** the player and **not** the selling club (matching `term_proposals`) | `GET /deals/{id}`, `GET /deals/{id}/agent-negotiation` |
| Deal audit log (+ CSV export) | Same participants as the deal itself, with actor UUIDs resolved to display labels in both the JSON response and the CSV | `GET /deals/{id}/audit-log`, `GET /deals/{id}/audit-log/export.csv` |
| Player registration/ownership | A club can only list a player for sale, or accept a transfer naming them as seller, if that player is actually registered to them (active contract, or — before a contract exists — whichever club created the player record) | `POST /sales`, `POST /offers/{id}/accept` |
| Setting personal terms (`PUT /deals/{id}/personal-terms`) | The mandated agent for that specific deal (verified against `AgentNegotiation.agent_id`, not just "any agent"), or the buying club when there's no mandate, or staff | `backend/app/deals/router.py::set_personal_terms` |
| Consenting to personal terms | The player if he has an account; his mandated agent whether or not he has one; with neither, the buying club, attaching the signed terms (product ADRs 0002, 0006, 0007) | `POST /deals/{id}/personal-terms/player-consent` and the club-records-consent path |
| Advancing a deal's stage, and paperwork | The relevant party for each transition; the mandated agent for `AGENT_NEGOTIATION → PERSONAL_TERMS`. `PAPERWORK` is a club checklist: both clubs sign, and the buyer records a passed medical and submits registration. The last step confirms the deal. Staff can override | `deals/router.py::advance_deal`, the paperwork endpoints |
| Staff deal access (deal detail, deal room, audit log + CSV, medical check, personal terms) | Staff of the buyer/seller club see exactly the club-side view their owner sees (commission fields included — they're club business). Staff of an *unrelated* club get 403 like any stranger. Every club-side **write** additionally requires the `DEAL_WRITE` capability — READONLY/SCOUT staff see everything except medical notes (above), change nothing | `room_service.is_deal_participant` (owner-or-staff) + `app/clubs/capabilities.py` |
| Club write actions by role (market, deals, scouting, club admin) | Enforced by a single capability matrix — see the table in [`../architecture/authentication-and-permissions.md`](../architecture/authentication-and-permissions.md#club-roles). Every previously-ungated club write (offer negotiation messages, squad player edits, player/contract creation) now carries a capability gate | `require_club_capability` / `ensure_club_capability` at every club write route |
| Staff invitations | The raw invitation token is never stored (sha256 hash only), returned exactly once at creation, single-use, dead after expiry/revocation/acceptance — preview and accept return an identical 404 for every invalid state, so there is no oracle on *why* a token failed. Inviting an email that already has an account is refused (409); account-linking is deliberately out of scope | `clubs_service.create_staff_invitation` / `get_live_invitation_by_token` |
| Spending approvals | A pending approval stores the validated payload only — nothing is reserved or executed at capture. Deciding requires `APPROVE_ACTIONS` (owner/sporting director); the requester can only cancel their own. Execution re-validates budget/window/auction state from scratch, so an approver can never resurrect an action against stale state | `app/approvals/service.py` |
| Notification routing by role | Club-directed deal/offer/bid events reach OWNER + SPORTING_DIRECTOR + MANAGER; scouting/market events additionally reach SCOUT; account/administrative events (verification, staff joins) reach the owner only. READONLY staff receive none — they observe, they're not worked | `notifications/service.py::club_recipient_user_ids` |
| Anonymous buyer | A buyer who approaches anonymously is shown to the seller as "A {league} club"; ids and names are masked server-side in every offer, enquiry, order book, board card and AI fact. What the same club said by name about the player is kept in a separate conversation until a deal. Revealed only on acceptance ([ADR 0004](../architecture/decisions/0004-anonymous-buyer-masked-server-side.md)) | `offers/service._offer_response`, `common/masking.py`, `conversation/service._side_of` |
| Which person at a club wrote a message | Their own club only; the other club, the agent and the player see the club | `conversation/service.messages_for`, `deals/room_service.comment_label` |
| Commission talks between the buying club and the agent (`CLUB_SIDE`) | Buying club and the agent, **not** the selling club or the player | `agents/negotiation_messages.py`, `conversation/service.py` |
| Messages between a player and their agent (`PLAYER_SIDE`) | The agent and the player, **not** either club | `agents/negotiation_messages.py`, `conversation/representatives.py` |
| What the clubs said before a deal (enquiry, offer messages) | The two clubs, **not** the agent or the player | `conversation/representatives.py` |
| A question between colleagues | The person who asked and those asked, while they're at the club; **not** the rest of the club | `conversation/questions.py` |
| That a club the seller writes to has an anonymous enquiry or offer open | Nobody: the approach goes through as if there were none | `enquiries/service.create_approach` |
| A club's contract terms (wage, signing date, notes, its own valuation) | Employment terms (`wage_weekly`, `start_date`): holding club, staff, the player himself, and his mandated agent. Club-internal fields (`club_valuation`, `notes`): holding club and staff **only** (never rival clubs, agents, or the player). Rival clubs see only what's public: end date and release clause | `players/service.contract_for_viewer`, Lite `offer_draft`, AI `player-search` and `offer-check`; `tests/test_contract_confidentiality.py`, `tests/test_p0_confidentiality.py` |
| "Can we sign him?" (band and reasons) | Members of the viewing club, about its own chances; it uses that club's budget. Agents, players and staff without a club get 403. It never moves with the seller's finances or private contract terms, another club's offers, deals or shortlists, or a listing that shuts the viewer out | `GET /players/{id}/feasibility`, `POST /players/feasibility/batch`; `tests/test_feasibility.py` |
| Club facts (contracts ending, regulars, who hardly plays, who joined and left) | Club members only; visitors 401, agents, players and staff without a club 403. Built only from what a club already sees about another, so it never moves with open deals, offers, listings, wages or budgets. A private player is only in his own club's facts | `GET /clubs/{id}/facts`, `GET /players/{id}/club-facts`; `tests/test_club_facts.py` |
| Private deal-room comments (`BUYER_ONLY` / `SELLER_ONLY`) | Only members of the owning club and staff — notifications for mentions and replies are filtered to participants allowed to read that audience | `deals/room_service.filter_recipients_for_audience`, `tests/test_p0_confidentiality.py` |
| Private club shortlists | Owning club only — never disclosed to agents via client alerts and club-scoped on AI shortlist reviews | `mandates/alerts_service.py`, `ai/service.review_shortlist`, `tests/test_p0_confidentiality.py` |
| Interest in a club's own players | Counts only (enquiries, offers, bids, shortlists, profile views), never which clubs | `ai/analyst/tools.py::interest_in_my_players` |
| The AI assistant and Ask TransferX | Facts are built server-side from what the asking club may see; the model never queries data itself; figures are computed by TransferX ([ADR 0006](../architecture/decisions/0006-ai-assistant-advises-from-scoped-facts.md)) | `app/ai/` |
| Monitoring data (job logs, error events with tracebacks and request context) | TransferX staff only; limited retention; Slack gets titles and counts only | `app/monitoring/router.py` (`get_current_superuser`) |
| "View as this club" | Staff, read-only, 30 minutes, reason required and audited | `admin` view-as; `get_current_user` refuses writes |

## Known gaps

Verified 2026-12-19.
- **Verification gates few actions.** Staff-invited clubs are auto-verified and only verified agents can create new global players via roster import or vouch for free-agent verification, but most market/deal actions still do not require verification.
- **Two-factor sign-in isn't built,** including for people who can approve or complete deals.

## Resolved gaps

- **2026-12-19 — Agent mandates now require confirmation (`TRA-144`, migration `0122`) and agent self-registration is off by default (`ALLOW_AGENT_SELF_REGISTRATION=false`).** Mandates created when `MANDATE_REQUIRES_CONFIRMATION` is on start `PENDING` until confirmed by the player, their club admin, or TransferX staff.

- **2026-09-28 — Player identity claims weren't attested** (TRA-143). Anyone could register as a player by picking a record. Players now join only by their club's invitation, and self-registration is refused (product ADR 0007).
- **2026-09-27 — Medical and paperwork were staff-only.** Clubs now run the paperwork checklist, and the buyer records the medical.
- **2026-07-10 — Deal access was per club-owner-account only** (TRA-146): staff of a participant club couldn't open their own club's deals at all. Fixed together with capability enforcement (TRA-151) in that order deliberately — widening visibility *before* role-gating writes would have silently granted read-only staff full deal-write access. A regression test pins the invariant: READONLY staff with deal visibility gets 403 on every deal-write endpoint.
- **2026-07-05 — No UI existed to set a deal's medical check.** The backend endpoint (staff-only) was always fully functional, but nothing called it, so a `FAILED` medical (the only thing that blocks `PAPERWORK → CONFIRMED`) could previously only be recorded via direct API access. `DealDetailPage` now shows a Medical Check panel — read-only status/notes for every deal participant, with a staff-only edit control.
- **2026-07-04 — `AuditEvent.actor_user_id` used to be effectively always null** — no write path populated it. Every audit-emitting action now threads the caller's user id through; the JSON `GET /deals/{id}/audit-log` endpoint also gained the actor-label resolution the CSV export already had.

## Related documents

- [`../architecture/authentication-and-permissions.md`](../architecture/authentication-and-permissions.md) — the technical mechanism
- [`data-privacy-and-legal.md`](./data-privacy-and-legal.md) — the legal dimension of data exposure
- [`../product/personas.md`](../product/personas.md) — the parties whose confidentiality this document protects
