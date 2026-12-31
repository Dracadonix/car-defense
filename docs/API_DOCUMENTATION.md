# API

Every route is under `/api` and speaks JSON. With `DD_ENVIRONMENT` other than `production`, an interactive reference is at `/api/docs`. The machine-readable description is `packages/shared-types/openapi.json`.

## Signing in

`POST /api/auth/login` sets an HttpOnly session cookie and returns `csrf_token`. Send that token as `X-CSRF-Token` on every request that is not GET. If the request has an `Origin` header, it must match `DD_APP_URL`.

```bash
curl -c jar -H 'Origin: http://localhost:3000' -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"..."}' http://localhost:8000/api/auth/login
curl -b jar http://localhost:8000/api/dashboard
```

## Conventions

- Money is a string with two decimals, such as `"28450.00"`.
- `apr` is a percentage (`"6.9"`). Tax rates are fractions (`"0.0725"`).
- Times are ISO 8601 in UTC.
- A record that belongs to someone else answers 404, the same as one that does not exist.

## Errors

```json
{"error": {"code": "plan_limit", "message": "...", "details": {}}}
```

| Status | Code | Meaning |
|---|---|---|
| 401 | `unauthorized` | Not signed in, or the session ended |
| 402 | `plan_limit` | The plan's monthly limit is reached or the feature is not included |
| 403 | `forbidden` | Wrong role, missing CSRF token or refused origin |
| 404 | `not_found` | No such record for this user |
| 409 | `conflict` | The record is in the wrong state |
| 422 | `invalid` | The input failed validation |
| 500 | `internal` | A fault on our side. The error carries a `request_id` to search the logs for |
| 429 | `rate_limited` | Too many requests |
| 502 | `provider_error` | An outside service failed |
| 503 | `integration_not_configured` | An outside service has no credentials |

## Limits

Each signed-in user may make 300 requests a minute, with lower limits on searches, uploads and AI work. Sign-in, registration and recovery are limited by address.

## Webhooks

`/api/webhooks/stripe` and `/api/webhooks/inbound-email` check a signature instead of a session. See [INTEGRATIONS.md](INTEGRATIONS.md).

## Endpoints

<!-- endpoints: written by scripts/api_table.py -->

### Meta

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health/live` | Live |
| `GET` | `/api/health/ready` | Ready |
| `GET` | `/api/config` | Public Config |
| `GET` | `/api/state-rules` | State Rules |

### Authentication

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/auth/register` | Register |
| `POST` | `/api/auth/verify` | Verify |
| `POST` | `/api/auth/resend-verification` | Resend |
| `POST` | `/api/auth/login` | Login |
| `GET` | `/api/auth/me` | Me |
| `POST` | `/api/auth/logout` | Logout |
| `POST` | `/api/auth/forgot` | Forgot |
| `POST` | `/api/auth/reset` | Reset |

### Account

| Method | Path | Purpose |
|---|---|---|
| `PATCH` | `/api/account` | Update Profile |
| `POST` | `/api/account/password` | Change Password |
| `GET` | `/api/account/sessions` | Sessions |
| `DELETE` | `/api/account/sessions/{session_id}` | Revoke Session |
| `GET` | `/api/account/export` | Export |
| `POST` | `/api/account/delete` | Delete Account |
| `GET` | `/api/account/usage` | Account Usage |
| `GET` | `/api/profiles` | List Profiles |
| `POST` | `/api/profiles` | Create Profile |
| `PUT` | `/api/profiles/{profile_id}` | Update Profile Item |
| `DELETE` | `/api/profiles/{profile_id}` | Delete Profile |
| `GET` | `/api/notifications` | Notifications |
| `GET` | `/api/announcement` | Announcement |
| `POST` | `/api/notifications/read` | Read Notifications |

