# ADR-0042: A passkey sets a new password in place of a forgotten one

**Status:** Superseded by [ADR-0043](0043-accounts-with-passkeys-alone.md) · 2026-12-12

ADR-0043 takes the password away, and with it this reset. Stage 10 builds it ([roadmap](../roadmap.md#stage-10-accounts-with-passkeys-alone)), and until then the code implements this ADR.

It revises [ADR-0034](0034-password-accounts-and-an-instance-key.md) on two points: the current password no longer confirms every change of what outlives a sign-in, and a forgotten password no longer needs whoever runs the instance.

## Context

- **A forgotten password needed a shell on the host.** `python -m app.auth.reset_password NAME` runs in the container. Under Compose on one's own machine that is one command. On a host in the cloud it takes the host's command line or dashboard, such as `railway ssh`, and on someone else's instance it takes that person.
- **The first person to lose a password was the author,** on a new instance on Railway, minutes after creating the catalog.
- **A passkey is already the stronger way in.** It requires user verification, a fingerprint, a face or the device's code, and lives in the device's keychain or the password manager, which syncs it. A person forgets a password more often than they lose every device that holds the passkey.
- **What else could reset a password:**
  - **A link by email:** an address on each account, a mail service, which is a new external service, its settings on every instance, and tokens with an expiry. Sending mail from a host in the cloud takes a domain's records, or the mail lands in spam. The people of an instance are its owner and people they know, who can ask that owner.
  - **Recovery codes,** shown once at the creation: one more secret to keep, which people lose as they lose the password.
  - **A passkey,** which most people of the app can have, with no new service and no new data.
- **Few catalogs have a passkey.** Settings adds one, and few people open it right after the creation.

## Decision

- **A passkey of the account confirms a new password.** The start screen has *Forgot your password?*: the new password, typed twice, then the device's passkey prompt. No name is asked for: the passkey names the account.
  - `POST /api/password-resets/options` gives the options of `navigator.credentials.get()`, with user verification required, as a sign-in's, under a challenge of its own purpose, `password_reset`, which no sign-in spends, and which no reset can take from a sign-in.
  - `POST /api/password-resets` takes the assertion and `newPassword`. It verifies the passkey as a sign-in does, its signature, its sign count and its user handle, and only then hashes the new password, so a request without a passkey costs no hash.
  - The reset stores the new hash, ends every sign-in of the account, opens one of this device with its cookie, as a sign-in does, and clears the name's count of wrong passwords. The passkeys stay.
  - A new password out of bounds is refused before the challenge is spent, so the same prompt can go again.
  - Both routes need no sign-in, and the client header, as the sign-in routes do.
- **A new catalog offers a passkey.** After *Create catalog*, where the browser can make passkeys, the start screen asks *Add a passkey?*, with a name from the kind of device that the person may change, and *Not now*. The password just typed confirms the addition, as Settings asks for it, and the catalog opens after either.
- **The command stays** for a person without a passkey, and for a browser that cannot use one, such as plain HTTP beyond `localhost`.
- **No email, no mail service, no new data:** the accounts keep their name and password hash.

## Consequences

- **A passkey opens everything.** Its holder can set a new password and then change what the password confirms: the passkeys and the catalog's deletion. Before, a passkey signed in, and only the password changed the keys. A passkey is guarded by the device's unlock and is the stronger credential, so the account is as safe as the weaker of the password and the devices that hold its passkeys.
- **A passkey shared through a password manager** that another person can open, such as a family's vault, lets that person set a new password too.
- **A reset ends every sign-in,** so a reset by someone else is seen at once on the person's devices, and the person's own passkey still signs in and sets a password again.
- **A forgotten password without a passkey** still needs whoever runs the instance, through the command, on each host as [docs/running.md](../running.md#a-forgotten-password) shows.
- **The start screen has a third form and the creation a second step.** The API gains two public routes, which `tests/test_accounts.py` lists among the routes without a sign-in.
- **No real device has run a reset yet,** as none has run the other ceremonies ([backlog](../backlog.md#passkeys-on-real-devices)). The tests run them on the backend's fake authenticator and on Chromium's virtual one.
