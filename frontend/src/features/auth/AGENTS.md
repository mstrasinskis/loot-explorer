# AGENTS.md — frontend/src/features/auth

The code map of `src/features/auth/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `auth/`: who the person is to the app ([ADR-0034](../../../../docs/adr/0034-password-accounts-and-an-instance-key.md), [ADR-0030](../../../../docs/adr/0030-passkey-sign-in.md)): the stored sign-in, the start screen, the passkeys, the password's confirmation of a change, and the Account and Passkeys sections of Settings.
  - `authState.ts`: every change of the stored sign-in, `storeSignIn()` to store one and `closeCatalog()` to forget it. Closing and a rejected sign-in clear the query cache and the pictures on the device.
    - It sends no request, because `src/api/client.ts` imports it. So `signOut()` in `accountApi.ts` ends the sign-in on the server first, as far as it can, and then calls `closeCatalog()`.
    - `useAuthState` holds whether the server rejected the stored sign-in, in memory only, because `useUserStore` persists all its state.
    - `rejectSignIn()` ignores a 401 to a secret that is no longer the stored one, so a request sent before a sign-out or a new sign-in rejects nothing stored since.
  - `AccountGate.tsx` renders `StartScreen.tsx` instead of the routes while no sign-in is stored, or after the server rejected it. The start screen signs in with the password, `POST /api/sign-ins/password`, or with a passkey, `POST /api/sign-ins/options` then `POST /api/sign-ins`. `NewCatalogForm` creates a catalog with `POST /api/accounts`. These requests go without a sign-in, and `storeSignIn()` stores the secret of the answer. The name is sent trimmed, and every password as typed. The form asks for the server's sign-up password only after `invalid_signup_password`.
  - `passwords.ts`: the API's bounds of a name and a password, checked before anything is sent, and `confirmedChangeMessage()`, the text of a failed change that the password confirms.
  - `usePasswordDialog.tsx`: `confirmWithPassword()`, which asks for the current password and runs the change with it. The dialog stays open with the failure's text until the change succeeds or the person cancels. A failure that `failureMessage` words as null, such as a dismissed passkey prompt, closes it without a word. *Delete catalog*, *Add a passkey* and a passkey's *Remove* use it; *Change password* asks in its own form.
  - `webauthn.ts`: WebAuthn by hand, without a library and without `PublicKeyCredential.parseCreationOptionsFromJSON()` and `toJSON()`, which not every browser has. No extension is asked for or sent. `isCeremonyCancelled()` tells a prompt that the person dismissed or let time out, which the screens leave unsaid.
  - `passkeysApi.ts`: the requests of the passkeys and of the sign-in with a passkey.
  - `SettingsAccountSection.tsx`, with `ChangePasswordForm`, and `SettingsPasskeysSection.tsx`: the Account and Passkeys sections of Settings, over `/api/accounts/me`, `DELETE /api/sign-ins` and `/api/passkeys`.
    - Adding a passkey asks for the password before the browser's prompt. A wrong password keeps the passkey that the creation made, and the next try sends it again, because the server checks the password before it spends the challenge. Any other failure drops it.
