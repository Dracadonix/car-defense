# Integrations

A service without credentials is reported as "not configured". Nothing pretends to work. Administration, Overview shows the state of each one.

| Service | Used for | Needs | Tested |
|---|---|---|---|
| Claude | Agents | `DD_ANTHROPIC_API_KEY` | Mock only |
| MarketCheck | Dealer inventory, price history, comparables | `DD_MARKETCHECK_API_KEY`, paid | Mock only |
| NHTSA vPIC and recalls | VIN decoding, recalls | Nothing, free | Mock only, the build network blocks it |
| SMTP | Account mail, messages to dealers | `DD_SMTP_*`, `DD_EMAIL_FROM` | Mock only |
| Inbound email | Dealer replies | A mail service, `DD_INBOUND_*` | Signed test requests |
| Stripe | Subscriptions | `DD_STRIPE_*` | Signed test events and a mocked API |
| ClamAV | Malware scan | `DD_CLAMAV_HOST` | Clean, infected and unreachable cases |
| Sentry | Error reports | `DD_SENTRY_DSN` | Not tested |

## Claude

Create a key at <https://platform.claude.com>. See [AI_AGENT_DESIGN.md](AI_AGENT_DESIGN.md#configuring-claude).

## MarketCheck

Create an account at <https://www.marketcheck.com/apis> and set the key. The adapter uses [inventory search](https://docs.marketcheck.com/docs/api/cars/inventory/inventory-search) and [listing history](https://docs.marketcheck.com/docs/api/cars/vehicle-history). Check that your contract allows showing the data to consumers.

Without it, buyers can still enter cars, dealerships and quotes by hand.

## NHTSA

On by default. The server must be able to reach `vpic.nhtsa.dot.gov` and `api.nhtsa.gov`. See the [vPIC API](https://vpic.nhtsa.dot.gov/api/).

## Email out

Set the host, port, user, password and sender. Publish SPF, DKIM and DMARC records for the sending domain, or dealers may not receive the messages. Email verification is on by default, so production needs SMTP.

## Email in

Replies can reach a negotiation automatically. Otherwise the buyer pastes them in.

1. Choose a domain such as `reply.example.com`, and set `DD_INBOUND_EMAIL_DOMAIN` and `DD_INBOUND_WEBHOOK_SECRET`.
2. Point its MX record at a mail service that can call a small function of yours for each message.
3. Have that function post JSON to `/api/webhooks/inbound-email`:

```json
{"to": "negotiate+TOKEN@reply.example.com", "from": "sales@dealer.example", "subject": "Re: ...", "text": "...", "message_id": "<id>"}
```

Send two headers. `X-DD-Timestamp` is the Unix time in seconds, and must be within five minutes. `X-DD-Signature` is the hex HMAC-SHA256 of `timestamp + "." + body`, keyed with the secret:

```python
signature = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
```

A repeated `message_id` is ignored. A reply from an address that does not match the dealership is kept, but the next message then needs the buyer's approval.

## Stripe

1. Create a recurring price for each paid plan.
2. Under Administration, Plans, set each plan's price and its Stripe price id. No prices are built in.
3. Add a webhook to `https://YOUR_HOST/api/webhooks/stripe` for `customer.subscription.created`, `customer.subscription.updated` and `customer.subscription.deleted`.
4. Set `DD_STRIPE_SECRET_KEY` and `DD_STRIPE_WEBHOOK_SECRET`.

Checkout and card changes happen on Stripe's pages. DealerDefense never receives a card number.

## Adding a provider

- **Inventory**: write a class with `name`, `is_demo`, `search` and `history` in `integrations/vehicles.py`, and add it to `inventory_providers`. Give each field a provenance level.
- **Vehicle history**: implement `VehicleHistoryProvider` and return it from `history_provider`. Carfax, AutoCheck and NMVTIS resellers need a contract, so none is included. Accident history shows as unknown until one is.
- **Dealership reviews**: none is connected. Review sites limit how their content may be shown, so this needs an agreement first.

Do not scrape sites that forbid it.

## State rules

`backend/dealerdefense/data/state_rules.json` has tax, trade-in credit and documentation fee rules for 50 states and DC. They were compiled on 2026-12-30 from published secondary sources and have **not been reviewed by a tax or legal professional**. The app shows them as estimates. Local taxes vary, so buyers can enter their own rate.

Sources: [sales tax](https://www.carwhere.com/car-sales-tax), [trade-in credit](https://riviantrackr.com/news/vehicle-trade-in-sales-tax-by-state-2026-guide/), [documentation fees](https://carregistrationfee.com/articles/dealer-doc-fees-by-state), [California CARS Act](https://www.dmv.ca.gov/portal/file/26olin10-pdf/).
