import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

type CodeSignInOptionsRequest = components['schemas']['CodeSignInOptionsRequest'];
type CodeSignInRequest = components['schemas']['CodeSignInRequest'];
type OneTimeCodeResponse = components['schemas']['OneTimeCodeResponse'];
type PasskeyList = components['schemas']['PasskeyList'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
export type PasskeyResponse = components['schemas']['PasskeyResponse'];
type RegisterPasskeyRequest = components['schemas']['RegisterPasskeyRequest'];
type SignInOptions = components['schemas']['SignInOptions'];
type SignInRequest = components['schemas']['SignInRequest'];
type SignInResponse = components['schemas']['SignInResponse'];

/** The options of adding a passkey. The challenge lasts five minutes. */
export const readPasskeyOptions = (): Promise<PasskeyRegistrationOptions> =>
  apiRequest<PasskeyRegistrationOptions>('/api/passkeys/options', { method: 'POST' });

/**
 * Add the passkey that the creation made, confirmed by a passkey of the account in
 * `confirmation`, or `unconfirmed`. The confirmation is spent first, so a failure of the new
 * passkey needs another.
 */
export const registerPasskey = (body: RegisterPasskeyRequest): Promise<PasskeyResponse> =>
  apiRequest<PasskeyResponse>('/api/passkeys', { method: 'POST', json: body });

/** The account's passkeys, oldest first. */
export const usePasskeys = () =>
  useQuery({ queryKey: ['passkeys'], queryFn: () => apiRequest<PasskeyList>('/api/passkeys') });

/**
 * Remove a passkey, confirmed by a passkey of the account, the one removed included. The last one
 * stays, with `last_passkey`. The devices that it signed in stay signed in until they sign out.
 */
export const deletePasskey = (id: string, confirmation: Record<string, unknown>): Promise<void> =>
  apiRequest<void>(`/api/passkeys/${encodeURIComponent(id)}`, {
    method: 'DELETE',
    json: { confirmation },
  });

/**
 * The options of a confirmation by a passkey of the account, which allow its passkeys alone. One
 * confirmation spends the challenge, which lasts five minutes.
 */
export const readConfirmationOptions = (): Promise<SignInOptions> =>
  apiRequest<SignInOptions>('/api/confirmations/options', { method: 'POST' });

/**
 * A one-time code for a new device, confirmed by a passkey of the account, with the account's
 * name and the code's expiry, ten minutes on. It serves once and ends no sign-in.
 */
export const createDeviceCode = (
  confirmation: Record<string, unknown>,
): Promise<OneTimeCodeResponse> =>
  apiRequest<OneTimeCodeResponse>('/api/one-time-codes', {
    method: 'POST',
    json: { confirmation },
  });

/** The options of a sign-in by any passkey of the site. */
export const readSignInOptions = (): Promise<SignInOptions> =>
  apiRequest<SignInOptions>('/api/sign-ins/options', { method: 'POST', withoutSignIn: true });

/**
 * Open a sign-in of this device with a passkey's assertion, whose secret the answer's cookie
 * carries.
 */
export const signInWithPasskey = (body: SignInRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/sign-ins', { method: 'POST', json: body, withoutSignIn: true });

/**
 * The options of the passkey that this device makes as it signs in with the catalog's one-time
 * code, or `unauthorized` for a name or a code that is wrong, or a code that expired.
 */
export const readCodeSignInOptions = (
  body: CodeSignInOptionsRequest,
): Promise<PasskeyRegistrationOptions> =>
  apiRequest<PasskeyRegistrationOptions>('/api/sign-ins/code/options', {
    method: 'POST',
    json: body,
    withoutSignIn: true,
  });

/**
 * Sign in with the passkey that the code's options made: the code is spent, and this device signs
 * in, with the secret in the answer's cookie. A recovery code ends every other sign-in of the
 * catalog; a code from Settings ends none.
 */
export const signInWithCode = (body: CodeSignInRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/sign-ins/code', {
    method: 'POST',
    json: body,
    withoutSignIn: true,
  });
