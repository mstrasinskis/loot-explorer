# ADR-0006: Accounts are anonymous tokens

**Status:** Accepted · 2026-09-23 · Updated 2026-10-25

This ADR superseded the PRD's "No user accounts". [ADR-0014](0014-signup-password.md) adds the shared sign-up password that closes the cloud's sign-up, and [ADR-0030](0030-passkey-sign-in.md) adds passkeys beside the token, with the sign-ins of the devices and the token's replacement.

## Context

The catalog lives on the server, so every stored item needs an owner and every request needs an identity.

Classic accounts need an email or a username, a password and a reset flow. That means storing personal data and sending email, which this non-commercial project does not need.

Mullvad VPN uses a simpler model: the server generates an account number, that number is the only credential, and no personal data is stored.

## Decision

- **An account is a token,** with no email, name or password.
- **Creation:**
  - On first launch the user either creates an account or enters an existing token.
  - `POST /api/accounts` creates an account and returns its token. A server with `SIGNUP_PASSWORD` set creates one only for a request that carries the password ([ADR-0014](0014-signup-password.md)).
- **Token format:**
  - The server generates `loot_` followed by 32 hex characters, using `secrets.token_hex(16)` for 128 random bits.
  - Clients never choose a token. An unknown token gets 401, and the server never creates an account from a typed value.
  - Tokens are not UUIDs, for two reasons:
    - RFC 9562 says UUIDs "MUST NOT be used as security capabilities".
    - Item IDs are UUIDs and appear in URLs, so a UUID token would look like an ordinary ID.
  - The prefix lets secret scanners and log filters recognize a token.
- **Transport:**
  - The token travels only in the `Authorization: Bearer` header.
  - It never appears in a URL, whether in the path or the query string, and whatever the method.
  - It never appears in logs, error messages or exports either.
  - A sign-in's secret, which a passkey opens for a device, has the token's format and follows the same rules ([ADR-0030](0030-passkey-sign-in.md)).
- **Storage:**
  - The server stores only the SHA-256 hash of the token. A fast hash is enough because the token is random, unlike a password.
  - Each account has a separate internal ID, and items reference that ID. The token is never used as an identifier.
- **Scope:** every `/api/*` endpoint requires the token or a sign-in, including recognition, and every query is scoped to the account. The exceptions are account creation, the health check and the two routes of the passkey sign-in, `POST /api/sign-ins/options` and `POST /api/sign-ins`.
- **Frontend:**
  - The token, or the secret of a passkey's sign-in, is kept in `localStorage` through the settings store.
  - Settings shows the token with a copy button when the token opened the catalog, and shows none after a passkey's sign-in.
  - The token field is a password field, so browsers and password managers can save it.
- **Deletion:** Settings deletes the account with everything it owns, after a confirmation, and the token stops working at once.
- **Recovery and rotation:** a passkey opens the catalog without the token, and `POST /api/accounts/me/token` replaces the token with a new one, which seals the same account key, so no data changes ([ADR-0030](0030-passkey-sign-in.md)). The server holds only the token's hash, so an account without a passkey still loses its catalog with its token.

## Consequences

- Using the app needs no personal data. There is no password storage, reset flow or email delivery.
- **The token is the whole account,** and so is a sign-in while it lasts. Anyone who has either can read and delete the catalog. This requires:
  - HTTPS beyond the author's machine, which Render provides
  - a strict Content Security Policy, because any script on the page can read `localStorage`. The Render site sends one from `render.yaml` ([ADR-0013](0013-render-and-supabase.md)).
- **A lost token means a lost catalog,** unless the account has a passkey. The UI says so when it creates the account, and the operator's `pg_dump` is the only backup.
- **Images need a workaround,** because an `<img>` element cannot send the header:
  - The thumbnails and the full photos load through `fetch`, as data URLs, and the device keeps them by the photo's version ([ADR-0029](0029-pictures-on-the-device.md)).
- **The data is pseudonymous, not anonymous:**
  - Photos can still identify a person.
  - The server sees IP addresses, so logs must not pair IP addresses with account IDs.
  - GPS data does not leave the device, because the frontend re-encodes every photo through a canvas, which drops EXIF.
  - The privacy terms are decision D3 ([backlog.md](../backlog.md#privacy-and-legal-terms-d3)).
- **Whoever can create accounts spends the operator's credits.** On the author's machine only the author reaches the API, and the cloud's sign-up needs the shared password. A daily limit per account waits in the [backlog](../backlog.md#a-daily-limit-per-account).
- **A leaked token is replaced, not the account,** and the passkeys and the sign-ins stay ([ADR-0030](0030-passkey-sign-in.md)).
