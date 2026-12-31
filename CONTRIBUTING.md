# Contributing

Set up as described in the [README](README.md), then work on a branch and open a pull request against `main`.

## Before you push

```bash
npm run lint && npm run typecheck && npm test
cd backend && uv run ruff check . && uv run mypy && uv run pytest -n auto
```

[docs/TESTING.md](docs/TESTING.md) covers the browser tests. CI runs all of it.

## After changing the API

```bash
(cd backend && uv run python -m dealerdefense.cli openapi ../packages/shared-types/openapi.json)
npm run types && python3 scripts/api_table.py
```

CI fails if the published description or the generated types are out of date.

## After changing a table

```bash
cd backend && uv run alembic revision --autogenerate -m "what changed"
```

Read the generated file before committing it. Never edit a migration that has been released.

## Rules that are not negotiable

- **Authority lives in code.** Whether a message may be sent is decided by `services/negotiation_policy.py`. Never move a limit into a prompt, and never let an agent call the sender.
- **Outside text is untrusted.** Anything from a dealer, document or provider goes through `guard.wrap_untrusted` before a model sees it, and is shown as text, never as HTML.
- **Say where a number came from.** Listing fields carry a provenance level. Do not raise one without a source.
- **No invented results.** A missing credential raises `NotConfigured`. Demonstration records set `is_demo` or `is_simulated` and stay apart from real ones.
- **Scope every query to its owner.** Use the helpers in `services/ownership.py`, and add a test in which a second user is refused.
- **Money is `Decimal`** in Python and a string in JSON.
- Do not log message text, document text, names or email addresses.

A change to any of these needs a test that fails without it.
