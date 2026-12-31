# Agent design

Claude reads, drafts and explains. It never decides whether something may be sent, and no agent holds a tool that sends, pays, signs or accepts.

## Four agents

| Agent | Job | Sees untrusted text | Tools |
|---|---|---|---|
| Analyst | Reads one dealer message into structured facts | Yes | None |
| Auditor | Reads one document into structured facts, with page and quote | Yes | None |
| Researcher | Writes a briefing on price and leverage | No | Read-only |
| Negotiator | Drafts the next message to one dealership | No, only the analyst's structured result | Read-only, plus `propose_message` |

The split is the main defence against prompt injection. The agents that read outside text cannot act, and the agent that can propose never reads it. The negotiator is not shown the buyer's maximum.

## The boundary

`propose_message` hands a draft to `services/negotiation_policy.py`, which is ordinary code. It refuses a message that:

- is outside the authorization: mode, status, expiry, dealership, channel or message count
- offers more than the maximum, or reveals it
- states a figure that matches no quote on file
- contains an identity, card or bank number, or a password
- accepts an offer, promises to buy, sign or pay, or starts a credit application
- crosses the line between demonstration and real dealerships

It asks the buyer when an offer reaches 97% of the maximum, when a dealer's offer already meets the target, when a reply looked like an injection attempt, or when a reply came from an unexpected address.

The same check runs again just before sending. Approval by the buyer answers the questions but never lifts a refusal, except for a figure the buyer typed.

## Modes

| Mode | Behaviour |
|---|---|
| Observer | Suggests messages. Nothing can be sent. |
| Approval required | Every message waits for the buyer. |
| Bounded autonomy | Sends within the limits. Needs the Pro plan, a separate confirmation from the buyer, and the `autonomous_sending` flag. |

To set up autonomy, a buyer starts a negotiation, enters the target, maximum, fee limit, message limit, channels, dealerships and end date, and then confirms the authorization. An administrator can stop all autonomous sending at once by turning off the flag under Administration.

## Checks on what Claude reports

Every amount must appear in the source text, or it is dropped and the user is told. Charges are classified by `services/fees.py`, not by the model. Questionable practices are found by rules that quote their evidence.

## Disclosure

Code appends a line to each message saying it was prepared with an automated assistant for the buyer and is not a binding offer. A model cannot leave it out.

## Without Claude

With no key, with the `ai_agents` flag off, or after a failure, a rules engine reads messages and documents and writes from templates. Results are labelled "rules". It finds less than Claude does, especially in unusual layouts.

## Configuring Claude

Set `DD_ANTHROPIC_API_KEY`. The other settings are optional:

| Setting | Default | Notes |
|---|---|---|
| `DD_AI_MODEL` | `claude-opus-5-6` | Anthropic keeps requests to this model for 30 days. With zero data retention, use `claude-opus-5-5`. |
| `DD_AI_MODEL_<AGENT>` | | Overrides one agent |
| `DD_AI_EFFORT` | `medium` | Higher costs more and takes longer |
| `DD_AI_REFUSAL_FALLBACKS` | `true` | If a safety check declines a request, Anthropic may answer with another model |
| `DD_AI_MAX_AGENT_TURNS` | `12` | Stops a loop |
| `DD_AI_SEND_DOCUMENT_IMAGES` | `false` | Sends page images. Numbers in a picture cannot be masked |

Social Security, card and bank numbers are masked in text before it is sent.

Token use is stored for each call and shown under Administration. Plans limit AI actions per month.

## Audit trail

Each proposal, decision, approval, send, reply and limit change is recorded with who did it and why. Every entry includes the hash of the one before it, so a change to history shows up when the chain is checked.

## Not proven yet

The agents have been tested against a mocked Claude API, because no key was available. Before launch, run them against real messages and documents and measure how often they extract the right figures.
