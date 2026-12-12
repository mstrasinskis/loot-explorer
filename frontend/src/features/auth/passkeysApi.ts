import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

type CodeSignInOptionsRequest = components['schemas']['CodeSignInOptionsRequest'];
type CodeSignInRequest = components['schemas']['CodeSignInRequest'];
type PasskeyList = components['schemas']['PasskeyList'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
type PasskeyResponse = components['schemas']['PasskeyResponse'];
type PasswordResetRequest = components['schemas']['PasswordResetRequest'];
type RegisterPasskeyRequest = components['schemas']['RegisterPasskeyRequest'];
type SignInOptions = components['schemas']['SignInOptions'];
type SignInRequest = components['schemas']['SignInRequest'];
type SignInResponse = components['schemas']['SignInResponse'];

/** The options of adding a passkey. The challenge lasts five minutes. */
export const readPasskeyOptions = (): Promise<PasskeyRegistrationOptions> =>
  apiRequest<PasskeyRegistrationOptions>('/api/passkeys/options', { method: 'POST' });

/**
 * Add the passkey that the creation made, confirmed by the catalog's password, or
 * `invalid_password`. A wrong password leaves the challenge unspent, so the same creation may go
 * again with the right one.
 */
export const registerPasskey = (body: RegisterPasskeyRequest): Promise<PasskeyResponse> =>
  apiRequest<PasskeyResponse>('/api/passkeys', { method: 'POST', json: body });

/** The account's passkeys, oldest first. */
export const usePasskeys = () =>
  useQuery({ queryKey: ['passkeys'], queryFn: () => apiRequest<PasskeyList>('/api/passkeys') });

/**
 * Remove a passkey, the last one included, confirmed by the catalog's password. The devices that
 * it signed in stay signed in until they sign out.
 */
export const deletePasskey = (id: string, password: string): Promise<void> =>
  apiRequest<void>(`/api/passkeys/${encodeURIComponent(id)}`, {
    method: 'DELETE',
    json: { password },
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
 * Sign in with the passkey that the code's options made: the code is spent, every other sign-in
 * of the catalog ends, and this device signs in, with the secret in the answer's cookie.
 */
export const signInWithCode = (body: CodeSignInRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/sign-ins/code', {
    method: 'POST',
    json: body,
    withoutSignIn: true,
  });

/** The options of a forgotten password's reset by any passkey of the site. */
export const readResetOptions = (): Promise<SignInOptions> =>
  apiRequest<SignInOptions>('/api/password-resets/options', {
    method: 'POST',
    withoutSignIn: true,
  });

/**
 * Set a new password in place of a forgotten one, confirmed by a passkey's assertion. Every other
 * sign-in of the catalog ends, and this device signs in, with the secret in the answer's cookie.
 */
export const resetPassword = (body: PasswordResetRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/password-resets', {
    method: 'POST',
    json: body,
    withoutSignIn: true,
  });
