# Testing

| Suite | Command | Needs |
|---|---|---|
| Backend | `cd backend && uv run pytest -n auto` | PostgreSQL, Tesseract |
| Frontend units | `npm test` | |
| Lint and types | `npm run lint && npm run typecheck`, `cd backend && uv run ruff check . && uv run mypy` | |
| Browser and desktop | `npm run build -w @dealerdefense/desktop && npm run e2e` | PostgreSQL, a display or `xvfb-run -a` |
| Load | `python tests/performance/load.py http://localhost:8000` | A running demo API |

The backend tests need a role that can create databases, and a database called `dealerdefense_test`:

```bash
createuser --createdb --pwprompt dealerdefense      # password: dealerdefense
createdb -O dealerdefense dealerdefense_test
```

The browser tests make their own `dealerdefense_e2e` database and use ports 8100 and 3100, so a running development setup is left alone. Install the browser once with `cd tests/e2e && npx playwright install chromium`. Useful options:

- `--project phone`, `desktop` or `app` runs one group.
- `E2E_BASE_URL=http://localhost:8080` tests a running demo stack instead.
- `SHOTS=dir` saves a picture of every page.

## What is covered

- **Calculations**: out-the-door price, tax by state, loans, leases, trade-in equity, market estimate, fee classes.
- **Authorization**: every refusal and question in the send policy, all three modes, limits lowered between approval and sending, expiry, and two workers at once.
- **Security**: other users' records, admin routes, CSRF, open redirects, content policy, prompt injection, malicious files, identity numbers, forged webhooks, rate limits.
- **Integrations**: each adapter against recorded or mocked answers, including failures.
- **Workflow**: the 11 steps from registration to final report, in a real browser.
- **Accessibility**: axe on every page in both themes on desktop and phone, and a check that nothing scrolls sideways.
- **Desktop**: connecting, signing in, detecting a notification, and refusing to leave the chosen server.

## Simulated

Outside services are mocked, so tests never use the network or cost money. Demonstration dealerships reply from a script, and every such reply is stored with `is_simulated` and labelled on screen. A test proves that real dealerships cannot use the simulated channel, and the reverse.

## Load check

It creates throwaway accounts, so use a demonstration database. Start the API with `DD_DEMO_DATA=true`, `DD_RATE_LIMIT_ENABLED=false` and `DD_REQUIRE_EMAIL_VERIFICATION=false`. It fails if anything errors or the slowest 5% go over budget.

Latest result, 2026-12-31, one API process with 20 buyers for 20 seconds on the build machine: 2,294 requests, none failed.

| Request | Median | Slowest 5% start at |
|---|---|---|
| Dashboard | 22 ms | 73 ms |
| Vehicle search | 42 ms | 126 ms |
| Vehicle page | 16 ms | 54 ms |
| Financing comparison | 10 ms | 38 ms |

This used invented cars, so it leaves out the time a real inventory provider takes.
