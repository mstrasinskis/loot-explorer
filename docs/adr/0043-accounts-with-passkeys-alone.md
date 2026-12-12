# ADR-0043: An account has a name and passkeys, and no password

**Status:** Accepted · 2026-12-12

Stage 10 builds it ([roadmap](../roadmap.md#stage-10-accounts-with-passkeys-alone)), and until then the code implements [ADR-0034](0034-password-accounts-and-an-instance-key.md) and [ADR-0042](0042-a-passkey-resets-a-forgotten-password.md). It supersedes ADR-0042 and revises ADR-0034: the password leaves with its hashes, its limit of guesses, its confirmation of changes and its command, and passkeys take each of its places. The name, the sign-ins with their cookie ([ADR-0040](0040-the-sign-in-in-a-cookie.md)), the passkeys' ceremonies without the PRF, the relying party and sign-up ([ADR-0033](0033-one-image-with-sqlite.md), [ADR-0014](0014-signup-password.md)) stay as they are.

## Context

- **The password does five things today:**
  1. a catalog is created with it;
  2. it signs in on a device that holds no passkey of the account;
  3. it confirms what outlives a sign-in: a passkey's adding and removal, the catalog's deletion and a new password;
  4. whoever runs the instance sets a new one for a person who lost theirs, with `python -m app.auth.reset_password NAME`;
  5. the seed and the smoke checks create their accounts with one.
- **A passkey is already the stronger way in** ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)). It is bound to the site, so it cannot be phished, it is guarded by the device's unlock, and iCloud Keychain, Google Password Manager or another password manager syncs it. A password can be guessed, at the limit's pace on the instance and at Argon2id's on a copy of the database, it is reused elsewhere, and it is forgotten, as the author's was minutes after a catalog's creation.
- **The PRF no longer stands in the way.** [ADR-0031](0031-passkeys-first.md) started a catalog with a passkey, and ADR-0034 gave that up because the passkey had to give PRF bytes to seal the catalog, which not every authenticator does. The seal left with [ADR-0039](0039-no-encryption-at-rest.md), and since ADR-0034 every authenticator that makes passkeys works here.
- **Nearly every device makes passkeys:** iPhones and iPads from iOS 16, Macs, Android 9 and later with Google's services, Windows 10 and 11 with Windows Hello, Linux through Chrome or a password manager's extension, and any computer with a FIDO2 security key or a phone over the QR code. What cannot:
  - iPhones and iPads that stay on iOS 15, such as the iPhone 7 and the iPad Air 2, and Android 8 or earlier;
  - Android without Google's services, such as Huawei's phones since 2019, and Android builds without Google's apps, where some password managers make passkeys and others do not;
  - the in-app browsers of social apps, whose web views often fail the ceremony;
  - every browser on an address that is neither HTTPS nor `localhost`: such a page has no secure context, and an IP address cannot be a relying party.
- **A passkey belongs to one host.** Another host in `BASE_URL` orphans every passkey, on the old address too, because the server verifies the ceremonies against `BASE_URL`. Today the password signs in meanwhile. A move to another instance carries no key over: the export takes the catalog out under a sign-in of the old address, and the import puts it into a new catalog with passkeys of its own ([ADR-0033](0033-one-image-with-sqlite.md)).
- **No instance holds an account to carry over,** so the change needs no data migration.
- **The alternatives weighed:**
  - **The passkey first and a password optional:** it keeps every cost of the password for the few who choose one, its hashes, its limit, its reset, and two ways to confirm each change.
  - **Signing in with Google or Apple:** a client of the provider on every instance, set up by whoever runs it, an address on each account, and a new external service that learns each sign-in, which for Apple also takes a paid developer account. A passkey that Google Password Manager or iCloud Keychain syncs gives the same "my Google account opens it", and neither provider learns of the instance.
  - **Recovery codes shown at the creation:** one more secret to keep, which people lose as they lose passwords ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)).
  - **A link by email:** a mail service and personal data ([ADR-0042](0042-a-passkey-resets-a-forgotten-password.md)).

## Decision

