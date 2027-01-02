# Working on TransferX (for coding agents)

Read by Antigravity, Claude Code and other agents. Project skills live in
`.claude/skills/`; `.agents/skills/` links to the same folders, so edit them there.

## Start here

- Read [`docs/PRODUCT_SPEC.md`](docs/PRODUCT_SPEC.md), then [`docs/SESSION_HANDOVER.md`](docs/SESSION_HANDOVER.md), before suggesting changes (`session-lifecycle` skill).
- Setup: [`STARTER.md`](STARTER.md). Stack: FastAPI, async SQLAlchemy, Alembic (`backend/`); React 19, Vite, Tailwind v4, TanStack Query, Vitest (`frontend/`).
- Feature work follows a spec in `docs/feature_spec/`, built in the order its build steps give, one commit per step.

## Git

- Commit or push only when asked. Never commit to `main`: branch first, open a PR, and let the user merge.
- Commit as the repo owner: `git -c user.name=Tatotatochiya -c user.email=aashishpradhan@outlook.com commit ...`.
- Never commit `.env` or other secrets.

## Tests

- Backend, one file: `docker compose run --rm --no-deps -T api python -m pytest -q -p no:cacheprovider -W ignore tests/test_x.py`. The full suite takes about 16 minutes; run only the related files unless asked for the full run.
- Frontend: `docker run --rm -v "$PWD":/app -v txfe_nm:/app/node_modules -w /app node:20-alpine sh -c "./node_modules/.bin/tsc -b"` from `frontend/`, then the same with `./node_modules/.bin/vitest run <paths>`. Run `tsc` and `vitest` in separate containers: together they can run out of memory (exit 137).
- Lint: the same container with `npm run lint` (React hooks rules only).
- Browser test: `scripts/browser-test.sh` takes a transfer from listing to completion on desktop and phone, on its own throwaway copy of the app (about 2 minutes once the images are built). Run it after changing the offer, Lite or deal screens; if you reword a button it presses, update `e2e/tests/transfer.spec.ts`.
- Nightly crawler: a new page must be added to `e2e/nightly/pages.ts`, or `scripts/nightly-qa.sh` fails ([how it works](docs/engineering/testing-strategy.md#nightly-run)).
- `src/test/designSystem.test.ts` guards the design system (type roles only, no raw sizes, no `uppercase`, colour rules). Read `docs/design-system/` before UI work.
- Report failures as they are. Don't commit with a failing test.

## Local app

- `docker compose up -d`: frontend http://localhost:5173 (a production build: rebuild with `docker compose up -d --build frontend` to see changes), API http://localhost:8001 (restart it to pick up backend changes), Mailpit http://localhost:8025.
- Migrations: `docker compose exec -T api alembic upgrade head`.

## Production (Railway)

- Never print production credentials, connection strings or secrets.
- Production is read by passing Postgres's `DATABASE_PUBLIC_URL` as `DATABASE_URL` to the local api container. If the Railway CLI login has expired the variable comes back empty and the app silently uses the local `db` host. Check the host isn't `db` before trusting a "production" result.
- Confirm with the user before anything that writes to production or is visible outside this machine.

## Writing

- Plain, short, sentence-case copy. Use they/them for people whose pronouns aren't known.
- Keep `docs/` current with behaviour changes (`documentation-standards` skill).
