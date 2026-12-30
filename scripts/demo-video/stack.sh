#!/usr/bin/env bash
# The demo's own copy of the app. Usage: stack.sh up | down | <docker compose arguments>
set -euo pipefail
cd "$(dirname "$0")/../.."
dc() { docker compose -p transferex-demo-video -f docker-compose.browser-test.yml -f scripts/demo-video/docker-compose.yml --profile tools "$@"; }
case "${1:-}" in
  up)
    dc down --volumes --remove-orphans >/dev/null 2>&1 || true
    dc build --quiet  # so it films the code as it is now
    dc up --detach --wait db web api >/dev/null
    dc exec -T api python - < scripts/demo-video/seed.py ;;
  down) dc down --volumes --remove-orphans ;;
  *) dc "$@" ;;
esac
