---
title: "API Reference"
last_updated: 2026-12-27
status: Active
owner: "TODO — assign a Technical Owner"
---

# API Reference

## Purpose

Where the authoritative API reference lives, and a map of URL prefixes to modules. Endpoints aren't listed by hand: FastAPI generates the reference from the code, so it can't go stale.

## Scope

In scope: the live reference and a prefix map.
Out of scope: a hand-kept endpoint list.

## Table of Contents

- [Live reference](#live-reference)
- [Prefix map](#prefix-map)
- [Related documents](#related-documents)

## Live reference

Swagger UI at `http://localhost:8001/docs` locally, and the raw schema at `/openapi.json`.

## Prefix map

Verified against the router mounts in `backend/app/main.py` on 2026-11-10.

| Prefix | Module |
|---|---|
| `/auth` | Sign-in, refresh, sessions and devices, invitations (`/auth/invitations/{token}`), password reset, account data |
| `/users/me/preferences` | Lite and display preferences (`lite`) |
| `/clubs` | Clubs, `/clubs/me/*` (membership, staff, finance, commitments, contract cliff, squad check, dashboard, approvals and the approval policy). `GET`/`PATCH /clubs/me` carry `brand_primary` and `brand_secondary` (`#RRGGBB`, upper case; `""` clears one; `CLUB_ADMIN` to set). They're never on the public club views |
| `/players` | Players, the market, contracts, ledger, invitations; batch stats and form under `/players/stats/batch` and `/players/form/batch` |
| `/sales` | Listings (open to offers; auctions and bids retired, product ADR 0011) |
| `/offers` | Offers, counters, messages, the order book |
| `/enquiries` | Enquiries; `/enquiries/approach`: a player's club asks another if it wants him |
| `/deals` | Deals, the deal room, paperwork, personal terms, audit log |
| `/transfers` | Public transfer activity; `/transfers/window` for transfer windows (`/status` for the signed-in club's country or `?country=`, `/coverage` for staff: each country's windows and gaps) |
| `/loans` | Loans (also under `/clubs/me/loans` and `/admin/loans`) |
| `/board` | The Transfers board |
| `/conversation`, `/conversations` | One conversation per transfer, or a question between colleagues; the whole list for a club, agent or player, and how many have something new |
| `/lite` | Lite home, buy page (search by name, the club's shortlist and players of interest, shortlist add and remove), offer cards, held sends, team contact, email confirmations |
| `/demo` | Demo mode: your run (start, reset, keep, house clubs' speed and rivals), house clubs and play-as, making a house club answer an offer now; staff side under `/admin/demo` ([spec](../feature_spec/demo-mode.md)) |
| `/ai` | The assistant, Ask TransferX (`/ai/ask`), the analyst (`/ai/analyst`, `/ai/analyst/export`) |
| `/valuation` | Fair-value reads and staff recompute. Responses carry `fee_anchor` (the last-fee anchor's result and reason; `null` on `market-v2` rows, which is every row while `VALUATION_FEE_ANCHOR_ENABLED` is off) and `last_transfer` with `basis` (a staff-entered fee's source is labelled "Staff-entered"; its note stays in the admin endpoints) |
| `/agents`, `/mandates`, `/negotiations` | Agents, mandates, agent negotiation messages |
| `/scouting` | Shortlists and interest |
| `/notifications` | Notifications, preferences, push subscriptions |
| `/verification` | Verification requests |
| `/world`, `/fixtures`, `/stats`, `/vendor` | Reference data, fixtures, stats, API-Football syncs |
| `/fx` | Exchange rates for display |
| `/deadline` | Deadline day: the club's open transfers against the window's close (club members) |
| `/search` | Global search (⌘K, shortlists); signed-in only |
| `/analytics` | Usage events |
| `/admin` | Staff administration, including `/admin/jobs`, `/admin/errors`, `/admin/health` and `/admin/real-world-moves` (list, bulk apply, dismiss, collapse a deal and apply), `/admin/deals/{id}/…` (staff tools for a stuck deal; `/test` marks a test transfer), and `/admin/players/{id}/transfer-fees` (list, add and remove staff-entered fees; superuser only) |
| `/public/contact-requests` | The marketing page's form (`POST`, no sign-in): a demo request (`kind: DEMO`, role required) or a message (`CONTACT`, message required). 201 `{"ok": true}`; 422 per field; 429 after 5 an hour per visitor or 20 a day per email; a filled `website` honeypot gets 201 and nothing is kept. Staff list them at `GET /admin/contact-requests?handled=&page=` and mark one with `POST /admin/contact-requests/{id}/handled` (superuser only). Deleted after a year ([spec](../feature_spec/marketing-page/README.md)) |
| `/monitoring/client-errors` | Browser error reports |
| `/health` | Liveness check |
| `/ws` | WebSocket |

## Related documents

- [`../architecture/backend-architecture.md`](../architecture/backend-architecture.md): what each module owns
