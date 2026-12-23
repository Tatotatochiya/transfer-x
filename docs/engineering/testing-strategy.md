---
title: "Testing Strategy"
last_updated: 2026-12-23
status: Active
owner: "TODO — assign a Technical Owner"
---

# Testing Strategy

## Purpose

How TransferX is tested, how to run the tests, and where the suites stand.

## Scope

In scope: frameworks, conventions, commands, CI, current totals.

## Table of Contents

- [Backend](#backend)
- [Frontend](#frontend)
- [Browser test](#browser-test)
- [CI](#ci)
- [Beyond the suites](#beyond-the-suites)
- [Current totals](#current-totals)
- [Related documents](#related-documents)

## Backend

**Framework.** Pytest with pytest-asyncio, in `backend/tests/` (113 files). Each test gets a fresh database built from the models (`tests/conftest.py`): in-memory SQLite by default, or Postgres when `TEST_DATABASE_URL` points at one (as in CI).

**Fixtures** register clubs through the API, and superusers are made by flagging a registered user. Self-registration is switched on for tests only.

**No outside calls.** Tests never call API-Football, a model, Slack, push or exchange rates: `conftest.py` blanks those settings, and tests that need them use fakes (e.g. a scripted `chat_with_tools`, a fake API client).

**Monitoring writes** (job runs, errors) are pointed at the test database, or at nothing, by an autouse fixture. They never reach a real database.

```bash
docker compose run --rm --no-deps -T api python -m pytest -q -p no:cacheprovider -W ignore tests/test_offers.py -k accept  # one file or test
docker compose run --rm --no-deps -T api python -m pytest -q -p no:cacheprovider -W ignore                                 # full suite on SQLite, about 14 minutes
```

**SQLite and Postgres differ.** Row locks, enum types and the order of rows a query returns without `ORDER BY` behave differently, so a test can pass locally and fail in CI. CI runs everything on Postgres; to reproduce it locally, run the suite with `TEST_DATABASE_URL=postgresql+asyncpg://…` against a throwaway Postgres 16. The full suite takes about 52 minutes on Postgres in one process.

## Frontend

**Framework.** Vitest with Testing Library, files beside the code as `*.test.ts(x)`. `src/test/utils.tsx` renders with the providers. Most tests mock `lib/api` directly; MSW is installed.

**Commands:**
- `npx tsc -b` is the type check, and part of the build. Use `-b`: plain `tsc --noEmit` checks nothing in this project.
- `npx vitest run` runs the tests.
- `npm run lint` runs ESLint with the two React hooks rules only (`eslint.config.js`). A hook after an early return crashes the page once loading finishes, which neither the type check nor a component test with mocked data sees.
- `npm run check:design` runs only `src/test/designSystem.test.ts`: it fails on raw Tailwind sizes, opacity tints on colour tokens, `uppercase` outside `eyebrow`, extra-bold outside Lite and white text on accent (with an allowlist that may only shrink, now empty), and checks the token contrast pairs reach 4.5:1 in both themes.

## Browser test

`scripts/browser-test.sh` takes one transfer from listing to completion in Chromium, signed in as the buying club, the selling club and the agent, once at 1440px and once on a 390px phone. The two clubs answer the offer in Lite; the rest is in the full app.

- **What it runs on:** `docker-compose.browser-test.yml` builds the images production uses, on an empty Postgres held in memory. It publishes no ports and reads no `.env`, so it runs beside the local app without touching it. The script removes the containers afterwards.
- **Data:** `backend/scripts/seed_browser_test.py` makes the clubs, agents and players, a separate set per screen size. It refuses any database not named `transferx_browser_test`.
- **What fails it:** a step that doesn't work, a button covered by something else, an uncaught error or the error screen, and any 5xx answer.
- **After a failure:** screenshots and traces are in `e2e/results` (in CI, the `browser-test-results` artifact). Open a trace at https://trace.playwright.dev or with `npx playwright show-trace`.
- **Upgrading Playwright:** change the version in `e2e/package.json` and the image tag in `e2e/Dockerfile` together.
- **Not covered:** loans, free agents, players answering for themselves, spending approvals, document uploads, and other browsers.

It should stay one test of the main path. Rules and edge cases belong in the backend and component tests, which are faster and say more precisely what broke.

## CI

`.github/workflows/ci.yml` runs on every pull request to `main` and every push to `main`:

- **Backend:** every `tests/test_*.py` file on Postgres 16, split round-robin by file name into eight parallel shards. Each shard first runs the Alembic migrations from scratch. A new test file is picked up without editing the workflow.
- **Backend tests:** one summary check that passes only if all eight shards passed. This is the check to require in branch protection.
- **Frontend:** the lint, `tsc -b`, then the whole Vitest suite.
- **Browser test:** `scripts/browser-test.sh`, on desktop and phone.

## Beyond the suites

- **AI analyst evaluation:** `backend/scripts/analyst_eval.py`, 72 questions against the real model. It costs model calls, so it's not run in tests.
- **Browser checks:** changes to UI are checked in a real browser against the running stack before shipping.
- **Valuation calibration:** `scripts/valuation_archetypes.py` and `scripts/valuation_backtest.py`.

## Current totals

As of 2026-12-21:
- **Backend:** 1,189 tests in 113 files, all passing on SQLite and on Postgres.
- **Frontend:** vitest 701 passed (115 files), as of 2026-12-23.
- **Type check:** `tsc -b` has 0 errors.

## Related documents

- [`coding-standards.md`](./coding-standards.md)
- [`database-migrations.md`](./database-migrations.md)
