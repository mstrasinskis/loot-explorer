import type { Page } from '@playwright/test';

/**
 * A software authenticator in place of `navigator.credentials`, for WebKit, which has no virtual
 * authenticator: ES256 passkeys with "none" attestation, user verification, and the backup flags
 * unless `backedUp` is false. It keeps its keys in localStorage, under `software-passkeys`, so
 * they outlive a page load, and signs with the newest one that the request allows. Where the
 * browser has no WebAuthn, as WebKit on Linux, it defines what the app looks for.
 *
 * It runs in the page, so it is self-contained.
 */
const softwareAuthenticator = (backedUp: boolean) => {
  type StoredKey = { id: string; jwk: JsonWebKey; userHandle: string; rpId: string; count: number };
  const STORAGE_KEY = 'software-passkeys';
  const encoder = new TextEncoder();
  const toBase64Url = (bytes: Uint8Array): string =>
    btoa(String.fromCharCode(...bytes))
      .replace(/\+/g, '-')
      .replace(/\//g, '_')
      .replace(/=+$/, '');
  const fromBase64Url = (text: string): Uint8Array =>
    Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/')), (char) => char.charCodeAt(0));
  const bytesOf = (data: BufferSource): Uint8Array =>
    ArrayBuffer.isView(data)
      ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
      : new Uint8Array(data);
  const join = (...parts: Uint8Array[]): Uint8Array => {
    const out = new Uint8Array(parts.reduce((length, part) => length + part.length, 0));
    let offset = 0;
    for (const part of parts) {
      out.set(part, offset);
      offset += part.length;
    }
    return out;
  };
  const head = (major: number, length: number): Uint8Array =>
    length < 24
      ? Uint8Array.of((major << 5) | length)
      : length < 256
        ? Uint8Array.of((major << 5) | 24, length)
        : Uint8Array.of((major << 5) | 25, length >> 8, length & 255);
  type Cbor = number | string | Uint8Array | Map<number | string, Cbor>;
  const cbor = (value: Cbor): Uint8Array => {
    if (typeof value === 'number') return value >= 0 ? head(0, value) : head(1, -1 - value);
    if (typeof value === 'string') {
      const text = encoder.encode(value);
      return join(head(3, text.length), text);
    }
    if (value instanceof Uint8Array) return join(head(2, value.length), value);
    const parts = [head(5, value.size)];
    for (const [key, item] of value) parts.push(cbor(key), cbor(item));
    return join(...parts);
  };
  const sha256 = async (data: Uint8Array) =>
    new Uint8Array(await crypto.subtle.digest('SHA-256', data));
  const derInteger = (bytes: Uint8Array): Uint8Array => {
    let start = 0;
    while (start < bytes.length - 1 && bytes[start] === 0) start += 1;
    let value = bytes.slice(start);
    if (value[0] & 0x80) value = join(Uint8Array.of(0), value);
    return join(Uint8Array.of(2, value.length), value);
  };
  const readKeys = (): StoredKey[] => JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]');
  const writeKeys = (keys: StoredKey[]) => localStorage.setItem(STORAGE_KEY, JSON.stringify(keys));
  // User present, user verified, and backup eligible and backed up when the passkey syncs
  const flags = 0x01 | 0x04 | (backedUp ? 0x08 | 0x10 : 0);
  const clientData = (type: string, challenge: BufferSource) =>
    encoder.encode(
      JSON.stringify({
        type,
        challenge: toBase64Url(bytesOf(challenge)),
        origin: location.origin,
        crossOrigin: false,
      }),
    );

  const create = async ({ publicKey }: CredentialCreationOptions) => {
    if (publicKey === undefined) throw new DOMException('No options', 'NotSupportedError');
    const rpId = publicKey.rp.id ?? location.hostname;
    const keys = readKeys();
    const excluded = (publicKey.excludeCredentials ?? []).map((entry) =>
      toBase64Url(bytesOf(entry.id)),
    );
    if (keys.some((key) => key.rpId === rpId && excluded.includes(key.id))) {
      throw new DOMException('The authenticator holds an excluded passkey', 'InvalidStateError');
    }
    const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, [
      'sign',
    ]);
    const publicJwk = await crypto.subtle.exportKey('jwk', pair.publicKey);
    const coseKey = cbor(
      new Map<number, Cbor>([
        [1, 2],
        [3, -7],
        [-1, 1],
        [-2, fromBase64Url(publicJwk.x ?? '')],
        [-3, fromBase64Url(publicJwk.y ?? '')],
      ]),
    );
    const id = crypto.getRandomValues(new Uint8Array(16));
    const authData = join(
      await sha256(encoder.encode(rpId)),
      Uint8Array.of(flags | 0x40, 0, 0, 0, 0),
      new Uint8Array(16),
      Uint8Array.of(0, id.length),
      id,
      coseKey,
    );
    const attestation = cbor(
      new Map<string, Cbor>([
        ['fmt', 'none'],
        ['attStmt', new Map()],
        ['authData', authData],
      ]),
    );
    keys.push({
      id: toBase64Url(id),
      jwk: await crypto.subtle.exportKey('jwk', pair.privateKey),
      userHandle: toBase64Url(bytesOf(publicKey.user.id)),
      rpId,
      count: 0,
    });
    writeKeys(keys);
    return {
      id: toBase64Url(id),
      rawId: id.buffer,
      type: 'public-key',
      authenticatorAttachment: 'platform',
      response: {
        clientDataJSON: clientData('webauthn.create', publicKey.challenge).buffer,
        attestationObject: attestation.buffer,
        getTransports: () => ['internal', 'hybrid'],
      },
    };
  };

  const get = async ({ publicKey }: CredentialRequestOptions) => {
    if (publicKey === undefined) throw new DOMException('No options', 'NotSupportedError');
    const rpId = publicKey.rpId ?? location.hostname;
    const allowed = (publicKey.allowCredentials ?? []).map((entry) =>
      toBase64Url(bytesOf(entry.id)),
    );
    const keys = readKeys();
    const entry = keys
      .filter((key) => key.rpId === rpId && (allowed.length === 0 || allowed.includes(key.id)))
      .at(-1);
    if (entry === undefined) throw new DOMException('No passkey', 'NotAllowedError');
    entry.count += 1;
    writeKeys(keys);
    const authData = join(
      await sha256(encoder.encode(rpId)),
      Uint8Array.of(flags, 0, 0, 0, entry.count),
    );
    const data = clientData('webauthn.get', publicKey.challenge);
    const key = await crypto.subtle.importKey(
      'jwk',
      entry.jwk,
      { name: 'ECDSA', namedCurve: 'P-256' },
      false,
      ['sign'],
    );
    const raw = new Uint8Array(
      await crypto.subtle.sign(
        { name: 'ECDSA', hash: 'SHA-256' },
        key,
        join(authData, await sha256(data)),
      ),
    );
    const der = join(derInteger(raw.slice(0, 32)), derInteger(raw.slice(32)));
    return {
      id: entry.id,
      rawId: fromBase64Url(entry.id).buffer,
      type: 'public-key',
      authenticatorAttachment: 'platform',
      response: {
        clientDataJSON: data.buffer,
        authenticatorData: authData.buffer,
        signature: join(Uint8Array.of(0x30, der.length), der).buffer,
        userHandle: fromBase64Url(entry.userHandle).buffer,
      },
    };
  };

  if (typeof window.PublicKeyCredential === 'undefined') {
    Object.defineProperty(window, 'PublicKeyCredential', { value: class {}, configurable: true });
  }
  Object.defineProperty(navigator, 'credentials', {
    value: { create, get },
    configurable: true,
  });
};

/**
 * Give every page load of `page` the software authenticator, whose passkeys sync unless
 * `backedUp` is false.
 */
export const installSoftwarePasskeys = async (page: Page, backedUp = true): Promise<void> => {
  await page.addInitScript(softwareAuthenticator, backedUp);
};

/** The passkeys that the software authenticator holds, newest last, by their IDs. */
export const softwarePasskeyIds = (page: Page): Promise<string[]> =>
  page.evaluate(() =>
    (JSON.parse(localStorage.getItem('software-passkeys') ?? '[]') as { id: string }[]).map(
      (key) => key.id,
    ),
  );
