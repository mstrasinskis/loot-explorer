# ADR-0034: An account has a name and a password, and a key of the instance seals the data

**Status:** Accepted · 2026-11-20

The code implements this ADR, from step 3 of [Stage 9](../roadmap.md#stage-9-the-self-hosted-release), and the container and `BASE_URL` that it names from step 4, the image. It stands on who runs the app in [ADR-0033](0033-one-image-with-sqlite.md), and needs neither its image nor SQLite. It supersedes [ADR-0006](0006-token-accounts.md), [ADR-0030](0030-passkey-sign-in.md) and [ADR-0031](0031-passkeys-first.md), and revises what wraps the account key and who can open it in [ADR-0028](0028-encryption-at-rest.md) and what a creation takes in [ADR-0014](0014-signup-password.md).

## Context

- **Whoever runs an instance is its owner,** or someone its people know ([ADR-0033](0033-one-image-with-sqlite.md)). [ADR-0028](0028-encryption-at-rest.md) kept the operator of a cloud out of strangers' catalogs, and turned a key in the environment down because that operator would hold it. Here that person owns the machine and chooses the code it runs, and such code can keep any key that a request brings. The promise holds only against an operator who does not try.
- **What the sealing by the credentials costs:**
  - **A lost key loses the catalog for good,** and nobody can help: there is nothing to reset.
  - **A passkey must give PRF bytes,** which not every browser, device and password manager does, and which no real device has confirmed here ([backlog](../backlog.md#passkeys-on-real-devices)).
  - **Nothing opens content outside a request of its account.** A start cannot migrate sealed content, the backfill reads a token from stdin, and no job re-embeds the catalogs after a change of the model.
  - **A change of the keys has rules of its own:** the confirmation by a passkey, the last key that cannot go, and three prompts of the device to add a passkey ([ADR-0031](0031-passkeys-first.md)).
- **What people know from other self-hosted apps:** a name and a password, a passkey as a quicker way in, and a secret key of the instance among its settings.
- **What still deserves a seal.** A catalog says what a household owns, what it cost and where it is kept, with photos of its rooms. Its copies leave the machine more easily than anyone breaks into it: a backup in a cloud drive, a host's snapshot, a disk that changes hands.
- **What the code has already:** the seal of ADR-0028 with an account key per catalog, the sign-ins as the devices' credentials, py_webauthn with its ceremonies, and `cryptography`, which has Argon2id. In the project's environment a hash at 19 MiB, two passes and one lane takes about 25 ms on the author's machine.
- **The alternatives weighed:**
  - **The account key sealed by the password,** as the token seals it today, with a slow derivation and a recovery key beside it: it keeps a host that holds the disk and the settings out of the stored content. It keeps every cost above, and a forgotten password without a saved recovery key loses a catalog.
  - **No seal,** as most self-hosted apps store their data: the least code. The seal exists, and it takes the copies of the directory out of what there is to worry about.
  - **The whole database file encrypted,** with SQLCipher: it would hide the names, the counts and the times too. It is a native build of SQLite, in the image and in development, the photos would need the seal anyway, and the key is the same key in the same place.
  - **An instance key that the first start makes, in the data directory:** one required setting fewer. The key would lie in every copy of the directory, and the seal would close none of them.
  - **The host's disk encryption:** it answers a disk that leaves the provider's hands. A snapshot or a backup taken through the host is open.
  - **A pepper from the instance key in the password hashes:** a copy without the key would give nothing to guess against. A new instance key would end every password.
  - **A session cookie, `HttpOnly`,** in place of the secret in `localStorage`: no script on the page could read it. Every request and the loading of the pictures would change, against a risk that the Content Security Policy bounds already.
  - **An identity provider of the household,** over OpenID Connect: only those who run one want it, and nothing here stands in its way later.
  - **An email address as the name, with a reset by mail:** a mail service and personal data, which [ADR-0006](0006-token-accounts.md) kept out.

## Decision

- **An account has a name and a password.**
  - **The name** is the person's choice, 3 to 40 characters, unique on the instance whatever its case. It is no email address, and nothing sends mail. Settings shows it, and a passkey carries it in the device's picker.
  - **The password** has 12 to 128 characters, with no rule on what they are. Its fields are password fields, so a password manager makes and keeps it.
  - **It is stored as an Argon2id hash,** a PHC string with a salt of its own, at 19 MiB, two passes and one lane, made by `cryptography` in a thread. A sign-in whose hash has older parameters stores a new one.
  - **A new password** takes the current one, in Settings, and ends every other sign-in of the account.
- **Creating a catalog:** `POST /api/accounts` takes the name and the password, with the sign-up password where the instance asks for one ([ADR-0033](0033-one-image-with-sqlite.md)). It creates the account, its account key and a sign-in of the device, and answers the sign-in's secret, so the catalog opens. A name that is taken is refused.
- **Signing in:**
  - **With the password:** `POST /api/sign-ins/password` takes the name and the password. An unknown name and a wrong password get the same 401 after the same work, because the server hashes for an unknown name too.
  - **With a passkey:** `POST /api/sign-ins/options` and `POST /api/sign-ins`, as today without the PRF. The passkey names the account, and the server verifies its signature.
- **The guesses are limited by the name.** After five wrong passwords in a row for a name, the server refuses the next ones with 429 `rate_limited`, for a minute at first and twice as long after each further one, up to fifteen minutes, until a right password. The count lives in the process, as the request limit does. A passkey signs in all the same, and the sign-ins that exist keep working.
- **A sign-in is a device's credential,** as today: a secret in the token's format, `loot_` and 32 hex characters, stored as its SHA-256, the Bearer of every request for 30 days, kept in `localStorage`. It seals nothing any more. `GET /api/accounts/me` says the name and which of the two opened the sign-in. `DELETE /api/sign-ins/current` ends the device's, and `DELETE /api/sign-ins` all of them.
- **A passkey is an addition, made in Settings:**
  - `POST /api/passkeys/options` gives the creation's options, with a resident key and user verification required, the account's passkeys excluded, the account's ID as the user handle and its name as the user's name. `POST /api/passkeys` takes the creation's response and a label. No assertion follows the creation, and nothing asks for the PRF.
  - `GET /api/passkeys` lists them, and `DELETE /api/passkeys/{id}` removes one, the last included.
  - **The challenges** keep two purposes, `registration` and `sign_in`.
  - **The relying party** is the host of the app's address, `BASE_URL` ([ADR-0033](0033-one-image-with-sqlite.md)).
  - **Where the browser allows no passkey,** on plain HTTP beyond `localhost`, the start screen and Settings show none, and the password signs in.
- **The current password confirms what outlives a sign-in:** a new password, a passkey's adding and removal, and the catalog's deletion carry it in their body, whichever way the sign-in opened. Without it, or with a wrong one, they get 403. The confirmation by a passkey leaves.
- **The token leaves:** the backup token and the sign-in with a token. Three routes of account creation become one, and `POST` and `DELETE /api/accounts/me/token` and `POST /api/passkeys/confirmations/options` go.
- **The instance key is `ENCRYPTION_KEY`,** a required setting: 32 random bytes as 64 hex characters, which `openssl rand -hex 32` makes. Without it, or with a value of another shape, the server does not start, and its message gives that command. `.env.example` names it, and it follows the rules of the OpenRouter key.
- **It wraps the account keys, and nothing else.** Each account keeps its account key, 256 random bits, which seals its content as [ADR-0028](0028-encryption-at-rest.md) has it: the same values, the same associated data, the same open columns, and the photos. The account key is stored once, in `accounts.wrapped_key`, sealed by a key that HKDF-SHA256 derives from the instance key with the info `loot-explorer account key wrapping v1`. The seal's code and format therefore stay, and a new instance key seals one row per account again, not the content.
- **The wrappings by the credentials go:** `passkeys.wrapped_key`, `sign_ins.wrapped_key`, the three derivations of `app/auth/keys.py` and the PRF's salt.
- **A request opens its account's key** in `account_key`, with the instance key, once `current_credential` has found the account by its sign-in. The account key lives only in the request's memory, as today, and the instance key only in the settings. No log line, error, response or row holds either.
- **A start checks the key.** It opens the account key of one account, where there is one, and stops when that fails, saying that `ENCRYPTION_KEY` is not the key of this data. No start seals under a second key.
- **A new instance key** takes two settings and a restart, and no command: the new key in `ENCRYPTION_KEY`, and the old one in `ENCRYPTION_KEY_PREVIOUS`. A start that finds the account keys closed to the first and open to the second seals each of them again under the new key, in one transaction, instead of stopping, and says so in the log. The second setting is then removed.
- **A forgotten password:** `python -m app.auth.reset_password NAME`, in the container, asks for a new password at the terminal, without an echo, stores its hash and ends the account's sign-ins. `python -m app.auth.accounts` lists the names with the days they were made. There is no administrator and no role: whoever reaches the container's shell runs the instance.
- **The commands need no credential of an account.** The seed asks for the name and the password of the account it makes, the backfill takes a name, or runs over every account, and the smoke checks create their accounts through the API, as before.
- **Sign-up stays as [ADR-0033](0033-one-image-with-sqlite.md) has it:** closed once the instance has a catalog, unless a sign-up password lets more people in ([ADR-0014](0014-signup-password.md)).
- **The start screen** has two forms, *Sign in* and *Create a new catalog*, each a name and a password, with *Sign in with a passkey* beside the first. Settings has the name, *Change password*, the passkeys, *Sign out*, *Sign out everywhere* and the deletion of the catalog. The help says the same.
- **No data is migrated.** The account keys of today are sealed by credentials that the new accounts do not have, so a database that exists is recreated, with its photos, as [ADR-0028](0028-encryption-at-rest.md) recreated it.

## Consequences

- **A copy of the data directory without the key opens no content:** a backup, a host's snapshot, a disk that changes hands. It reads what [ADR-0028](0028-encryption-at-rest.md) leaves open, and with it the accounts' names, the password hashes, the passkeys with their labels and public keys, and the times of the sign-ins.
- **What it does not protect against:**
  - **Whoever has the key and the data:** the person who runs the instance, who can read every catalog on it, and a host that keeps both, however far apart.
  - **A backup that holds the key,** such as one folder with `.env` beside `data/`. The guide of backups says to copy the data directory alone, and to keep the key in a password manager ([running.md](../running.md#backup-and-restore)).
  - **A compromised server and the providers,** as before.
  - **A guessed password.** The hashes in a copy can be guessed at, at Argon2id's pace. A guessed password opens nothing in the copy. It signs in to the instance, if its holder reaches it, and anywhere else the person used it.
- **Nothing keeps the operator out any more.** `AGENTS.md`, the README, [architecture.md](../architecture.md) and the [security review](../security-review.md) rest on a key that only an account's credentials open. Each says who opens it now once the accounts change, and the review's properties need a new pass.
- **A lost instance key loses every catalog on the instance,** and nobody recovers it. An export ([ADR-0033](0033-one-image-with-sqlite.md)) is the only copy that needs no key.
- **A new instance key does not close the old copies.** The account keys stay the same, so a backup taken before the change opens with the old key.
- **A forgotten password loses nothing:** whoever runs the instance sets a new one. Nobody else can, so a person on someone else's instance asks them.
- **The app knows its people by a name.** The account without personal data of [ADR-0006](0006-token-accounts.md) ends there, and whoever runs the instance can tell whose a catalog is, which nobody can today ([ADR-0014](0014-signup-password.md)).
- **A password alone opens a catalog.** There is no second factor. A passkey is the stronger way in, and nothing requires one. An instance on the public internet rests on the length of its passwords and on the limit of the guesses.
- **The limit can hold a name's password back:** whoever knows a name keeps it at the limit with wrong guesses. The person's passkey and their open sign-ins still work, and a restart clears the count.
- **A person who signs in only with a passkey still needs the password** to change the keys, and asks for a reset if they lost it.
- **On a plain HTTP address the password crosses the network in the clear** at each sign-in, as the token does today with every request.
- **No catalog is lost with a passkey or with a host name.** Another host in `BASE_URL` orphans the passkeys, and the password signs in and adds them again.
- **A passkey works on every authenticator that can make one.** Adding it takes one prompt of the device and the password, where it took three prompts. No real device has run the ceremonies yet ([backlog](../backlog.md#passkeys-on-real-devices)), and the PRF is no longer among the unknowns.
- **A start can migrate sealed content,** because it holds the key. No release has to read an old shape at the account's next request.
- **A job can read the catalogs:** the backfill over every account after a change of the embedding model, on a schedule too. Nothing here decides one.
- **The API changes:** the creation, the sign-in with a password, the body of the passkeys' routes and of the deletion, the answer about the account, and the routes that go. `openapi.json` and the generated types follow, and the site and the API change together.
- **Much of the newest code is rewritten.** On the backend, `app/auth/keys.py` shrinks to one wrapping, `passkeys.py` loses the creation's ceremony, the confirmation and the PRF, and `tokens.py` keeps the sign-ins' format and the log's filter. On the frontend, the forms of the token and `confirmation.ts` go, and the start screen and two sections of Settings change. The tests of the accounts, the passkeys and the keys, the fake authenticator and the Playwright spec of the start screen follow.
- **The help changes with it:** `settings-token-and-theme.md` and `what-the-app-does.md`, whose ingestion is a paid run.
- **`ENCRYPTION_KEY` joins the secrets of `AGENTS.md`.** The scan cannot find it, because it has no format of its own.
- **Argon2id is checked in the project's environment,** not yet in the image's.
- **No new dependency and no new external service.**