- **An account has a name and passkeys.** The name stays as ADR-0034 has it: 3 to 40 characters, unique on the instance whatever its case, and carried by its passkeys into the device's picker. An account has no password, no hash and no email address.
- **A catalog is created with its first passkey.** *Create a new catalog* asks for the name, and the sign-up password where the instance asks for one, then shows the device's prompt.
  - `POST /api/accounts/options` takes the name and the sign-up password, checks both as the creation does, and gives the options of `navigator.credentials.create()`, with a resident key and user verification required, under a challenge of its own purpose, `account_creation`. The challenge holds the name, the new account's ID as the user handle, and whether the sign-up password matched, so the creation asks for it once.
  - `POST /api/accounts` takes the challenge's response and the passkey's label. It verifies the response, then creates the account, its passkey and a sign-in of the device in one transaction, checks the rules of sign-up and the name again under the write lock, and sets the sign-in's cookie.
  - A name taken meanwhile is refused, and the passkey that the device made for it stays in the keychain, unused. Where the browser has the WebAuthn Signal API, the page tells the device that the passkey is unknown, so that the keychain drops it.
- **A passkey signs in,** through `POST /api/sign-ins/options` and `POST /api/sign-ins`, as today, or a device signs in from another one.
- **A device signs in from another device,** when it holds no passkey of the account: a computer that the phone cannot reach over Bluetooth, a device that makes no passkeys, or a browser on plain HTTP.
  - The start screen has *Sign in from another device*. `POST /api/device-links` makes a link that lives ten minutes: a code of eight characters of Crockford's base32, shown as two groups of four, and the kind of device, its browser and system as a few rules over the User-Agent name them, or *Unknown device*. The link's secret travels in an `HttpOnly` cookie of its own, `loot_device_link`, so no script and no body holds it. The screen shows the code and waits.
  - On a device that is signed in, Settings has *Sign in another device*: the code, then the kind of the device that asks, then the device's passkey prompt, which confirms the approval as it confirms every change below. `POST /api/device-links/approval` takes the code and the confirmation.
  - The waiting device asks every two seconds, `POST /api/device-links/current` with its cookie. Once the link is approved, the answer opens a sign-in of that device for 30 days, sets its cookie and expires the link's. A link opens one sign-in, and an expired link opens none.
  - A sign-in that a link opened may add one passkey within ten minutes without a further confirmation, because the approval confirmed it. So a new device keeps a key of its own.
  - Guessing a code takes a sign-in of the account already, and would only sign another device in to it, so nothing counts the codes.
- **A passkey confirms what outlives a sign-in,** where the password did: a passkey's adding and removal, the catalog's deletion and the approval of a device link. The request carries an assertion of a passkey of the account, made for a challenge of the purpose `confirmation`, which `POST /api/confirmations/options` gives to a signed-in request and which one confirmation spends. A request without it, or with a passkey of another account, gets 403.
  - A sign-in that the creation, a device link within its window or a recovery opened adds its passkey without another one.
  - **The last passkey stays:** its removal is refused with 409, so an account always has a key. The catalog's deletion is how an account ends.
  - **Settings marks a passkey that does not sync,** by the backup flag that its authenticator reports at each use, and asks an account whose passkeys all stay on one device for a second one.
- **Whoever runs the instance gives a recovery code,** where it set a password:
  - `python -m app.auth.recovery_code NAME`, in the container, prints a code of sixteen characters in four groups, which lives an hour and is stored as its SHA-256. A new code replaces the account's last one, and printing one ends no sign-in.
  - The start screen has *Use a recovery code*: the name and the code, then the device's prompt. `POST /api/recoveries/options` checks the code and gives the creation options under a challenge of the purpose `recovery`. `POST /api/recoveries` takes the response, adds the passkey, spends the code, ends every sign-in of the account and opens one of this device. An unknown name and a wrong code get the same 401. No guess finds 80 bits within the hour that a code lives, so nothing counts the tries.
  - The passkeys that were there stay. Settings lists them with their last use, so the person removes those of a lost device or of an old host.
  - The seed creates its account without a passkey and prints a recovery code for its first one. An account has a passkey or a recovery code that has not expired.
  - After a change of `BASE_URL`, each account needs a recovery code, or its catalog is exported before the change and imported into a new catalog after it.
