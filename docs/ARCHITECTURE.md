# Architecture

```mermaid
flowchart LR
  B[Browser] --> C[Caddy]
  D[Desktop app] --> C
  C -->|/api| A[API: FastAPI]
  C --> W[Web: Next.js]
  A --> P[(PostgreSQL)]
  A --> R[(Redis)]
  J[Worker] --> P
  J --> R
  J --> S[(Encrypted files)]
  A --> S
  J --> X[Claude, MarketCheck, NHTSA, SMTP]
  A --> X
  A --> T[Stripe]
```

## Parts

**Web** (`apps/web`) renders pages and holds no business rules or secrets. Browser calls go to `/api` on the same host. `proxy.ts` sets a content security policy with a fresh nonce for each page.

**Desktop** (`apps/desktop`) is a hardened Electron shell around the web app, so both share every screen. It asks for a server address, locks navigation to it, and polls for notifications. It stores no password or key of its own.

**API** (`backend/dealerdefense/api`) handles sessions, validation and permissions, and calls services.

**Services** (`services/`) hold the rules. Calculations (`pricing`, `finance`, `market`, `fees`, `tradein`, `negotiation_policy`) are plain functions with no database or network, which makes them easy to test.

**Agents** (`agents/`) call Claude. See [AI_AGENT_DESIGN.md](AI_AGENT_DESIGN.md).

**Integrations** (`integrations/`) translate each outside service into our own types.

**Worker** (`workers/main.py`) runs queued jobs (send a message, process a reply, read a document) and periodic work (expire negotiations, rerun saved searches every six hours, delete old data). Several can run at once.

## Decisions

| Decision | Why |
|---|---|
| Jobs live in PostgreSQL, not Redis | A job commits with the change that caused it, so a message is never approved but lost. Redis only holds caches and rate-limit counts, and can be emptied safely. |
| The send policy is code, run twice | It runs when a message is proposed and again just before sending, so a limit lowered in between still applies. |
| Opaque session cookies, not JWTs | A session can be ended at once, and scripts cannot read it. |
| Rules engine behind every agent | The product works without Claude. Results say which method produced them. |
| Listing fields carry provenance | Each value is marked verified, provider-reported, dealer-advertised, estimated, user-entered or unknown. |
| Unchanged search results are not rewritten | Shoppers looking at the same cars do not queue behind each other's writes. |
| One API process per container | Metrics stay correct. Add containers to scale. |
| Ubuntu 24.04 base with Python 3.12 | Tesseract and Python come from one supported distribution. |

## How a negotiation message travels

1. The negotiator, or the rules engine, proposes an action, an amount and a text.
2. `negotiation_policy.evaluate` allows it, asks the buyer, or refuses it, with reasons.
3. The decision goes into the audit trail, and an allowed message is queued.
4. The worker locks the negotiation, runs the policy again, adds the disclosure and signature, and sends.
5. A reply is stored, analysed as untrusted text, checked for questionable practices, and turned into a quote.
6. The next step is planned. If the offer meets the target or nears the maximum, the buyer is asked.

## Versions

| | |
|---|---|
| Runtime | Python 3.12 (3.13 also tested), Node 22, PostgreSQL 16 and 17, Redis 8 |
| Backend | FastAPI 0.170, SQLAlchemy 2.1, Pydantic 2.14, Alembic 1.20, Anthropic SDK 2.25, Stripe 17.2 |
| Web | Next.js 16.5, React 19.3, Tailwind CSS 4.3, TypeScript 5.9 |
| Desktop | Electron 45.8, electron-builder 26.18 |
| Tests | pytest, Vitest 5.1, Playwright 1.63, axe 4.14 |

`backend/uv.lock` and `package-lock.json` hold the exact versions. Dependabot proposes updates.
