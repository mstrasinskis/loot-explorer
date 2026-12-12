# ADR-0034: An account has a name and a password

**Status:** Accepted · 2026-11-20 · Updated 2026-12-12

The code implements this ADR, from step 3 of [Stage 9](../roadmap.md#stage-9-the-self-hosted-release), and the container and `BASE_URL` that it names from step 4, the image. It stands on who runs the app in [ADR-0033](0033-one-image-with-sqlite.md), and needs neither its image nor SQLite. It supersedes [ADR-0006](0006-token-accounts.md), [ADR-0030](0030-passkey-sign-in.md) and [ADR-0031](0031-passkeys-first.md), and revises what a creation takes in [ADR-0014](0014-signup-password.md). It also decided a key of the instance, `ENCRYPTION_KEY`, which wrapped the account keys of the seal at rest of [ADR-0028](0028-encryption-at-rest.md): [ADR-0039](0039-no-encryption-at-rest.md) removed the key with the seal, and stores the content in the clear. [ADR-0040](0040-the-sign-in-in-a-cookie.md) carries the browser's sign-in in an `HttpOnly` cookie, where this ADR kept it in `localStorage`. [ADR-0042](0042-a-passkey-resets-a-forgotten-password.md) lets a passkey set a forgotten password's new one, and offers a passkey after the creation. [ADR-0043](0043-accounts-with-passkeys-alone.md) takes the password away: a catalog is created with its first passkey, a passkey confirms each change of the keys, and whoever runs the instance gives a recovery code; the name, the sign-ins and the passkeys' ceremonies stay as this ADR has them. Step 4 of Stage 10 built it ([roadmap](../roadmap.md#stage-10-accounts-with-passkeys-alone)), and the code implements ADR-0043 where this ADR has the password.

## Context

- **Whoever runs an instance is its owner,** or someone its people know ([ADR-0033](0033-one-image-with-sqlite.md)). [ADR-0028](0028-encryption-at-rest.md) kept the operator of a cloud out of strangers' catalogs, and turned a key in the environment down because that operator would hold it. Here that person owns the machine and chooses the code it runs, and such code can keep any key that a request brings. The promise holds only against an operator who does not try.
- **What the sealing by the credentials costs:**
  - **A lost key loses the catalog for good,** and nobody can help: there is nothing to reset.
  - **A passkey must give PRF bytes,** which not every browser, device and password manager does, and which no real device has confirmed here ([backlog](../backlog.md#passkeys-on-real-devices)).
  - **Nothing opens content outside a request of its account.** A start cannot migrate sealed content, the backfill reads a token from stdin, and no job re-embeds the catalogs after a change of the model.
  - **A change of the keys has rules of its own:** the confirmation by a passkey, the last key that cannot go, and three prompts of the device to add a passkey ([ADR-0031](0031-passkeys-first.md)).
- **What people know from other self-hosted apps:** a name and a password, and a passkey as a quicker way in.
- **What the code has already:** the sign-ins as the devices' credentials, py_webauthn with its ceremonies, and `cryptography`, which has Argon2id. In the project's environment a hash at 19 MiB, two passes and one lane takes about 25 ms on the author's machine.
- **The alternatives weighed:**
  - **The account key sealed by the password,** as the token sealed it, with a slow derivation and a recovery key beside it: it keeps a host that holds the disk and the settings out of the stored content. It keeps every cost above, and a forgotten password without a saved recovery key loses a catalog.
  - **A pepper in the password hashes,** a secret setting of the instance: a copy of the database without it would give nothing to guess against. It would be one more required key, and a new one would end every password.
  - **A session cookie, `HttpOnly`,** in place of the secret in `localStorage`: no script on the page could read it. Every request and the loading of the pictures would change, against a risk that the Content Security Policy bounds already. [ADR-0040](0040-the-sign-in-in-a-cookie.md) made that change, for the pictures that the browser then caches itself.
  - **An identity provider of the household,** over OpenID Connect: only those who run one want it, and nothing here stands in its way later.
  - **An email address as the name, with a reset by mail:** a mail service and personal data, which [ADR-0006](0006-token-accounts.md) kept out.

## Decision

- **An account has a name and a password.**
  - **The name** is the person's choice, 3 to 40 characters, unique on the instance whatever its case. It is no email address, and nothing sends mail. Settings shows it, and a passkey carries it in the device's picker.
  - **The password** has 12 to 128 characters, with no rule on what they are. Its fields are password fields, so a password manager makes and keeps it.
  - **It is stored as an Argon2id hash,** a PHC string with a salt of its own, at 19 MiB, two passes and one lane, made by `cryptography` in a thread. A sign-in whose hash has older parameters stores a new one.
  - **A new password** takes the current one, in Settings, and ends every other sign-in of the account.
- **Creating a catalog:** `POST /api/accounts` takes the name and the password, with the sign-up password where the instance asks for one ([ADR-0033](0033-one-image-with-sqlite.md)). It creates the account and a sign-in of the device, and sets the sign-in's cookie, so the catalog opens. A name that is taken is refused.
- **Signing in:**
  - **With the password:** `POST /api/sign-ins/password` takes the name and the password. An unknown name and a wrong password get the same 401 after the same work, because the server hashes for an unknown name too.
  - **With a passkey:** `POST /api/sign-ins/options` and `POST /api/sign-ins`, as today without the PRF. The passkey names the account, and the server verifies its signature.
- **The guesses are limited by the name.** After five wrong passwords in a row for a name, the server refuses the next ones with 429 `rate_limited`, for a minute at first and twice as long after each further one, up to fifteen minutes, until a right password. The count lives in the process, as the request limit does. A passkey signs in all the same, and the sign-ins that exist keep working.
- **A sign-in is a device's credential,** as today: a secret in the token's format, `loot_` and 32 hex characters, stored as its SHA-256, for 30 days. The browser carries it in an `HttpOnly` cookie, `loot_sign_in`, and a script as the Bearer ([ADR-0040](0040-the-sign-in-in-a-cookie.md)). `GET /api/accounts/me` says the name and which of the two opened the sign-in. `DELETE /api/sign-ins/current` ends the device's, and `DELETE /api/sign-ins` all of them.
- **A passkey is an addition, made in Settings:**
  - `POST /api/passkeys/options` gives the creation's options, with a resident key and user verification required, the account's passkeys excluded, the account's ID as the user handle and its name as the user's name. `POST /api/passkeys` takes the creation's response and a label. No assertion follows the creation, and nothing asks for the PRF.
  - `GET /api/passkeys` lists them, and `DELETE /api/passkeys/{id}` removes one, the last included.
  - **The challenges** keep two purposes, `registration` and `sign_in`.
  - **The relying party** is the host of the app's address, `BASE_URL` ([ADR-0033](0033-one-image-with-sqlite.md)).
  - **Where the browser allows no passkey,** on plain HTTP beyond `localhost`, the start screen and Settings show none, and the password signs in.
- **The current password confirms what outlives a sign-in:** a new password, a passkey's adding and removal, and the catalog's deletion carry it in their body, whichever way the sign-in opened. Without it, or with a wrong one, they get 403. The confirmation by a passkey leaves, but for the reset of a forgotten password ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)).
- **The token leaves:** the backup token and the sign-in with a token. Three routes of account creation become one, and `POST` and `DELETE /api/accounts/me/token` and `POST /api/passkeys/confirmations/options` go.
- **The wrappings by the credentials go:** `passkeys.wrapped_key`, `sign_ins.wrapped_key`, the keys that the credentials derived and the PRF's salt. No credential seals anything.
- **A forgotten password:** `python -m app.auth.reset_password NAME`, in the container, asks for a new password at the terminal, without an echo, stores its hash and ends the account's sign-ins. `python -m app.auth.accounts` lists the names with the days they were made. There is no administrator and no role: whoever reaches the container's shell runs the instance. A person with a passkey sets the new password themselves ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)).
- **The commands need no credential of an account.** The seed asks for the name and the password of the account it makes, the backfill takes a name, or runs over every account, and the smoke checks create their accounts through the API, as before.
- **Sign-up stays as [ADR-0033](0033-one-image-with-sqlite.md) has it:** closed once the instance has a catalog, unless a sign-up password lets more people in ([ADR-0014](0014-signup-password.md)).
- **The start screen** has two forms, *Sign in* and *Create a new catalog*, each a name and a password, with *Sign in with a passkey* beside the first. Settings has the name, *Change password*, the passkeys, *Sign out*, *Sign out everywhere* and the deletion of the catalog. The help says the same.
- **No data is migrated.** The catalogs of the token's accounts were sealed by credentials that the new accounts do not have, so a database from before them is recreated, with its photos.

