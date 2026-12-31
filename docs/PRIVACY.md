# Privacy framework

This is for the operator of a DealerDefense service. The policy shown to users is at `/privacy` in the app, and the terms are at `/terms`. **Both are drafts, and the parts marked "Legal review" must be completed by an attorney.**

## Principles

- Research never requires financial details.
- The app does not ask for Social Security numbers, bank logins or card numbers.
- Dealers are told only what the buyer allows, and never the maximum price.
- People can see, export and delete what is held about them.

## What is held

| Data | Why | Kept |
|---|---|---|
| Email, name, password hash, state, ZIP code | Account, tax estimates, distance | Until deletion |
| Searches, cars, negotiations, messages, quotes | The service itself | Until deletion |
| Documents and their text, encrypted | Contract check | The period the user sets, or until deletion |
| Loan balance and trade-in details, if entered | Trade-in analysis | Until deletion |
| Keyed hash of the IP address, device type | Security | 365 days in security events |
| Counts and tokens of outside calls | Cost and limits | 400 days |

## Who receives it

| Recipient | Receives |
|---|---|
| Dealerships the buyer chose | The message, the buyer's chosen name, a reply address |
| Anthropic | Dealer messages, document text and negotiation facts, with identity numbers masked |
| MarketCheck, NHTSA | Search terms and VINs, no names |
| Stripe | Email and payment details, entered on Stripe's pages |
| Email and hosting providers | What passes through them |
| Sentry, if on | Error details without personal data |

The default Claude model keeps requests for 30 days. Sign data processing agreements with each recipient.

## Requests from users

Export and deletion are in the app under Account. Deletion ends the subscription and removes the live records and files at once. Backups keep a copy until they expire, so set and publish that period.

## For the attorney

- Which laws apply, such as the CCPA and other state privacy laws, and what notices they need
- Whether handling loan documents brings the service under the Gramm-Leach-Bliley Act
- State rules on acting for a buyer, auto brokering and automated communications
- Minimum age, dispute terms, liability limits, and the wording that this is not legal or financial advice
- The operator's name, address and contact for requests
- Breach notification duties and who carries them out
