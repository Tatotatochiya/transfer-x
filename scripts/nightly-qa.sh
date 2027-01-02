#!/usr/bin/env bash
# The nightly run (docs/feature_spec/daily-qa-agent): build a throwaway copy of
# the app, visit every page as every kind of user, then remove it all.
# Anything after the name goes to Playwright:
#   scripts/nightly-qa.sh --project=phone -g agent
# One part of the app only: NIGHTLY_ONLY=/scouting scripts/nightly-qa.sh -g owner
set -euo pipefail
cd "$(dirname "$0")/.."

compose() { docker compose -p transferx-nightly-qa -f docker-compose.browser-test.yml "$@"; }
finish() {
  code=$?
  if [ "$code" -ne 0 ]; then
    echo "--- API log (last 60 lines) ---"
    compose logs --no-color --tail 60 api || true
    echo "Screenshots and traces, if a test failed: e2e/results/nightly"
  fi
  compose --profile tests down --volumes --remove-orphans >/dev/null 2>&1 || true
  exit "$code"
}
trap finish EXIT

mkdir -p e2e/results
compose --profile tests build
compose up --detach --wait db web api
compose exec -T api python scripts/seed_nightly.py
compose run --rm --user "$(id -u):$(id -g)" tests npm test -- --config playwright.nightly.config.ts "$@"
