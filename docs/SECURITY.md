# Security

**Report a vulnerability** privately through the repository's Security tab, "Report a vulnerability". Please do not open a public issue.

## What we defend against

| Threat | Defence |
|---|---|
| One user reading another's data | Every query is scoped to its owner. Other people's records answer 404. |
| A dealer message or document that instructs the agent | Text-reading agents have no tools, the send policy is code, and suspicious replies need approval. See [AI_AGENT_DESIGN.md](AI_AGENT_DESIGN.md). |
| An agent that exceeds its authority | No tool can accept, pay, sign or apply for credit. The policy runs twice. |
| Stolen passwords | argon2id, sign-in limits by address and account, short, common or email-based passwords refused, all sessions ended after a reset |
| Session theft | HttpOnly, Secure, SameSite cookie with the `__Host-` prefix, tokens stored as keyed hashes, idle and absolute expiry |
| CSRF | A token on every change, plus an origin check |
| XSS | React escaping, outside text never rendered as HTML, content policy with nonces |
| SQL injection | SQLAlchemy parameters throughout |
| SSRF | The server fetches only fixed provider hosts, over HTTPS, without redirects to other hosts |
| Malicious uploads | Type checked by content, size, page and expansion limits, optional ClamAV, files stored encrypted under random names and served as downloads |
| Rewriting history | Hash-chained, append-only audit trail |
| Abuse and cost | Limits per user and address, monthly plan limits |
| Forged webhooks | Signatures with a time limit, and repeats ignored |

## Encryption

Caddy serves HTTPS with HSTS. Uploaded files and their text are encrypted with Fernet (AES-128-CBC with HMAC-SHA256). Other rows are not encrypted by the app, so put the database on an encrypted disk.

## Secrets

Secrets come from the environment and are never sent to the browser or written to logs. `.env` is ignored by git. The API refuses to start in production with default or short keys.

## Containers

The API and worker run as a non-root user on a read-only file system without Linux capabilities. PostgreSQL and Redis sit on a network with no way in or out.

## Desktop

The window runs sandboxed with context isolation and no Node access. It opens only the server the user chose. Other links go to the browser. Electron fuses turn off running it as Node.

## Roles

There are two: `user` and `admin`. Administrators manage accounts, plans, flags and settings. Their pages do not show buyers' messages or documents. Refused admin requests are recorded.

## Known gaps

- No second factor at sign-in, including for administrators.
- No independent penetration test.
- Without ClamAV, uploads are marked "not scanned".
- Numbers in document images cannot be masked, which is why sending images to Claude is off by default.
- Anyone with database owner rights could disable the audit trigger. Changes would still break the hash chain.
