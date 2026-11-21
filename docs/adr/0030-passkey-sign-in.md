# ADR-0030: Passkeys sign in beside the token

**Status:** Superseded by [ADR-0034](0034-password-accounts-and-an-instance-key.md) · 2026-11-20

This ADR revises the recovery and rotation of [ADR-0006](0006-token-accounts.md) and the wrappings of the account key of [ADR-0028](0028-encryption-at-rest.md). [ADR-0031](0031-passkeys-first.md) makes the passkey the first key of a new catalog, the token an optional backup, and a sign-in's changes of the keys subject to a passkey's confirmation.

## Context

- **The token is the whole account** ([ADR-0006](0006-token-accounts.md)). The person saves it, carries it to each device and pastes it in. Only the token unwraps the account key ([ADR-0028](0028-encryption-at-rest.md)), so a lost token lost the catalog for good, and the answer to a leaked one was to delete the account.
- **A passkey** syncs through the platform's password manager, such as iCloud Keychain or Google Password Manager, so a lost device does not lose it. It is bound to the site, so it cannot be phished, and it needs no email or name of the person.
- **A passkey cannot take the token's place on every request:**
  - **It gives the server no secret.** The server keeps its public key, and the browser signs a challenge, with the person's unlock each time, so every request still needs a Bearer credential.
  - **A signature derives no key.** The account key must stay sealed by something that only the person holds: nothing reads an account's data without its credentials, the operator included.
- **The PRF extension** gives the browser 32 bytes for a salt, the same for the same passkey and salt, which the server cannot compute. They can derive a key, as the token does.
- **The alternatives weighed:**
  - **A passkey that only signs in,** with the account key in the server's reach: it would break the rule of ADR-0028.
  - **Recovery by email:** personal data and a mail service, which ADR-0006 keeps out.

## Decision

- **A passkey is one more wrapping of the account key:**
  - **Its key** is HKDF-SHA256 of the passkey's PRF bytes, with the account's ID as the salt and `minifull passkey key v1` as the info, 256 bits. It seals the account key once more, in `passkeys.wrapped_key`. The token's derivation has `minifull token key v1` and a sign-in's `minifull sign-in key v1`, so no two kinds of credential derive the same key.
  - **The PRF's salt** is a constant of the app, `PRF_SALT` in `app/auth/passkeys.py`, the same for every passkey: the output is the passkey's own.
  - **User verification** is required at the creation and at every sign-in, because the PRF output differs with and without it.
- **The PRF bytes follow the token's rules.** They travel in the body of the three requests that need them, creating a catalog with a passkey, adding a passkey and signing in, to the server alone, and nothing stores or logs them. `redact_tokens` cannot find them, since they have no prefix, so the routes log nothing of their bodies.
- **Adding a passkey,** from Settings, with the token or a sign-in:
  - `POST /api/passkeys/options` gives the creation's options, with a resident key and user verification required, the account's passkeys excluded, the account's ID as the user handle and the app's name as the name that the device's passkey picker shows. It gives too the options of an assertion with the new passkey, which follows the creation at once, because a browser may evaluate no PRF at the creation and some authenticators give it only at an assertion.
  - `POST /api/passkeys` takes the creation's response, that assertion's response, the PRF bytes and a label. It verifies both responses with py_webauthn, and stores the credential ID, the COSE public key, the sign count, the label and the wrapped key.
  - **No passkey exists without PRF bytes:** a device whose assertion gives none has nothing to send.
  - `GET /api/passkeys` lists the account's passkeys, and `DELETE /api/passkeys/{id}` removes one, but the last passkey of an account without a token ([ADR-0031](0031-passkeys-first.md)).
- **Signing in:**
  - `POST /api/sign-ins/options` needs no token: the passkey names the account.
  - `POST /api/sign-ins` verifies the signature against the stored public key and the sign count, checks the user handle when the response carries one, unwraps the account key with the PRF bytes and opens a sign-in. An unknown passkey, a signature that does not verify and PRF bytes that do not open the seal get 401.
- **A sign-in is a device's credential:**
  - **Its secret** is random, in the token's format, `loot_` and 32 hex characters, so the secret scan of `AGENTS.md` and `redact_tokens` cover it.
  - **It is stored** as its SHA-256, with the account key sealed by a key derived from it, in `sign_ins`, as the token's are in `accounts`.
  - **It lasts 30 days,** `SIGN_IN_DAYS`, and every request of the device carries it as the Bearer.
  - **`current_credential`** finds the account by its token or by a sign-in that has not expired, and `account_key` unwraps with whichever it was. `GET /api/accounts/me` says which in `signedInBy`, `token` or `passkey`.
  - **It ends:** `DELETE /api/sign-ins/current` ends this device's, and `DELETE /api/sign-ins` every sign-in of the account, *Sign out everywhere*. A sign-in drops the account's expired ones. Removing a passkey ends none of the sign-ins it opened.
