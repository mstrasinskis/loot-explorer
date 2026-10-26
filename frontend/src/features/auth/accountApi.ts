import { useQuery } from '@tanstack/react-query';
import { closeCatalog } from './authState';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';
import { useUserStore } from '../../store';
import { type Confirmation, confirmedBody, endCurrentSignIn } from './passkeysApi';

export type AccountResponse = components['schemas']['AccountResponse'];
export type CreateAccountResponse = components['schemas']['CreateAccountResponse'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type CreateAccountWithPasskeyRequest = components['schemas']['CreateAccountWithPasskeyRequest'];
type CreateAccountWithPasskeyResponse = components['schemas']['CreateAccountWithPasskeyResponse'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
type TokenResponse = components['schemas']['TokenResponse'];

// The backend's format, from app/auth/tokens.py.
const TOKEN_PATTERN = /^loot_[0-9a-f]{32}$/;

export const isWellFormedToken = (value: string): boolean => TOKEN_PATTERN.test(value);

const signupBody = (signupPassword?: string): CreateAccountRequest | undefined =>
  signupPassword === undefined ? undefined : { signupPassword };

/**
 * Create a catalog. Only this response holds the new account's token. A server with a sign-up
 * password answers `invalid_signup_password` unless `signupPassword` is that password.
 */
export const createAccount = (signupPassword?: string): Promise<CreateAccountResponse> =>
  apiRequest<CreateAccountResponse>('/api/accounts', {
    method: 'POST',
    json: signupBody(signupPassword),
    token: null,
  });

/**
 * The options of creating a catalog with a passkey: the creation's, then those of the `get()` with
 * the new passkey, and the PRF salt of both. The sign-up password goes as `createAccount()` sends
 * it. It needs no token.
 */
export const readPasskeyCreationOptions = (
  signupPassword?: string,
): Promise<PasskeyRegistrationOptions> =>
  apiRequest<PasskeyRegistrationOptions>('/api/accounts/with-passkey/options', {
    method: 'POST',
    json: signupBody(signupPassword),
    token: null,
  });

/**
 * Create a catalog whose key is the passkey that the creation made, with no token. Only this
 * response holds the secret of this device's sign-in. It needs no token.
 */
export const createAccountWithPasskey = (
  body: CreateAccountWithPasskeyRequest,
): Promise<CreateAccountWithPasskeyResponse> =>
  apiRequest<CreateAccountWithPasskeyResponse>('/api/accounts/with-passkey', {
    method: 'POST',
    json: body,
    token: null,
  });

/** The account of `token`, or of the stored token when `token` is left out. */
export const readAccount = (token?: string): Promise<AccountResponse> =>
  apiRequest<AccountResponse>('/api/accounts/me', { token });

export const useAccount = () => useQuery({ queryKey: ['account'], queryFn: () => readAccount() });

/**
 * Delete the account, with everything it owns, and the confirmation that a passkey's sign-in
 * needs. Its token, passkeys and sign-ins die with it.
 */
export const deleteAccount = (confirmation?: Confirmation): Promise<void> =>
  apiRequest<void>('/api/accounts/me', { method: 'DELETE', json: confirmedBody(confirmation) });

/**
 * Make the account's token: a backup token for a catalog without one, or a new one in place of the
 * one it has, which stops working at once, on every device. Only this response holds it; the
 * passkeys and the sign-ins stay. A passkey's sign-in sends a confirmation.
 */
export const makeToken = (confirmation?: Confirmation): Promise<TokenResponse> =>
  apiRequest<TokenResponse>('/api/accounts/me/token', {
    method: 'POST',
    json: confirmedBody(confirmation),
  });

/**
 * Remove the account's token, which a passkey's sign-in alone can do, with its confirmation. The
 * passkeys stay.
 */
export const deleteToken = (confirmation?: Confirmation): Promise<void> =>
  apiRequest<void>('/api/accounts/me/token', {
    method: 'DELETE',
    json: confirmedBody(confirmation),
  });

/**
 * Sign out on this device. A sign-in that a passkey opened is ended on the server first, as far as
 * it can be: one that cannot be ended now expires on its own, and the device forgets it either way.
 */
export const signOut = async (): Promise<void> => {
  if (useUserStore.getState().signedInWithPasskey) {
    await endCurrentSignIn().catch(() => undefined);
  }
  closeCatalog();
};
