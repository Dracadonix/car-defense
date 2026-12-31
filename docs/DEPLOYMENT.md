# Deployment

DealerDefense runs on one Linux server with Docker Compose. 2 CPUs and 4 GB of memory are a sensible start, or 6 GB with malware scanning.

Read the release checklist at the end first. The software is not ready for the public until it is done.

## Install

1. Point a domain at the server and open ports 80 and 443.
2. Install Docker with Compose 2.24 or later, and clone this repository.
3. `cp .env.example .env`, then fill in every value marked REQUIRED. Create the keys with:

   ```bash
   POSTGRES_PASSWORD=x docker compose run --rm --no-deps api python -m dealerdefense.cli generate-keys
   ```

4. Start it:

   ```bash
   docker compose up -d --build
   docker compose ps
   curl -fsS https://YOUR_HOST/api/health/ready
   ```

Caddy gets the certificate. The `migrate` service updates the database before the API starts. The API refuses to start in production with missing or weak settings, and says which.

5. Register in the app, then make yourself an administrator:

   ```bash
   docker compose exec api python -m dealerdefense.cli make-admin you@example.com
   ```

Then set up [the integrations](INTEGRATIONS.md) you need.

**Keep a copy of `DD_ENCRYPTION_KEYS` away from the server and its backups.** Documents cannot be read without it.

## Update

```bash
scripts/backup.sh /srv/backups
git pull && docker compose up -d --build
```

To go back, check out the earlier version and start it again. If the update changed the database, restore the backup as well.

## Backup and restore

`scripts/backup.sh DIR` writes the database and the encrypted files. Run it daily from cron, copy the results elsewhere, and delete old ones on a schedule that matches your privacy policy.

`scripts/restore.sh DUMP TAR` replaces the current data and asks first. Practise it on a spare server before you rely on it.

## Scale

```bash
docker compose up -d --scale api=3 --scale worker=2
```

For more than one server, use managed PostgreSQL and Redis, put `DD_STORAGE_DIR` on shared storage, and run the same images under your orchestrator. Set `DD_TRUSTED_PROXY_HOPS` to the number of proxies in front of the API, or address-based limits can be avoided.

## Watch

- `/api/health/live` and `/api/health/ready` for uptime checks.
- Logs are JSON on standard output, each with a request id, and leave out personal data.
- Set `DD_METRICS_TOKEN` and run `docker compose --profile monitoring up -d` for Prometheus on `127.0.0.1:9090`, with the alerts in `infrastructure/monitoring/alerts.yml`. Connect an Alertmanager to receive them.
- Set `DD_SENTRY_DSN` for error reports.
- Set `DD_CLAMAV_HOST=clamav` and `DD_REQUIRE_MALWARE_SCAN=true`, and start with `--profile scan`, to scan uploads.

## Rotate keys

| Key | How |
|---|---|
| `DD_ENCRYPTION_KEYS` | Put the new key first and keep the old one after a comma, because existing files still need it |
| `DD_SECRET_KEY` | Replace it. Everyone is signed out, and unused email links stop working |
| Provider keys | Replace and restart |

## Desktop app

```bash
npm ci
npm run dist -w @dealerdefense/desktop      # packages for the system you run it on
```

Packages land in `apps/desktop/release`. Build Windows packages on Windows and macOS packages on a Mac. The Release workflow does all three, on demand or for a `v*` tag, and attaches them to the run.

Unsigned packages trigger warnings on Windows and are blocked by default on macOS. To sign them, add these repository secrets:

| Secret | For |
|---|---|
| `CSC_LINK`, `CSC_KEY_PASSWORD` | The signing certificate, base64, and its password |
| `APPLE_ID`, `APPLE_APP_SPECIFIC_PASSWORD`, `APPLE_TEAM_ID` | Apple notarization |

There is no automatic update yet.

## Release checklist

- [ ] An attorney has completed the marked parts of the privacy policy and terms
- [ ] An attorney has reviewed automated negotiation, the state rules and the disclosure line for each state served
- [ ] Claude, MarketCheck, NHTSA, SMTP and Stripe each checked with real credentials
- [ ] Extraction accuracy measured on real, consented documents
- [ ] Restore practised on a spare server
- [ ] Malware scanning on and required
- [ ] Alerts reach a person
- [ ] Desktop packages signed
- [ ] Independent penetration test done