### Vehicles

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/vehicles/search` | Search |
| `GET` | `/api/vehicles/decode/{vin}` | Decode |
| `POST` | `/api/vehicles` | Add Listing |
| `GET` | `/api/vehicles/{listing_id}` | Vehicle |
| `GET` | `/api/vehicles/{listing_id}/market` | Market |
| `GET` | `/api/vehicles/{listing_id}/recalls` | Listing Recalls |
| `GET` | `/api/vehicles/{listing_id}/listing-history` | Listing History |
| `POST` | `/api/vehicles/compare` | Compare |
| `GET` | `/api/saved-vehicles` | Saved Vehicles |
| `POST` | `/api/saved-vehicles` | Save Vehicle |
| `DELETE` | `/api/saved-vehicles/{listing_id}` | Unsave Vehicle |
| `GET` | `/api/saved-searches` | Saved Searches |
| `POST` | `/api/saved-searches` | Create Search |
| `PUT` | `/api/saved-searches/{search_id}` | Update Search |
| `DELETE` | `/api/saved-searches/{search_id}` | Delete Search |
| `GET` | `/api/dealerships` | Dealerships |
| `POST` | `/api/dealerships` | Add Dealership |
| `PUT` | `/api/dealerships/{dealership_id}` | Update Dealership |
| `GET` | `/api/quotes` | Quotes |
| `POST` | `/api/quotes` | Add Quote |
| `DELETE` | `/api/quotes/{quote_id}` | Delete Quote |

### Analysis

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/pricing/otd` | Otd |
| `GET` | `/api/pricing/analyses` | Price Analyses |
| `POST` | `/api/pricing/analyses` | Analyze Price |
| `GET` | `/api/pricing/analyses/{analysis_id}` | Price Analysis |
| `POST` | `/api/finance/compare` | Finance Compare |
| `GET` | `/api/finance/scenarios` | Scenarios |
| `POST` | `/api/finance/scenarios` | Save Scenario |
| `DELETE` | `/api/finance/scenarios/{scenario_id}` | Delete Scenario |
| `GET` | `/api/trade-ins` | Trade Ins |
| `POST` | `/api/trade-ins` | Create Trade In |
| `DELETE` | `/api/trade-ins/{trade_id}` | Delete Trade In |

### Negotiations

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/negotiations/suggest-limits` | Suggest |
| `GET` | `/api/negotiations` | List Negotiations |
| `POST` | `/api/negotiations` | Create |
| `GET` | `/api/negotiations/{negotiation_id}` | Detail |
| `PATCH` | `/api/negotiations/{negotiation_id}` | Update |
| `POST` | `/api/negotiations/{negotiation_id}/dealers` | Add Dealer |
| `POST` | `/api/negotiations/{negotiation_id}/start` | Start |
| `POST` | `/api/negotiations/{negotiation_id}/pause` | Pause |
| `POST` | `/api/negotiations/{negotiation_id}/cancel` | Cancel |
| `POST` | `/api/negotiations/{negotiation_id}/complete` | Complete |
| `POST` | `/api/negotiations/{negotiation_id}/threads/{thread_id}/advance` | Advance |
| `POST` | `/api/negotiations/{negotiation_id}/threads/{thread_id}/messages` | Compose |
| `POST` | `/api/negotiations/{negotiation_id}/threads/{thread_id}/replies` | Record Reply |
| `POST` | `/api/messages/{message_id}/approve` | Approve |
| `POST` | `/api/messages/{message_id}/reject` | Reject |
| `POST` | `/api/messages/{message_id}/sent` | Mark Sent |
| `POST` | `/api/negotiations/{negotiation_id}/briefing` | Briefing |
| `GET` | `/api/negotiations/{negotiation_id}/audit` | Audit Trail |
| `GET` | `/api/negotiations/{negotiation_id}/analytics` | Negotiation Analytics |
| `POST` | `/api/negotiations/{negotiation_id}/reports` | Create Report |
| `GET` | `/api/reports` | Reports |
| `GET` | `/api/reports/{report_id}` | Report |
| `GET` | `/api/reports/{report_id}/download.{fmt}` | Download Report |
| `GET` | `/api/dashboard` | Dashboard |

### Documents

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/documents` | List Documents |
| `POST` | `/api/documents` | Upload |
| `GET` | `/api/documents/{document_id}` | Get Document |
| `DELETE` | `/api/documents/{document_id}` | Delete Document |
| `GET` | `/api/documents/{document_id}/text` | Document Text |
| `GET` | `/api/documents/{document_id}/file` | Document File |
| `POST` | `/api/documents/{document_id}/reanalyze` | Reanalyze |

### Billing

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/plans` | Plans |
| `GET` | `/api/billing` | My Billing |
| `POST` | `/api/billing/checkout` | Checkout |
| `POST` | `/api/billing/portal` | Portal |
| `POST` | `/api/webhooks/stripe` | Stripe Webhook |
| `POST` | `/api/webhooks/inbound-email` | Inbound Email |

### Admin

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/admin/overview` | Overview |
| `GET` | `/api/admin/users` | Users |
| `PATCH` | `/api/admin/users/{user_id}` | Update User |
| `GET` | `/api/admin/plans` | Plans |
| `PATCH` | `/api/admin/plans/{code}` | Update Plan |
| `GET` | `/api/admin/flags` | Flags |
| `PUT` | `/api/admin/flags/{key}` | Set Flag |
| `GET` | `/api/admin/settings` | Settings |
| `PUT` | `/api/admin/settings/{key}` | Set Setting |
| `GET` | `/api/admin/security-events` | Security Events |
| `GET` | `/api/admin/errors` | Errors |
