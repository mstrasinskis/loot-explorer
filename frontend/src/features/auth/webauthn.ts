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

// The salt of the PRF extension, whose output seals the account key for the passkey.
const prfExtension = (prfSalt: string): AuthenticationExtensionsClientInputs => ({
  prf: { eval: { first: fromBase64Url(prfSalt) } },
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
 * Whether the browser's passkey prompt ended without a passkey because the person dismissed it or
 * let it time out, which leaves the screen as it was, with nothing to say.
 */
export const isCeremonyCancelled = (error: unknown): boolean =>
  error instanceof DOMException &&
  (error.name === 'NotAllowedError' || error.name === 'AbortError');

/** Whether the browser refused the ceremony with the error `name`, such as `NotSupportedError`. */
export const isCeremonyRefusal = (error: unknown, name: string): boolean =>
  error instanceof DOMException && error.name === name;

type NewPasskey = {
  /** The creation's credential, as `POST /api/passkeys` reads it. */
  registration: WebAuthnJson;
  /** The new passkey's ID, base64url, for the `get()` with it alone. */
  credentialId: string;
};

/** Make a passkey from the creation's options, asking for the PRF extension. */
export const createPasskey = async (
  creation: WebAuthnJson,
  prfSalt: string,
): Promise<NewPasskey> => {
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
      extensions: prfExtension(prfSalt),
    },
  })) as PublicKeyCredential | null;
  if (credential === null) throw new Error('The browser made no passkey.');
  const response = credential.response as AuthenticatorAttestationResponse;
  const credentialId = toBase64Url(credential.rawId);
  return {
    registration: {
      id: credential.id,
      rawId: credentialId,
      type: credential.type,
      response: {
        clientDataJSON: toBase64Url(response.clientDataJSON),
        attestationObject: toBase64Url(response.attestationObject),
        transports: response.getTransports?.() ?? [],
      },
      // The server reads none of them, and a PRF output among them would travel where nothing
      // expects it.
      clientExtensionResults: {},
      authenticatorAttachment: credential.authenticatorAttachment,
    },
    credentialId,
  };
};

type PasskeyAssertion = {
  /**
   * The credential of the `get()`, as `POST /api/passkeys` and `POST /api/sign-ins` read it, and a
   * confirmation of a change of the keys.
   */
  assertion: WebAuthnJson;
  /** The PRF output, base64url, or null when the browser gave none or none was asked for. */
  prf: string | null;
};

/**
 * Sign the request's challenge with a passkey, asking for the PRF output of `prfSalt` when it is
 * given: one of `allowCredentialIds` when given, or else one of the request's, or any passkey of
 * the site, which the browser lists.
 */
export const getAssertion = async (
  request: WebAuthnJson,
  prfSalt?: string,
  allowCredentialIds?: string[],
): Promise<PasskeyAssertion> => {
  const options = request as RequestOptionsJson;
  const allowCredentials = allowCredentialIds
    ? allowCredentialIds.map((id) => toDescriptor({ id, type: 'public-key' }))
    : options.allowCredentials?.map(toDescriptor);
  const credential = (await navigator.credentials.get({
    publicKey: {
      challenge: fromBase64Url(options.challenge),
      timeout: options.timeout,
      rpId: options.rpId,
      allowCredentials,
      userVerification: options.userVerification,
      extensions: prfSalt === undefined ? undefined : prfExtension(prfSalt),
    },
  })) as PublicKeyCredential | null;
  if (credential === null) throw new Error('The browser gave no passkey.');
  const response = credential.response as AuthenticatorAssertionResponse;
  const prf = credential.getClientExtensionResults().prf?.results?.first;
  return {
    assertion: {
      id: credential.id,
      rawId: toBase64Url(credential.rawId),
      type: credential.type,
      response: {
        clientDataJSON: toBase64Url(response.clientDataJSON),
        authenticatorData: toBase64Url(response.authenticatorData),
        signature: toBase64Url(response.signature),
        ...(response.userHandle === null ? {} : { userHandle: toBase64Url(response.userHandle) }),
      },
      // The PRF output travels apart, as `prf`.
      clientExtensionResults: {},
      authenticatorAttachment: credential.authenticatorAttachment,
    },
    prf: prf === undefined ? null : toBase64Url(prf),
  };
};
