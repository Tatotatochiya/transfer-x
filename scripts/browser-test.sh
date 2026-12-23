#!/usr/bin/env bash
# Build a throwaway copy of the app, take a transfer from listing to completion
# in a real browser on desktop and phone, then remove it all. CI runs this same
# script. Anything after the name goes to Playwright:
#   scripts/browser-test.sh --project=phone
set -euo pipefail
cd "$(dirname "$0")/.."

compose() { docker compose -f docker-compose.browser-test.yml "$@"; }
finish() {
  code=$?
  if [ "$code" -ne 0 ]; then
    echo "--- API log (last 60 lines) ---"
    compose logs --no-color --tail 60 api || true
    echo "Screenshots and traces, if a test failed: e2e/results"
  fi
  compose --profile tests down --volumes --remove-orphans >/dev/null 2>&1 || true
  exit "$code"
}
trap finish EXIT

mkdir -p e2e/results
compose --profile tests build
compose up --detach --wait db web api
compose exec -T api python scripts/seed_browser_test.py
compose run --rm --user "$(id -u):$(id -g)" tests npm test -- "$@"