- **The challenges** live in `passkey_challenges` for five minutes, each with its purpose, so that no response spends another ceremony's. A response spends its challenge whatever the verification then finds, and each new ceremony drops the expired ones. A registration's challenge names its account, a creation's the ID that the new account will get, a confirmation's its account, and a sign-in's names none ([ADR-0031](0031-passkeys-first.md)).
- **Two more routes need no token:** the two sign-in routes, beside the three of account creation and the health check. They still need the client header, and `tests/test_accounts.py` lists them in `PUBLIC_ROUTES`.
- **The token stays,** as the key of last resort, optional since [ADR-0031](0031-passkeys-first.md): for a device or a browser without PRF, for the README's demo account, which reviewers cannot open with the author's passkey, and for `app.search.backfill`, which reads a token from stdin.
- **The token can be made and replaced.** `POST /api/accounts/me/token` seals the same account key under a new token, so no data changes: a backup token for an account without one, or a new token in place of the one it had, which stops at once, while the passkeys and the sign-ins stay: a leaked token is replaced, not the account.
- **The relying party** is `PASSKEY_RP_ID`, the site's host: `localhost` by default, and `loot-explorer.onrender.com` in the cloud, which `render.yaml` marks `sync: false`. The origins that may answer a ceremony are `CORS_ALLOWED_ORIGINS`.
- **py_webauthn,** the library `webauthn`, verifies the ceremonies in the process. No external service takes part.
- **The migration** adds the three tables, with row-level security on and no policy ([ADR-0013](0013-render-and-supabase.md)). An account adds its passkey from Settings, so no data moves.

## Consequences

- **A lost token no longer loses the catalog** when the account has a passkey, which syncs to the person's devices. Without a passkey, a lost token still loses it for good.
- **A leaked token is replaced,** not the account.
- **A leak from a device's `localStorage`** is a sign-in, which expires within 30 days and which *Sign out everywhere* ends. While it lasts, it reads and edits the catalog, and changes none of its keys without a passkey's confirmation ([ADR-0031](0031-passkeys-first.md)).
- **The sign-in's secret sits in `localStorage`,** as the token did, under the same Content Security Policy ([ADR-0013](0013-render-and-supabase.md)).
- **The operator still reads nothing:** the database holds the account key only sealed, by the token's key, each passkey's and each sign-in's, and none of them can be derived from what it holds.
- **A breach of the database reads more that is open:** each account's passkeys, with their credential IDs, public keys, sign counts, labels and times, and when its sign-ins opened and expire. The label is the person's own text, so it can name a device or a person.
- **The label:** every passkey has one, 1 to 40 characters, which the API rejects rather than normalizes, as it does an item's fields.
- **Two anonymous routes write rows.** Each `POST /api/sign-ins/options` adds a challenge, without a token and without a limit on the pace. The five-minute expiry bounds the table to the challenges of the last five minutes.
- **A browser without PRF** signs in nowhere with a passkey added elsewhere, and the token signs in there. Support varies by platform, browser and password manager ([backlog](../backlog.md#passkeys-on-real-devices)).
- **WebAuthn needs a secure context:** a phone on the local network over HTTP cannot use it, and `localhost` has passkeys of its own, apart from the cloud's.
- **A passkey belongs to its relying party ID.** `onrender.com` is on the Public Suffix List, so the cloud's passkeys belong to `loot-explorer.onrender.com` itself, and a move to another domain orphans every one of them. The token recovers: sign in with it, and add a passkey again. A catalog without a token is lost with them, so a backup token comes before such a move ([ADR-0031](0031-passkeys-first.md)).
- **The tests use a fake authenticator,** `tests/passkeys.py`, with an EC P-256 key, which answers the options as a browser does and derives PRF bytes as an authenticator does, and the Playwright spec of the start screen Chromium's virtual authenticator. Nothing checks a real authenticator or browser: the PRF support of each device, the sign-in by QR code from a phone and an export between password managers are untested, on the author's devices too.
- **`webauthn` becomes a dependency,** with `cbor2`, `pyasn1`, `pyasn1-modules` and `pyopenssl`. No new external service.
