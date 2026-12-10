# AGENTS.md — backend/app/auth

The code map of `app/auth/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/auth/`: who a request is: the accounts, the passwords, the instance key, the passkeys, the sign-ins and the dependencies that guard every route ([ADR-0034](../../../docs/adr/0034-password-accounts-and-an-instance-key.md)).
  - `keys.py`: the instance key and the account keys that it wraps ([ADR-0028](../../../docs/adr/0028-encryption-at-rest.md)). A change to `WRAPPING_INFO`, part of the key's derivation, would open no account key. `check_instance_key()` runs first in the lifespan, and stops the start when the key opens no account's key. With `ENCRYPTION_KEY_PREVIOUS`, `rewrap_account_keys()` wraps every account key again under the new key, in one transaction.
  - `passwords.py`: the bounds of a name and a password, `name_key()`, the name as the instance compares it, and the Argon2id hashes, in `HASH_THREADS`, a pool of their own, so a flood of sign-ins takes no thread of the default pool.
    - A sign-in with an unknown name verifies against `unknown_name_hash()`, so it takes the same work as a wrong password.
    - `PasswordGuesses` counts each name's wrong passwords in a row, in the process. After `WRONG_GUESSES`, the name takes no password for a while, twice as long after each further one up to a cap, until a right one. A guess counts before its check, so guesses sent at once cannot pass the limit together. A try's work does not grow with the names kept.
    - `SignInChecks` caps the sign-ins with a password checked at once. One beyond the cap gets 429 before its name's count, so it counts as no guess (`docs/security-review.md`, O-10).
  - `tokens.py`: the sign-ins' secrets, stored only as their SHA-256, and `RedactTokens`, the log filter. `sign_ins.py`: the devices' sign-ins, made, found unless expired, and ended.
  - `accounts.py`: the accounts and their passwords.
    - `create_account()` checks the rules of sign-up and the name again under the write lock, so no two requests both become the first catalog.
    - `sign_in_with_password()` gives an unknown name and a wrong password the same 401, after the same hash. It refuses with 429 while `SignInChecks` is full or the name waits. It replaces a hash with older parameters only over the hash it checked, so a password changed meanwhile stays.
    - `confirm_password()` comes first in the routes that change what outlives a sign-in. A wrong password counts against the name's limit, so a leaked sign-in cannot guess it either.
    - `set_password()` ends the account's sign-ins but the one it keeps. `delete_account()` deletes the account through the cascades and queues its photo folder, in one commit. `signup_password_matches()` compares in constant time.
    - `uv run python -m app.auth.accounts` lists the accounts.
  - `reset_password.py`: `uv run python -m app.auth.reset_password NAME`, which ends every sign-in of the account. The account key stays: the instance key wraps it, not the password.
  - `passkeys.py`: the passkeys, over py_webauthn. Each challenge carries its `ChallengePurpose`, and a registration's its account, so no response spends another ceremony's. A response spends its challenge whatever the verification then finds. Both ceremonies require user verification, and `sign_in()` checks the sign count and the user handle too. Nothing asks for the PRF.
  - `dependencies.py`: `require_client_header`, `CurrentCredential`, `CurrentAccount`, `AccountKey`, `PasswordGuessesDep` and `SignInChecksDep`. `current_credential` commits its lookup, so a route starts with no transaction open. The account key lives only in the request and its background tasks.
  - `schemas.py`: the API models, with WebAuthn's options and responses as the browser's JSON. A name with spaces at its ends is refused, never trimmed. `ConfirmedRequest` carries the current password.
  - `router.py`: `POST /api/accounts`, `GET /api/accounts/me`, `PUT /api/accounts/me/chat-mode`, `PUT /api/accounts/me/password`, `DELETE /api/accounts/me`, `POST /api/passkeys/options`, `POST /api/passkeys`, `GET /api/passkeys`, `DELETE /api/passkeys/{passkey_id}`, `POST /api/sign-ins/password`, `POST /api/sign-ins/options`, `POST /api/sign-ins`, `DELETE /api/sign-ins/current` and `DELETE /api/sign-ins`.
    - `chatMode` is null while `offers_chat_modes()` is false, and a mode set meanwhile is kept.
    - A new password keeps the request's sign-in. Removing a passkey ends none of its sign-ins.
    - `POST /api/passkeys` checks the password before it spends the challenge.
