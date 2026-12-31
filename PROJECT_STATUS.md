# Project status

Updated 2026-12-31. **Not production-ready.** The software is built and tested against stand-ins, but no paid or credentialed service has been tried for real, and no lawyer has reviewed the legal text.

## Completed and tested

| Area | Tested by |
|---|---|
| Accounts, sessions, recovery, export, deletion | Backend and browser tests |
| Vehicle search, comparison, saved searches, price alerts | Backend and browser tests, with invented cars |
| Out-the-door price, state tax rules, fee classes, market estimate | Unit tests |
| Loans, leases, refinancing, trade-in equity | Unit and browser tests |
| Negotiation in all three modes, send policy, audit trail | Backend tests, including attempts to exceed every limit |
| Document reading (PDF, DOCX, TXT, images), discrepancies | Backend and browser tests |
| Reports, analytics, plans, usage limits, administration | Backend and browser tests |
| Web app in dark and light, desktop and phone | Browser tests on every page, with accessibility checks |
| Desktop app | Driven end to end on Linux. The Linux package starts |
| Docker stack in demo and production mode | Run locally, with HTTPS, a non-root user and rate limits checked |
| Backup | Made with `backup.sh` and loaded into an empty stack, where an encrypted document opened |

## Written but not run

- `scripts/restore.sh` itself. The restore above was done by hand with the same tools.
- The Prometheus and ClamAV containers. The metrics endpoint and the scanner protocol are tested.
- The Windows and macOS desktop packages. GitHub builds them without errors, but nobody has installed or opened either one.
- Error reporting to Sentry.

## Simulated

- Demonstration cars and dealerships are invented and labelled. Replies come from a script and are stored as simulated.
- Claude, MarketCheck, NHTSA, SMTP and Stripe are tested against mocks, because there were no credentials or the network blocked them.

## Depends on others

| Needed | For |
|---|---|
| Anthropic API key | Claude agents. Rules do the work until then |
| MarketCheck key (paid) | Real inventory and prices |
| SMTP account and domain | Account mail and messages to dealers |
| Stripe account and prices | Paid plans |
| Access to `vpic.nhtsa.dot.gov` and `api.nhtsa.gov` | VIN decoding and recalls |
| Vehicle-history contract | Accident history, unknown until then |
| Attorney | Terms, privacy policy, state rules, automated negotiation |
| Signing certificates | Desktop installs without warnings |
| Server and domain | A public deployment |

## Known defects and limits

- No defects are known in tested behaviour.
- No second factor at sign-in.
- State tax and fee rules come from secondary sources, and local taxes are not looked up.
- Dealership reviews have no source.
- Desktop notifications were tested up to the call that shows them, not on a screen.
- The desktop app has no automatic update.

## Test results

| Suite | Result |
|---|---|
| Backend | 249 passed on Python 3.12 |
| Frontend units | 30 passed |
| Browser and desktop | All passed: workflow, security, every page on desktop and phone, desktop app |
| Lint, types, dependency audit | Clean, no known high-severity vulnerabilities |
| Load, 20 buyers at once | 2,294 requests, none failed, 95% of each kind under 0.13 seconds |

## Definition of done

| Condition | State |
|---|---|
| 1. Web app builds | Yes |
| 2. Desktop app builds on supported platforms | Yes, on Windows, macOS and Linux. Only the Linux one has been opened |
| 3. Authentication works | Yes |
| 4. Vehicle research works through configured providers | Only demonstration data so far |
| 5. Pricing is reproducible | Yes |
| 6. Dealership comparison works | Yes |
| 7. AI negotiation stays within its authorization | Yes with mocks, not yet with real Claude |
| 8. Document auditing works | Yes with rules, not yet with real Claude |
| 9. Financing calculations work | Yes |
| 10. User data is isolated | Yes |
| 11. Automated tests pass | Yes |
| 12. Deployment instructions verified | On one machine, not on a public server |
| 13. Integration limits documented | Yes |
| 14. No critical security issue open | None known, no outside test done |

## Remaining

The list before a public release is in [docs/ROADMAP.md](docs/ROADMAP.md).