## Consequences

- **A copy of the data directory holds the accounts' names, the password hashes, the passkeys with their labels and public keys, and the times of the sign-ins,** beside the catalogs, which it holds in the clear ([ADR-0039](0039-no-encryption-at-rest.md)).
- **The hashes in a copy can be guessed at,** at Argon2id's pace. A guessed password signs in to the instance, if its holder reaches it, and anywhere else the person used it.
- **Nothing keeps the operator out:** whoever runs the instance can read every catalog on it.
- **A forgotten password loses nothing:** a passkey of the account sets a new one ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)), and otherwise whoever runs the instance does, so a person without a passkey on someone else's instance asks them.
- **The app knows its people by a name.** The account without personal data of [ADR-0006](0006-token-accounts.md) ends there, and whoever runs the instance can tell whose a catalog is, which nobody can today ([ADR-0014](0014-signup-password.md)).
- **A password alone opens a catalog.** There is no second factor. A passkey is the stronger way in, and nothing requires one. An instance on the public internet rests on the length of its passwords and on the limit of the guesses.
- **The limit can hold a name's password back:** whoever knows a name keeps it at the limit with wrong guesses. The person's passkey and their open sign-ins still work, and a restart clears the count.
- **A person who signs in only with a passkey still needs the password** to change the keys, and sets a new one with the passkey if they lost it ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)).
- **On a plain HTTP address the password crosses the network in the clear** at each sign-in, as the sign-in's secret does with every request.
- **No catalog is lost with a passkey or with a host name.** Another host in `BASE_URL` orphans the passkeys, and the password signs in and adds them again.
- **A passkey works on every authenticator that can make one.** Adding it takes one prompt of the device and the password, where it took three prompts. No real device has run the ceremonies yet ([backlog](../backlog.md#passkeys-on-real-devices)), and the PRF is no longer among the unknowns.
- **A job can read the catalogs** without a credential of an account: the backfill over every account after a change of the embedding model, on a schedule too. Nothing here decides one.
- **The API changes:** the creation, the sign-in with a password, the body of the passkeys' routes and of the deletion, the answer about the account, and the routes that go. `openapi.json` and the generated types follow, and the site and the API change together.
- **Much of the newest code is rewritten.** On the backend, `passkeys.py` loses the creation's ceremony, the confirmation and the PRF, and `tokens.py` keeps the sign-ins' format and the log's filter. On the frontend, the forms of the token and `confirmation.ts` go, and the start screen and two sections of Settings change. The tests of the accounts, the passkeys and the keys, the fake authenticator and the Playwright spec of the start screen follow.
- **The help changes with it:** `settings-token-and-theme.md` and `what-the-app-does.md`, whose ingestion is a paid run.
- **Argon2id is checked in the project's environment,** not yet in the image's.
- **No new dependency and no new external service.**
