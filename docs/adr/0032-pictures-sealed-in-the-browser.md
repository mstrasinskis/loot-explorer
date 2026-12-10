# ADR-0032: The pictures are sealed in the browser, with a key the server never gets

**Status:** Proposed · 2026-11-20

Nothing implements this ADR. Accepted, it would revise what seals the pictures in [ADR-0028](0028-encryption-at-rest.md), what the device keeps in [ADR-0029](0029-pictures-on-the-device.md), what a passkey sends in [ADR-0030](0030-passkey-sign-in.md), and the token of [ADR-0006](0006-token-accounts.md) and [ADR-0031](0031-passkeys-first.md).

Open before it is accepted:

- **The token:** a secret that only the browser holds, whose Bearer is derived from it, as below; or the Bearer it is today, with a second part that stays on the device.
- **The key on the device:** non-extractable, as below, which costs a PRF output at each confirmation that adds a key; or extractable, which costs nothing.
- **The thumbnail of a Before you buy thing:** sealed by the picture key, as below; or left under the account key.

## Context

- **The server can open every stored picture of an account during any request of it.** The account key seals the photos and the thumbnails ([ADR-0028](0028-encryption-at-rest.md)), and each request brings a credential that unwraps it. A breach of the database, a backup or the bucket reads no picture. A compromised server or deploy reads every picture of each account that sends it a request, not only the pictures in that request.
- **The pictures are the content that the server does not need.** No tool of the three agents, no search and no prompt reads a stored picture. The server opens one only to answer the browser: `GET /api/items/{id}/photo`, `GET /api/items/{id}/thumbnail`, and the thumbnail in the response of a Before you buy session.
- **The server needs an image in two places, and neither is the store:**
  - **The privacy check and the two recognitions** send the photo to a model ([ADR-0026](0026-photo-privacy-check.md)), in requests of their own, which store nothing.
  - **The upload** decodes the photo with Pillow, for the thumbnail and for the checks of its type and its pixels.
