/**
 * WebAuthn in the browser, by hand: the options that the API sends as JSON become the buffers
 * that `navigator.credentials` takes, and its credentials become the JSON that the API reads, with
 * every byte string in base64url. `PublicKeyCredential.parseCreationOptionsFromJSON()` and
 * `toJSON()` would do it, but not every browser has them.
 */

type WebAuthnJson = Record<string, unknown>;

type DescriptorJson = {
  id: string;
  type: PublicKeyCredentialType;
  transports?: AuthenticatorTransport[];
};

// What the API's options hold, as py_webauthn writes them.
type CreationOptionsJson = {
  rp: PublicKeyCredentialRpEntity;
  user: { id: string; name: string; displayName: string };
  challenge: string;
  pubKeyCredParams: PublicKeyCredentialParameters[];
  timeout?: number;
  excludeCredentials?: DescriptorJson[];
  authenticatorSelection?: AuthenticatorSelectionCriteria;
  attestation?: AttestationConveyancePreference;
};

type RequestOptionsJson = {
  challenge: string;
  timeout?: number;
  rpId?: string;
  allowCredentials?: DescriptorJson[];
  userVerification?: UserVerificationRequirement;
};

const fromBase64Url = (value: string): ArrayBuffer => {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/');
  const binary = atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, '='));
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes.buffer;
};

const toBase64Url = (data: BufferSource): string => {
  const bytes = ArrayBuffer.isView(data)
    ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength)
    : new Uint8Array(data);
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
};

const toDescriptor = ({ id, type, transports }: DescriptorJson): PublicKeyCredentialDescriptor => ({
  id: fromBase64Url(id),
  type,
  transports,
});

/**
 * Whether this browser can make and use passkeys. An insecure context, such as plain HTTP on the
 * local network, has no `navigator.credentials`.
 */
export const isPasskeySupported = (): boolean =>
  typeof window.PublicKeyCredential !== 'undefined' &&
  typeof navigator.credentials?.create === 'function' &&
  typeof navigator.credentials?.get === 'function';

/**
 * Whether the page has the secure context that passkeys need: HTTPS, or `localhost`. Plain HTTP
 * on another address has none, so the app offers no way in there.
 */
export const isSecureContext = (): boolean => window.isSecureContext;

type SignalingCredential = {
  signalUnknownCredential?: (options: { rpId: string; credentialId: string }) => Promise<void>;
};

/**
 * Tell the device's password manager that the server does not know the passkey `credentialId`,
 * so that it drops it, where the browser has the WebAuthn Signal API. Others keep it, unused.
 */
export const forgetPasskey = async (rpId: string, credentialId: string): Promise<void> => {
  const signal = (window.PublicKeyCredential as SignalingCredential | undefined)
    ?.signalUnknownCredential;
  if (signal === undefined) return;
  await signal.call(window.PublicKeyCredential, { rpId, credentialId }).catch(() => undefined);
};

/**
 * Whether the browser's passkey prompt ended without a passkey because the person dismissed it or
 * let it time out, which leaves the screen as it was, with nothing to say.
 */
export const isCeremonyCancelled = (error: unknown): boolean =>
  error instanceof DOMException &&
  (error.name === 'NotAllowedError' || error.name === 'AbortError');

/** Whether the browser refused the ceremony with the error `name`, such as `NotSupportedError`. */
export const isCeremonyRefusal = (error: unknown, name: string): boolean =>
  error instanceof DOMException && error.name === name;

/** Make a passkey from the creation's options, and return its credential as `POST /api/passkeys` reads it. */
export const createPasskey = async (creation: WebAuthnJson): Promise<WebAuthnJson> => {
  const options = creation as CreationOptionsJson;
  const credential = (await navigator.credentials.create({
    publicKey: {
      rp: options.rp,
      user: { ...options.user, id: fromBase64Url(options.user.id) },
      challenge: fromBase64Url(options.challenge),
      pubKeyCredParams: options.pubKeyCredParams,
      timeout: options.timeout,
      excludeCredentials: options.excludeCredentials?.map(toDescriptor),
      authenticatorSelection: options.authenticatorSelection,
      attestation: options.attestation,
    },
  })) as PublicKeyCredential | null;
  if (credential === null) throw new Error('The browser made no passkey.');
  const response = credential.response as AuthenticatorAttestationResponse;
  return {
    id: credential.id,
    rawId: toBase64Url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: toBase64Url(response.clientDataJSON),
      attestationObject: toBase64Url(response.attestationObject),
      transports: response.getTransports?.() ?? [],
    },
    // The server reads none of them.
    clientExtensionResults: {},
    authenticatorAttachment: credential.authenticatorAttachment,
  };
};

/**
 * Sign the request's challenge with a passkey, one of the request's or else any passkey of the
 * site, which the browser lists, and return its credential as `POST /api/sign-ins` reads it.
 */
export const getAssertion = async (request: WebAuthnJson): Promise<WebAuthnJson> => {
  const options = request as RequestOptionsJson;
  const credential = (await navigator.credentials.get({
    publicKey: {
      challenge: fromBase64Url(options.challenge),
      timeout: options.timeout,
      rpId: options.rpId,
      allowCredentials: options.allowCredentials?.map(toDescriptor),
      userVerification: options.userVerification,
    },
  })) as PublicKeyCredential | null;
  if (credential === null) throw new Error('The browser gave no passkey.');
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    id: credential.id,
    rawId: toBase64Url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: toBase64Url(response.clientDataJSON),
      authenticatorData: toBase64Url(response.authenticatorData),
      signature: toBase64Url(response.signature),
      ...(response.userHandle === null ? {} : { userHandle: toBase64Url(response.userHandle) }),
    },
    clientExtensionResults: {},
    authenticatorAttachment: credential.authenticatorAttachment,
  };
};