- **Where no passkey can be made,** on plain HTTP beyond `localhost`, the start screen offers *Sign in from another device* alone and says that a catalog is created over HTTPS or on `localhost`. An instance on a local network is set up on the machine that runs it, at `http://localhost:8000`, and its other devices sign in from there.
- **The password leaves:** `accounts.password_hash`, `PUT /api/accounts/me/password`, `POST /api/sign-ins/password`, the two routes of a password's reset, the hashes of `passwords.py` with their pool of threads, `PasswordGuesses`, `SignInChecks` and the unknown name's hash, the password of `ConfirmedRequest`, the error `invalid_password` and the command `app.auth.reset_password`. On the frontend, `ChangePasswordForm`, `ResetPasswordForm`, `PasskeyOffer`, `usePasswordDialog` and the password fields go. `cryptography` stays a dependency only if another part of the app imports it.
- **The scripts sign in with a passkey of software:** the smoke checks with the software authenticator that the backend's tests use, and `npm run test:built` with Chromium's virtual authenticator.

## Consequences

- **Nothing to guess and nothing to phish.** A copy of the data directory holds the passkeys' public keys and no hash, and the instance has no guesses to limit. The weak points become people: an approval of a device link that a stranger shows, and a recovery code that reaches the wrong person.
- **A device link can be phished:** whoever persuades the person to type the code that their device shows gets a sign-in, and within ten minutes a passkey of their own, which outlives the sign-in. The approval shows the kind of device that asks, the code lives ten minutes and opens one sign-in, the screen says to type only a code from a device in front of the person, and Settings lists every passkey with the day it was added.
- **Whoever runs the instance is needed** only when every device that holds a passkey of the account is lost, or after `BASE_URL` changed. A forgotten password no longer happens, and on someone else's instance a person asks its owner for a code, as a person without a passkey asks for a password today.
- **Another host in `BASE_URL` signs nobody in** until a recovery code or an import. [running.md](../running.md) says to export the catalogs, or to have a code ready for each person, before the change.
- **A device that makes no passkeys** signs in only from another device, every 30 days, and changes no key, because it cannot confirm.
- **An instance reached only over plain HTTP,** such as a server at home without a browser of its own, needs HTTPS in front, as Tailscale Serve and Caddy give it in [install.md](../install.md), or a browser on its own `localhost` to create its first catalog.
- **A household that shares one account,** as [install.md](../install.md) suggests, signs each person's device in from a device that is signed in, and that device adds its passkey within the link's window.
- **A script signs in only through a passkey of software.** A key for agents and scripts of their own, such as a connector's, waits for an ADR of its own.
- **The start screen** has *Sign in with a passkey*, *Sign in from another device*, *Create a new catalog* and *Use a recovery code*. Settings has the name, the passkeys with their days and whether they sync, *Sign in another device*, *Sign out*, *Sign out everywhere* and the deletion. The help, the guides, the README, its pictures and the demo change with them, and the help's ingestion is a paid run.
- **The API changes.** It gains `POST /api/accounts/options`, `POST /api/confirmations/options`, `POST /api/device-links`, `POST /api/device-links/current`, `POST /api/device-links/approval`, `POST /api/recoveries/options` and `POST /api/recoveries`. The creation, the passkeys' routes and the deletion take new bodies, and the password's four routes go. `tests/test_accounts.py` lists the five new public routes, and `openapi.json` and the generated types follow.
- **The schema changes by a migration, and no data moves:** `accounts.password_hash` goes, the device links and the recovery codes get tables of their own, the challenges gain three purposes, a sign-in keeps how it was opened and until when it may add a passkey, and a passkey keeps its backup flag.
- **The security review** loses the password's findings and properties, O-10 among them, and gains the device link and the recovery code ([security-review.md](../security-review.md)).
- **No real device has run the ceremonies yet** ([backlog](../backlog.md#passkeys-on-real-devices)). With the passkey as the only key, a try of each ceremony on the author's devices comes before the release that ships this.
- **No new dependency and no new external service.**