- **Every secret that derives a key reaches the server.** The token is the Bearer of every request. A passkey's PRF bytes travel in the body of three requests ([ADR-0030](0030-passkey-sign-in.md)). The server makes a sign-in's secret itself. A key that the server must not have needs a secret that the server never receives, and no credential has one.
- **The device keeps the pictures unsealed** in Cache Storage while the catalog is open ([ADR-0029](0029-pictures-on-the-device.md)), which the [backlog](../backlog.md#the-pictures-opened-in-the-browser) names.
- **The seal is WebCrypto's already:** a version byte, a 96-bit nonce and the AES-256-GCM ciphertext with its tag, and `tests/test_auth_keys.py` opens values that WebCrypto sealed. The frontend calls WebCrypto nowhere.
- **The alternatives weighed:**
  - **Everything end to end:** the reasons of [ADR-0028](0028-encryption-at-rest.md) stand. The agents' tools and the searches would move to the browser, and the models would still get the plaintext, through the server or with a key of the person's own ([backlog](../backlog.md#user-funded-ai-through-openrouter-byok)).
  - **The pictures opened in the browser with the account key,** as the backlog's entry has it: the device would hold no image, and the server could still open every one.
  - **The server sealing each picture to a public key of the account,** whose private key only the browser holds: the upload and the thumbnail would stay as they are. It needs a hybrid scheme written by hand on both sides, for a property that the seal the app has gives once the browser holds the key.
  - **A passphrase for the pictures:** one more thing to save, against [ADR-0031](0031-passkeys-first.md), with a slow derivation for its low entropy.

## Decision

- **The picture key** is 256 random bits, made in the browser with the catalog. It seals an item's photo and thumbnail, and the thumbnail of a Before you buy thing. The server stores it only wrapped, and receives nothing that unwraps it.
- **Each credential's secret splits in the browser** into two halves, each HKDF-SHA256 of the secret with an info of its own and no salt, because the browser derives them before it knows the account:
  - **The server secret** takes the place of what the server gets today. The server derives its key from it and unwraps the account key, as before.
  - **The picture-wrapping key** never leaves the browser. It seals the picture key, with the kind of credential as the associated data, and the server keeps that wrapping beside the credential: `accounts.wrapped_picture_key` for the token, and `passkeys.wrapped_picture_key` for each passkey.
  - **The infos** are `minifull token server secret v1`, `minifull token picture key v1`, `minifull passkey server secret v1` and `minifull passkey picture key v1`.
- **The token is made in the browser,** `loot_` and 128 random bits, and the person sees and saves it as before. The Bearer is its server secret, in the token's format, so the secret scan of `AGENTS.md` and `RedactTokens` find it. The server never sees the token itself: `POST /api/accounts` and `POST /api/accounts/me/token` take the server secret with the wrapping, and return no token.
- **A passkey sends the server half of its PRF bytes** where it sent the bytes: creating a catalog, adding a passkey and signing in. The server treats the half as it treated the bytes.
- **A sign-in has no half.** The device unwraps the picture key once, from the wrapping that the response of `POST /api/sign-ins` carries, or `GET /api/accounts/me` for the token, and keeps it until the catalog closes there, as a non-extractable `CryptoKey` in IndexedDB.
- **Adding a key wraps the picture key again, in the browser.** For a new passkey or a new token, the browser opens the picture key from the credential in hand, the token on the device or the PRF output of the confirming passkey, and seals it under the new credential's picture-wrapping key. The confirmation of [ADR-0031](0031-passkeys-first.md) therefore asks for the PRF where the change adds a key. The request carries the new wrapping, and the server refuses one without it, so that no credential opens a catalog without its pictures.
- **A sealed picture** has the format of [ADR-0028](0028-encryption-at-rest.md), under the picture key. Its associated data name the kind of picture, the item and the version. The browser makes the version, 128 random bits, with each upload: it is the random part of the photo's name in the store, and stays the `photoVersion` of [ADR-0029](0029-pictures-on-the-device.md). A Before you buy thumbnail has its kind and a version alone, which its session stores.
- **The upload:** the browser resizes the photo as it does today, makes the thumbnail of 256 pixels with `resizeImage()`, seals both, and sends them to `PUT /api/items/{id}/photo` with the version and the type. The server stores them as they are, the photo in the store and the thumbnail in `items.thumbnail`, and checks only their sizes and the form of the version.
- **The download:** the two picture routes answer the sealed bytes, and the browser opens them. Cache Storage keeps them sealed, as they came.
- **The checks and the recognitions do not change.** `POST /api/photos/check`, `POST /api/recognize` and `POST /api/before-you-buy/recognize` take the photo in the clear, send it to the model and store nothing.
- **The account key seals everything else,** and the server opens it for each request, as [ADR-0028](0028-encryption-at-rest.md) has it.
- **Closing the catalog on a device** deletes the picture key there, then the pictures.
- **The commands that hold a token,** the seed, the backfill and the smoke checks, derive its halves as the browser does, through one helper in `app/auth/`. The seed makes a picture key and seals its photos with it.
- **No data is migrated.** The server cannot open the pictures to seal them again under a key it must not have. A database that exists is recreated, with its photos, as [ADR-0028](0028-encryption-at-rest.md) recreated it.

## Consequences

- **A compromised server or deploy reads no stored picture.** It still reads the photos that pass through it to a model while it is compromised, and the text of every catalog that sends it a request.
- **What it does not protect against:**
  - **A compromised site.** The static site serves the app's JavaScript, and a changed script reads the keys on the device. The site and the API are two services on Render, under one operator.
  - **The providers** get each photo at its check and its recognition, as before.
  - **A leaked token or passkey** opens the pictures with the rest, and so does a leaked sign-in together with the device's key.
  - **Whoever has the device's browser profile** has the sealed pictures and the key beside them.
- **The server validates no stored picture.** The checks of the type, the pixels and whether the image decodes go, and the sizes stay. A picture that does not open or decode shows as a missing one, on its owner's devices alone. Pillow no longer reads a stored photo.
- **`PUT /api/items/{id}/photo` can never run the privacy check.** The check stays on the app's paths, as [ADR-0026](0026-photo-privacy-check.md) has it, and enforcing it at the upload is no longer an option.
- **The server can do nothing with a stored picture later.** A thumbnail of another size, or recognizing one item again ([backlog](../backlog.md#recognize-one-item-again)), needs a browser that opens the photo and sends it.
- **The token is no longer what a request carries.** A token pasted as the Bearer gets 401: a script or `curl` derives the server secret first.
- **A lost wrapping loses the pictures for its credential,** while the catalog's text still opens with it. Another key of the catalog still opens them. With every wrapping lost, the pictures are lost and the items stay.
- **The API changes,** as it did not for [ADR-0028](0028-encryption-at-rest.md): the body of the upload, the type of the two picture routes' answers, the creation with a token and the token's making, the wrappings in the answers about the account, the passkeys and the sign-ins, and the PRF at a confirmation. `openapi.json` and the generated types follow.
- **The frontend gets its first cryptography and its first browser database:** WebCrypto for HKDF and AES-GCM, and IndexedDB for one key. WebCrypto needs a secure context. Over plain HTTP on the local network, where the app only loses the pictures' store today, it would open no picture; `npm run dev-https` gives a phone a secure context.
- **Each picture shown costs a decryption,** of a thumbnail in a grid of hundreds too. Nothing has measured it.
- **The tests:** the fake authenticator and the helpers derive the halves, and a Playwright spec that shows a picture needs a sealed fixture and a key on the device.
- **The backlog's entry** [The pictures opened in the browser](../backlog.md#the-pictures-opened-in-the-browser) is met for the device. Its other half, the pictures fetched from the bucket past Render, stays open, and gets simpler: the server no longer opens what it passes on.
- **No new dependency and no new external service.**
