---
title: "Feature Specs"
last_updated: 2026-12-30
status: Active
owner: "TODO — assign a Product Owner"
---

# Feature Specs

## Purpose

Implementation-ready specifications for upcoming builds — the bridge between a Linear ticket (which says *what and why*, briefly) and the code (which says *how*, after the fact). A spec in this folder is written so that an engineer or an AI coding agent with no prior context can implement the feature and verify their work against the spec's success criteria, without needing the conversation that produced it.

## Scope

In scope: one file per feature, containing decided scope, exact data/model/API/UI specifications, worked examples, and success criteria to review an implementation against.
Out of scope: current-state documentation (that's the six main areas — see [`../README.md`](../README.md)), ticket-level tracking (Linear), decision records for shipped work ([`../product/decisions/`](../product/decisions/README.md) and [`../architecture/decisions/`](../architecture/decisions/README.md)).

## How specs relate to the rest of `/docs`

A spec is a **point-in-time build document, not living state**. To keep it from becoming a second, conflicting source of truth:

- While a feature is unbuilt, its spec is the authority on what to build (`status: Active`).
- Once shipped, the implementer updates the product/architecture/engineering docs per the [`documentation-standards`](../../.claude/skills/documentation-standards/SKILL.md) skill, sets the spec's `status` to `Implemented`, and from then on the main docs are the truth — the spec is kept for history and review context only.
- If implementation deviates from the spec, record the deviation in the spec's changelog section before marking it `Implemented` — don't leave the spec silently wrong.

## Specs

Statuses verified against the code and `CHANGELOG.md` on 2026-10-11. Once a spec is implemented, the main docs are the truth and the spec is kept for its decisions, rules and deviations. Build-only files (HTML prototypes, session plans, screenshots) are removed after shipping; git history keeps them.

**In progress or planned**

| Spec | Status |
|---|---|
| [`app-refresh/`](./app-refresh/README.md): square corners, one job per colour, one blue button per page and clearer next steps, on every page. Mocks and pictures in the same folder | Implemented 2026-12-26; differences from the pictures in its section 13 |
| [`canonical-club-routing-and-real-world-arrivals/`](./canonical-club-routing-and-real-world-arrivals/README.md): canonical `WorldTeam → Club` routing (fixtures, world-team redirect, player links), `bring-in` guard, external world-team squad hygiene, and real-world arrival detection/apply/dismiss (ADR 0009 extension) | Implemented 2026-12-20 |
| [`phased-plan-2026-q4/`](./phased-plan-2026-q4/README.md): the current plan, Phase 0 to Phase 5, and the decisions needed. [Phase 0 runbook](./phased-plan-2026-q4/phase-0-runbook.md) for the real-phone test | Active: Phases 0, 1 and 3 done (except the phone test and two-factor sign-in); 2, 4, 5 not started |
| [`club-dashboard/`](./club-dashboard/README.md): the Dashboard as the club's front door: its band in its own colours, Needs you, Money, Your squad, Transfers in progress | Built 2026-11-22; layout superseded 2026-12-07 by `simplified.md` |
| [`club-dashboard/simplified.md`](./club-dashboard/simplified.md): the Dashboard simplified to three questions: Your transfers, At a glance, For you. It replaces the built layout and keeps the club colours. Mock (Option A) in the same folder | Built 2026-12-07 (branch `dashboard-simple`) |
| [`marketing-page/`](./marketing-page/README.md): TransferEx's public marketing page at `/` for signed-out visitors, with "Book a demo" and a contact form. For internal demos first; what's ahead of the product is listed in its §16. Mock in the same folder | Built 2026-12-12 (branch `marketing-page`); internal demos only until its §16 is clear |
| [`leagues-and-club-teams/`](./leagues-and-club-teams/README.md): the Championship, League One and League Two (Phase A); a club as an organisation with teams (B); women's teams (C); with the business decisions they need | Draft: decisions D1 to D6 needed; nothing built |
| [`ai-analyst/`](./ai-analyst/README.md): Ask TransferX as an analyst: read-only, club-scoped tools, tables, charts, Excel, "Ask about this" | Phases A and B built; Phase C not started |
| [`valuation/`](./valuation/README.md): the fair-value model ([`model.md`](./valuation/model.md)), market data and the last-fee anchor, the `market-v3` plan and log, and the draft [`market-v4.md`](./valuation/market-v4.md) | `market-v2` shipped 2026-10-07, calibrated 2026-10-17; `market-v3` built 2026-11-10 and switched off, as it did worse in the 2026-11-22 production backtest; `market-v4` draft 2026-12-30: only its duplicate statistics fix is built |
| [`deal-feasibility.md`](./deal-feasibility.md): "Can we sign him?", how realistic a signing is for the viewing club, as a band with reasons | Built 2026-12-30, without the optional AI explanation; D1 (rules checked by two football people) and D2 (rival clubs) open |
| [`club-facts.md`](./club-facts.md): contracts ending, regulars by position, who hardly plays, and who has joined and left at another club, from data already held | Built 2026-12-30 |
| [`news-headlines.md`](./news-headlines.md): recent, sourced headlines about players and clubs | Draft 2026-12-30; last of the three; decisions D1 to D3 needed first |
| [`scheduled-data-refresh.md`](./scheduled-data-refresh.md): twice-daily API-Football refresh in the `stats-worker`, Admin Jobs and Errors, request health, Slack | Live 2026-10-11; Slack webhook pending |
| [`daily-qa-agent/`](./daily-qa-agent/README.md): a nightly browser run over every page and three workflows, with findings kept private; then, if it earns it, an AI tester | Draft 2026-12-30; test data and crawler built 2027-01-02; decisions D1 and D2 needed first |
| [`injury-availability-risk-profile.md`](./injury-availability-risk-profile.md): an availability risk score per player | Not built as specified (availability is on the ledger and in the valuation) |
| [`demo-scenario-generator.md`](./demo-scenario-generator.md): demo deals at every stage | Phase 1 built; M1–M4, S1–S2 not built |
| [`demo-mode.md`](./demo-mode.md): try transfers on real data against house clubs, then reset | Step 1 built (runs, journal, reset, play-as) |

**Implemented (kept for decisions, rules and deviations)**

| Spec | Implemented |
|---|---|
| [`move-reminders/`](./move-reminders/README.md): chase whoever holds the move on an offer, deal or enquiry; escalate after two ignored reminders or a week; automatic reminders at 3 and 7 days | 2026-11-12 |
| [`type-and-colour/`](./type-and-colour/README.md): seven text roles with a 13px floor, one meaning per colour, one compact money format, and the guard test | 2026-11-11 |
| [`player-actions/`](./player-actions/README.md): one blue button, the top bar as navigation and the player page's actions by situation | 2026-11-10 |
| [`transfers-board-mobile/`](./transfers-board-mobile/README.md): the Transfers board as a list grouped by whose move it is below 1280px (stage bars, stage chips, a ⋯ menu), a roomier board from 1280px (empty columns collapse, a "Waiting on you" strip); the name banner on the Dashboard only | 2026-11-14 |
| [`browse-players-focus/`](./browse-players-focus/README.md): Browse Players, players first (search, toolbar, chips, filters sheet, phone rows), plus server sort, image fallbacks and the grid fix | 2026-11-09 |
| [`offer-room-focus/`](./offer-room-focus/README.md): the offer page, answer first (status card, counter sheet, where it stands, Raise your offer) | 2026-11-09 |
| [`deal-room-focus/`](./deal-room-focus/README.md): the deal room, answer first (header, status card, progress, sections) | 2026-11-08 |
| [`lite-mode/`](./lite-mode/README.md) (with [`BACKEND.md`](./lite-mode/BACKEND.md)): Lite mode for directors | 2026-10-04, L1–L8 |
| [`mobile-notifications/`](./mobile-notifications/README.md) (with `HANDOFF.md`): phone notifications | 2026-10-04 |
| [`player-profile-ledger/`](./player-profile-ledger/README.md) (with `HANDOFF.md`, cited by the code): the season ledger | 2026-10-01 |
| [`my-club-compact-squad/`](./my-club-compact-squad/README.md) | 2026-10-02 |
| [`compact-sidebar/`](./compact-sidebar/README.md) | 2026-10-02 |
| [`real-world-loans.md`](./real-world-loans.md): recording real-world loans in three directions, and what happens when each ends (written after the fact) | 2026-12-20 |
| [`loan-transfers.md`](./loan-transfers.md) | 2026-08-25 to 09-28 |
| [`club-team-roles-and-onboarding.md`](./club-team-roles-and-onboarding.md) | 2026-07-10 |
| [`valuation/fair-value-vs-asking-signal.md`](./valuation/fair-value-vs-asking-signal.md): the signal, endpoints and rules (the engine is now v2) | 2026-07-07 |

## Related documents

- [`../README.md`](../README.md) — documentation system conventions
- [`../product/roadmap.md`](../product/roadmap.md) — where these features sit in the plan
