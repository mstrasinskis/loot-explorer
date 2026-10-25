import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

type ConfirmationOptions = components['schemas']['ConfirmationOptions'];
type ConfirmedRequest = components['schemas']['ConfirmedRequest'];
type PasskeyList = components['schemas']['PasskeyList'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
type PasskeyResponse = components['schemas']['PasskeyResponse'];
type RegisterPasskeyRequest = components['schemas']['RegisterPasskeyRequest'];
type SignInOptions = components['schemas']['SignInOptions'];
type SignInRequest = components['schemas']['SignInRequest'];
type SignInResponse = components['schemas']['SignInResponse'];

/** A passkey's assertion that confirms a change of the catalog's keys, from a passkey's sign-in. */
export type Confirmation = NonNullable<ConfirmedRequest['confirmation']>;

/** The body of a change of the keys: none without a confirmation, as from the token. */
export const confirmedBody = (confirmation?: Confirmation): ConfirmedRequest | undefined =>
  confirmation === undefined ? undefined : { confirmation };

/**
 * The options of confirming a change of the keys with a passkey of the catalog, with no PRF. The
 * challenge lasts five minutes. A catalog without a passkey answers `invalid_request`.
 */
export const readConfirmationOptions = (): Promise<ConfirmationOptions> =>
  apiRequest<ConfirmationOptions>('/api/passkeys/confirmations/options', { method: 'POST' });

/**
 * The options of adding a passkey: the creation's, then those of the `get()` with the new passkey
 * that follows it, and the PRF salt of both. The challenges last five minutes.
 */
export const readPasskeyOptions = (): Promise<PasskeyRegistrationOptions> =>
  apiRequest<PasskeyRegistrationOptions>('/api/passkeys/options', { method: 'POST' });

/**
 * Add the passkey that the creation made, with the assertion and the PRF output of its `get()`,
 * and the confirmation that a passkey's sign-in needs.
 */
export const registerPasskey = (body: RegisterPasskeyRequest): Promise<PasskeyResponse> =>
  apiRequest<PasskeyResponse>('/api/passkeys', { method: 'POST', json: body });

/** The account's passkeys, oldest first. */
export const usePasskeys = () =>
  useQuery({ queryKey: ['passkeys'], queryFn: () => apiRequest<PasskeyList>('/api/passkeys') });

/**
 * Remove a passkey, with the confirmation that a passkey's sign-in needs. The devices that it
 * signed in stay signed in until they sign out.
 */
export const deletePasskey = (id: string, confirmation?: Confirmation): Promise<void> =>
  apiRequest<void>(`/api/passkeys/${encodeURIComponent(id)}`, {
    method: 'DELETE',
    json: confirmedBody(confirmation),
  });

/** The options of a sign-in by any passkey of the site. It needs no token. */
export const readSignInOptions = (): Promise<SignInOptions> =>
  apiRequest<SignInOptions>('/api/sign-ins/options', { method: 'POST', token: null });

/**
 * Open a sign-in of this device with a passkey's assertion and PRF output. Only this response
 * holds the sign-in's secret. It needs no token, so a 401 leaves the stored one alone.
 */
export const signInWithPasskey = (body: SignInRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/sign-ins', { method: 'POST', json: body, token: null });

/** End the sign-in that the stored secret is. A stored token ends nothing. */
export const endCurrentSignIn = (): Promise<void> =>
  apiRequest<void>('/api/sign-ins/current', { method: 'DELETE' });

/** End every sign-in of the account. The token and the passkeys stay. */
export const endAllSignIns = (): Promise<void> =>
  apiRequest<void>('/api/sign-ins', { method: 'DELETE' });
