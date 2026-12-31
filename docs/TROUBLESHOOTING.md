# Troubleshooting

| Problem | Cause and fix |
|---|---|
| The API stops at once in production | A required setting is missing or weak. `docker compose logs api` names it. |
| "Invalid host header" | Add the host to `DD_ALLOWED_HOSTS`. Keep `api` in the list. |
| Every change answers 403 | `DD_APP_URL` must match the address in the browser exactly, including `https` and the port. |
| Signed out straight away | Production cookies need HTTPS. For a local trial use the demo compose file. |
| "Plans are not seeded" | `python -m dealerdefense.cli seed` |
| No verification email | Check `DD_SMTP_*` and the worker and API logs. In development without SMTP, the link is printed in the API log. |
| "Not configured" on search | Set `DD_MARKETCHECK_API_KEY`, enter cars by hand, or use demonstration data. |
| VIN decoding fails | The server must reach `vpic.nhtsa.dot.gov`. |
| Results say "rules", not Claude | No key, the `ai_agents` flag is off, the plan's AI limit is used up, or the call failed. Administration, Errors has the reason. |
| Claude answers 400 about data retention | Your organization has zero data retention. Set `DD_AI_MODEL=claude-opus-5-5`. |
| Messages or documents stay "queued" | The worker is not running. `docker compose ps worker` |
| A scan or photo has no text | Install `tesseract-ocr`, or upload a sharper picture. |
| Everyone shares one rate limit | `DD_TRUSTED_PROXY_HOPS` is too low, so all requests seem to come from the proxy. |
| "The service is busy" on every request | Redis is down. The API refuses requests rather than run without limits. |
| Documents fail to open after a move | `DD_ENCRYPTION_KEYS` differs from the key they were saved with. |
| Image build fails on certificates | Your network inspects TLS. Copy its certificate file into this folder and set `DD_BUILD_CA` to the path. |
| `backup.sh` finds no service | Set `COMPOSE_PROJECT_NAME` to the name the stack was started with. |
| The desktop app will not connect | It needs `https`, except for `localhost`. Open the address in a browser first. |
| macOS or Windows warns about the app | The package is unsigned. See [DEPLOYMENT.md](DEPLOYMENT.md#desktop-app). |
| Desktop test cannot find Electron | `node node_modules/electron/install.js` |

For anything else, find the request id in the error message and search the logs for it.
