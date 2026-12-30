# Project status

**Paused on 2026-12-30 at Lime's request.** Nothing further starts until Lime says to resume.
This is work in progress. It is not production-ready.

## Written and tested

- Backend (`backend/`): accounts, vehicle research, pricing, market comparison, dealerships, negotiation policy and engine, Claude agents with a rules fallback, documents, financing, trade-in, reports, billing, admin and the job worker.
- Backend tests (`backend/tests/`) cover calculations, authorization limits, all negotiation modes, user isolation, prompt injection, malicious uploads, provider adapters, Stripe webhooks and the full buying journey through the API. Every test passed in its latest run. They were run in groups, with failures re-run after each fix, so one full run of the suite is still to do.

## Written, not yet built or tested

- `packages/shared-types`, `packages/shared-config`, `packages/shared-ui` (design system and charts).
- `apps/web`: landing, sign-in pages, app shell, dashboard, vehicle search, vehicle details, price check and dealerships. The app has never been built or opened in a browser.

## Not started

- Web pages: negotiations (list, new, detail), documents (list, detail), financing, trade-in, reports, settings, account, admin, privacy and terms. The navigation already links to these.
- Desktop app (`apps/desktop` holds only a package file), browser end-to-end and accessibility tests, frontend unit tests, ESLint config.
- Dockerfiles, Compose file, `.env.example`, CI, monitoring config, and the documentation set.

## Simulated or dependent on others

- Demo cars and dealerships are invented and labelled. Their replies come from a simulator.
- Claude, MarketCheck, Stripe and SMTP are tested only against mocks, because no credentials were available.
- NHTSA lookups are tested only against mocks, because the build environment's network blocks `vpic.nhtsa.dot.gov` and `api.nhtsa.gov`.
- No vehicle-history or dealership-review provider is connected.

## Where to resume

1. `npm install`, then `npx next build` in `apps/web`, and fix what it reports.
2. Write the missing web pages against the types in `packages/shared-types/src/index.ts`.
3. Run the whole backend suite: `cd backend && uv sync && .venv/bin/pytest -n 6`. It needs PostgreSQL with a `dealerdefense_test` database and a role that can create databases, plus `tesseract-ocr`.
4. Continue with the desktop app, browser tests, Docker, CI and documentation.
