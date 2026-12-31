# Database

PostgreSQL, managed by Alembic. The tables are defined in `backend/dealerdefense/models/tables.py`.

```bash
cd backend
uv run alembic upgrade head                  # create or update the tables
uv run python -m dealerdefense.cli seed      # add missing plans and flags, never overwrites
uv run alembic downgrade -1                  # undo the last migration
```

Records have a random UUID, and times are stored with a time zone. Money is `NUMERIC`, never floating point. Deleting a user deletes everything that belongs to them, except security events and provider call counts, which lose the link to the person.

## Accounts

| Table | Holds |
|---|---|
| `users` | Email, argon2 password hash, role, state, ZIP code, preferences, document retention |
| `user_sessions` | Keyed hash of the session token, CSRF token, device, expiry |
| `email_tokens` | Keyed hashes of verification and recovery links |
| `purchase_profiles` | Named buying criteria |
| `notifications` | In-app messages and to-dos |

## Cars and prices

| Table | Holds |
|---|---|
| `dealerships` | From a provider (`source`, `external_id`) or private to one user (`owner_id`) |
| `listings` | Cars, with `provenance` per field, `is_demo`, first and last seen |
| `price_observations` | Price history, one row per change |
| `saved_vehicles`, `saved_searches` | What a buyer watches |
| `price_analyses`, `finance_scenarios`, `trade_ins` | Saved inputs with their results |

## Negotiation

| Table | Holds |
|---|---|
| `negotiations` | The car, the mode, and the authorization: target, maximum, fee limit, channels, message limit, expiry |
| `dealer_threads` | State for each dealership: offers, open questions, claims, evidence |
| `messages` | Every message with its status, policy decision and analysis. `is_simulated` marks demonstration replies |
| `quotes` | Itemized offers from messages, documents or manual entry |
| `reports` | A fixed copy of the results at one moment |
| `audit_entries` | Every agent and user action, hash-chained per user |

`audit_entries` is append-only. A trigger refuses updates, deletes and truncation. The only exception is a setting that account erasure turns on inside its own transaction.

## Documents

`documents` holds file details, findings and the comparison with the negotiated offer. The extracted text is encrypted in the row. The file itself is encrypted on disk under `DD_STORAGE_DIR`.

## Operations

| Table | Holds |
|---|---|
| `plans`, `subscriptions`, `usage_counters` | Limits, prices and monthly use |
| `stripe_events` | Handled webhook ids, so a repeat has no effect |
| `jobs` | The work queue |
| `provider_calls` | Calls to outside services, with tokens used |
| `feature_flags`, `system_settings` | Administrator switches |
| `security_events`, `error_events` | What the administration pages show |

## Kept for

| Data | Deleted after |
|---|---|
| Finished jobs | 30 days |
| Ended sessions | 30 days |
| Used or expired email links | 7 days past expiry |
| Errors | 90 days |
| Security events | 365 days |
| Provider calls | 400 days |
| Documents | The period the user sets, or never |
