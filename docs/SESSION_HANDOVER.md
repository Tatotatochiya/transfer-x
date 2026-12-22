---
title: "Session Handover"
last_updated: 2026-12-22
status: Active
owner: "TODO — assign a Documentation Owner"
---

# Session Handover

## Purpose

The single, current handover note between one working session and the next, human or Claude. Read it at the start of every session, right after [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md).

## Scope

In scope: the latest session's summary, what's in motion now.
Out of scope: history ([`CHANGELOG.md`](./CHANGELOG.md)). This file is overwritten, not appended to.

## How this file works

Overwritten at the end of each session by the [`session-lifecycle`](../.claude/skills/session-lifecycle/SKILL.md) skill. It holds exactly one thing: the latest summary.

## Latest Session Summary

## Session Summary — 2026-12-22 (2026-12-21 review: stages 1 to 5)

**Completed work:**
- Reviewed Antigravity's last 48 hours and the whole project: [`reviews/2026-12-21-antigravity-48h-and-full-project-review.md`](./reviews/2026-12-21-antigravity-48h-and-full-project-review.md) (TX-01 to TX-39; the tracker's last column says what's fixed).
- Stage 1 (PR #122): CI runs every backend test on Postgres in eight shards.
- Stage 2 (PRs #123 to #127): the leaks TX-01 to TX-04.
- Stage 3 (PR #128): user-visible fixes TX-08, 10, 11, 16, 25, 38.
- Stage 4 (PR #129): sign-in throttle and two-factor sign-in (TX-05), documents in Postgres (TX-06), one deal per player past personal terms (TX-13), mutual cancellation (TX-17), job locks and entrypoint (TX-24). Migration 0130.
- Stage 5 (this branch): TX-20, 21, 22, 23 (partly), 28, 30, 31, 32, 33, 35, and audit of medical-note reads. Migration 0131.

**Important decisions:**
- Two-factor: optional for everyone, asked of owners, Sporting Directors, Finance and TransferEx staff, and required 14 days after each is first asked. Rotating `JWT_SECRET_KEY` resets everyone's two-factor.
- The refresh-token cookie waits for a custom domain (the app and API are different `*.up.railway.app` sites).
- Deal documents are stored in Postgres, not object storage.
- Migration 0131 sets "Hide amounts" on for every existing user: nothing records who chose to show them.
- Stats batch endpoints stay open to signed-out visitors (the market and club pages use them) but return only players the viewer may see.
- Branch protection on `main` was declined (2026-12-21).

**Outstanding work:**
- Waiting on the product owner: confirm D1 to D5 (TX-15; written up as built in [`transfer-lifecycle.md`](./product/workflows/transfer-lifecycle.md)), the business model (TX-37), terms, privacy policy and data agreement (TX-07), and the finance and governance items TX-12, 18, 19, 27.
- Waiting on a regulations expert: TX-09, 26, 29, 36. On a sporting director: the low-bid guard (TX-34).
- A wage is still accepted on permanent offers at the API. Refusing it is a bigger change than it looked: Lite sends one, it seeds personal terms, and the buyer's wage reservation comes from it. It needs its own change.
- Real-world loans (TX-23): inbound loans carry no wage; the bulk action uses one set of terms for every player ([spec](./feature_spec/real-world-loans.md)).
- Still in memory, so still one API process: the WebSocket connection list and the AI assistant's history and cache.

**Risks:**
- After the stage 4 deploy, approvers see a two-factor banner; it becomes required 14 days later. Anyone who loses their phone and recovery codes needs staff to reset it, and there's no staff tool for that yet.
- PRs #128 and #129 were merged before every CI shard had finished. Both passed afterwards.

**Recommended next task:**
- Add a staff action to reset a person's two-factor (audited), before the 14 days run out.

## Related documents

- [`PRODUCT_SPEC.md`](./PRODUCT_SPEC.md): read first
- [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md): verified state and gaps
- [`CHANGELOG.md`](./CHANGELOG.md): history
