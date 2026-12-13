# ADR-0006: Accounts are anonymous tokens

**Status:** Superseded by [ADR-0034](0034-password-accounts-and-an-instance-key.md) · 2026-11-20

This ADR superseded the PRD's "No user accounts". [ADR-0014](0014-signup-password.md) adds the shared sign-up password that closes the cloud's sign-up, [ADR-0030](0030-passkey-sign-in.md) adds passkeys beside the token, with the sign-ins of the devices and the token's replacement, and [ADR-0031](0031-passkeys-first.md) makes the passkey the first key of a new catalog and the token an optional backup, which a sign-in changes only with a passkey's confirmation.

## Context

The catalog lives on the server, so every stored item needs an owner and every request needs an identity.

Classic accounts need an email or a username, a password and a reset flow. That means storing personal data and sending email, which this non-commercial project does not need.

Mullvad VPN uses a simpler model: the server generates an account number, that number is the only credential, and no personal data is stored.

## Decision

- **An account is anonymous,** with no email, name or password: its keys are its passkeys and, when it has one, its token ([ADR-0031](0031-passkeys-first.md)).
- **Creation:**
  - On first launch the user creates a catalog, with the device's passkey or with a token, enters an existing token or signs in with a passkey.
  - `POST /api/accounts` creates an account with a token and returns the token; `POST /api/accounts/with-passkey/options` and `POST /api/accounts/with-passkey` create one with a passkey and no token ([ADR-0031](0031-passkeys-first.md)). A server with `SIGNUP_PASSWORD` set creates one only for a request that carries the password ([ADR-0014](0014-signup-password.md)).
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
  - The server stores only the SHA-256 hash of the token, and nothing for an account without one. A fast hash is enough because the token is random, unlike a password.
  - Each account has a separate internal ID, and items reference that ID. The token is never used as an identifier.
- **Scope:** every `/api/*` endpoint requires the token or a sign-in, including recognition, and every query is scoped to the account. The exceptions are the three routes of account creation, the health check and the two routes of the passkey sign-in, `POST /api/sign-ins/options` and `POST /api/sign-ins`.
- **Frontend:**
  - The token, or the secret of a passkey's sign-in, is kept in `localStorage` through the settings store.
  - Settings shows the token with a copy button when the token opened the catalog, and shows none after a passkey's sign-in, where it makes a backup token for a catalog without one, or replaces or removes the one it has.
  - The token field is a password field, so browsers and password managers can save it.
- **Deletion:** Settings deletes the account with everything it owns, after a confirmation, and the token, the passkeys and the sign-ins stop working at once.
- **Recovery and rotation:** a passkey opens the catalog without the token, and `POST /api/accounts/me/token` makes a token for an account without one, or replaces the one it has with a new one, which seals the same account key, so no data changes ([ADR-0030](0030-passkey-sign-in.md), [ADR-0031](0031-passkeys-first.md)). The server holds only the token's hash, so an account without a passkey still loses its catalog with its token, and one without a token with its passkeys.

## Consequences

- Using the app needs no personal data. There is no password storage, reset flow or email delivery.
- **The token is the whole account,** where the account has one, and a sign-in reads and edits the catalog while it lasts, and changes its keys only with a passkey's confirmation ([ADR-0031](0031-passkeys-first.md)). Anyone who has the token can read and delete the catalog. This requires:
  - HTTPS beyond the author's machine, which Render provides
  - a strict Content Security Policy, because any script on the page can read `localStorage`. The Render site sends one from `render.yaml` ([ADR-0013](0013-render-and-supabase.md)).
- **A lost token means a lost catalog,** unless the account has a passkey, and lost passkeys mean a lost catalog unless the account has a token. The UI says so when it shows a token, and the operator's `pg_dump` is the only backup.
- **Images need a workaround,** because an `<img>` element cannot send the header:
  - The thumbnails and the full photos load through `fetch`, as data URLs, and the device keeps them by the photo's version ([ADR-0029](0029-pictures-on-the-device.md)).
- **The data is pseudonymous, not anonymous:**
  - Photos can still identify a person.
  - The server sees IP addresses, so logs must not pair IP addresses with account IDs.
  - GPS data does not leave the device, because the frontend re-encodes every photo through a canvas, which drops EXIF.
  - The privacy terms are decision D3 ([backlog.md](../backlog.md#privacy-and-legal-terms-d3)).
- **Whoever can create accounts spends the operator's credits.** On the author's machine only the author reaches the API, and the cloud's sign-up needs the shared password. The credit limit of the instance's own key caps what they spend, with no daily limit per account ([backlog](../backlog.md#abuse-and-spending-limits)).
- **A leaked token is replaced, not the account,** and the passkeys and the sign-ins stay ([ADR-0030](0030-passkey-sign-in.md)).
