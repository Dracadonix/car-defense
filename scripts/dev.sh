#!/usr/bin/env bash
# Starts the API, the worker and the web app for local development, with demonstration data.
set -euo pipefail
cd "$(dirname "$0")/.."
export DD_DEMO_DATA=${DD_DEMO_DATA:-true} DD_REQUIRE_EMAIL_VERIFICATION=${DD_REQUIRE_EMAIL_VERIFICATION:-false}
(cd backend && uv run alembic upgrade head && uv run python -m dealerdefense.cli seed)
trap 'kill 0' EXIT
(cd backend && uv run uvicorn dealerdefense.api.app:app --reload --port 8000) &
(cd backend && uv run python -m dealerdefense.workers.main) &
npm run dev &
wait -n
