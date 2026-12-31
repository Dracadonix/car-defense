# DealerDefense

**Know the deal. Control the deal.**

DealerDefense researches cars, explains prices, negotiates with dealerships inside limits the buyer sets, and checks the paperwork before anyone signs. It has a web app, a desktop app for Windows, macOS and Linux, and a Python API.

It is **not production-ready yet**. [PROJECT_STATUS.md](PROJECT_STATUS.md) says what works, what has been tested, and what is still needed.

## Try it

You need Docker with Compose 2.24 or later.

```bash
export POSTGRES_PASSWORD=trial
docker compose -f docker-compose.yml -f docker-compose.demo.yml up --build
```

Open <http://localhost:8080> and create an account. This trial uses **invented cars and simulated dealerships**, labelled as demonstration data throughout. Nothing is sent to a real dealership.

## Develop

You need Node 22.12+, [uv](https://docs.astral.sh/uv/), PostgreSQL 16+ and `tesseract-ocr`. Redis is optional in development.

```bash
docker run -d --name dd-postgres -p 5432:5432 -e POSTGRES_USER=dealerdefense \
  -e POSTGRES_PASSWORD=dealerdefense -e POSTGRES_DB=dealerdefense postgres:17-alpine
npm ci
(cd backend && uv sync)
scripts/dev.sh          # API on 8000, web on 3000, worker, demonstration data
```

The web app is at <http://localhost:3000> and the interactive API reference at <http://localhost:8000/api/docs>. To use your own settings, copy `.env.example` to `.env`.

Make yourself an administrator with `cd backend && uv run python -m dealerdefense.cli make-admin you@example.com`.

## What is where

| Path | Contents |
|---|---|
| `apps/web` | Next.js web app |
| `apps/desktop` | Electron app that wraps the web app and adds notifications |
| `backend/dealerdefense` | FastAPI app, agents, services, provider adapters, worker |
| `backend/migrations` | Alembic migrations |
| `packages/shared-ui`, `shared-types`, `shared-config` | Design system, generated API types, shared settings |
| `tests/e2e`, `tests/performance` | Browser tests, load check |
| `infrastructure` | Caddy, Prometheus |
| `docs` | Everything below |

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [API](docs/API_DOCUMENTATION.md) · [Database](docs/DATABASE_SCHEMA.md) · [Agents](docs/AI_AGENT_DESIGN.md) · [Integrations](docs/INTEGRATIONS.md) · [Deployment](docs/DEPLOYMENT.md) · [Security](docs/SECURITY.md) · [Privacy](docs/PRIVACY.md) · [Testing](docs/TESTING.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md)
