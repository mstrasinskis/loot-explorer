# ADR-0006: Accounts are anonymous tokens

**Status:** Accepted · 2026-09-23

This ADR supersedes the [PRD](../prd.md)'s "No user accounts".

*(On 2026-09-27, Stage 3b was narrowed ([Stage 3](../plans/stage-3-catalog-storage.md)): token rotation, the export and import, and the limits of a public service left the plan, and no deployment is planned. Account deletion and a daily limit per account stay. So a lost token is a lost catalog, the operator's `pg_dump` is the only backup, and the answer to a leaked token is to delete the account and start a new one. The passkey recovery left the backlog the same day. The rule below stands: recovery needs a new ADR.)*

*(On 2026-09-28, the daily limit left Stage 3b too, for the backlog. Account deletion stays the one thing 3b adds, and it was done the same day: Settings deletes the account with everything it owns, after a confirmation, and the token stops working at once. There is still no recovery, because the server holds only the token's hash.)*

*(On 2026-09-29, [ADR-0014](0014-signup-password.md) let a server ask for a shared sign-up password before it creates an account, and the cloud asks for one. It is the invite code that the consequences below ask for, shared rather than per person. The account stays a token, with no password of its own.)*

## Context

From Stage 3 the catalog lives on the server, so every stored item needs an owner and every request needs an identity.

Classic accounts need an email or a username, a password and a reset flow. That means storing personal data and sending email, which this non-commercial project does not need.

Mullvad VPN uses a simpler model: the server generates an account number, that number is the only credential, and no personal data is stored. The draft Stage 3b plan already had per-catalog access tokens, but only from 3b on, after items were already being stored.

## Decision

- **An account is a token,** with no email, name or password.
- **Creation:**
  - On first launch the user either creates an account or enters an existing token.
  - `POST /api/accounts` creates an account and returns its token.
- **Token format:**
  - The server generates `saccus_` followed by 32 hex characters, using `secrets.token_hex(16)` for 128 random bits.
  - Clients never choose a token. An unknown token gets 401, and the server never creates an account from a typed value.
  - Tokens are not UUIDs, for two reasons:
    - RFC 9562 says UUIDs "MUST NOT be used as security capabilities".
    - Item IDs are UUIDs and appear in URLs, so a UUID token would look like an ordinary ID.
  - The prefix lets secret scanners and log filters recognize a token.
- **Transport:**
  - The token travels only in the `Authorization: Bearer` header.
  - It never appears in a URL, whether in the path or the query string, and whatever the method.
  - It never appears in logs, error messages or exports either.
- **Storage:**
  - The server stores only the SHA-256 hash of the token. A fast hash is enough because the token is random, unlike a password.
  - Each account has a separate internal ID, and items reference that ID. The token is never used as an identifier.
- **Scope:** from Stage 3a, every `/api/*` endpoint requires a token, including recognition, and every query is scoped to the account. The exceptions are account creation and the health check.
- **Frontend:**
  - The token is kept in `localStorage` through the settings store.
  - Settings shows it with a copy button.
  - The token field is a password field, so browsers and password managers can save it.
- **Recovery:** none for now. The JSON export is the backup: create a new account and import the file.

## Consequences

- Using the app needs no personal data. There is no password storage, reset flow or email delivery.
- **The token is the whole account.** Anyone who has it can read and delete the catalog. This requires:
  - token rotation and account deletion (Stage 3b)
  - HTTPS for any non-local deployment
  - a strict Content Security Policy (Stage 6), because any script on the page can read `localStorage`. *(Since 2026-09-29, the Render site sends one, from `render.yaml`.)*
- **A lost token means a lost catalog**, unless the user has an export. The UI says so when it creates the account.
- **Images need a workaround,** because an `<img>` element cannot send the header:
  - Full photos load through `fetch` and blob URLs.
  - The item list returns thumbnails inline, the way `item.thumbnail` works today.
- **The data is pseudonymous, not anonymous:**
  - Photos can still identify a person.
  - The server sees IP addresses, so logs must not pair IP addresses with account IDs.
  - GPS data does not leave the device, because the frontend re-encodes every photo through a canvas, which drops EXIF.
  - The privacy terms are decision D3 in the [roadmap](../roadmap.md).
- **Anyone can create accounts, and the operator pays for recognition.** Stage 3b adds limits on account creation and per-account quotas. A public deployment also needs an invite code for sign-up.
- Adding recovery later, such as an optional passkey or email, needs a new ADR.
