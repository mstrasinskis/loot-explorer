import { useQuery } from '@tanstack/react-query';
import { closeCatalog } from '../../api/authState';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';
import { useUserStore } from '../../store';
import { endCurrentSignIn } from '../passkeys/passkeysApi';

export type AccountResponse = components['schemas']['AccountResponse'];
export type CreateAccountResponse = components['schemas']['CreateAccountResponse'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type TokenResponse = components['schemas']['TokenResponse'];

// The backend's format, from app/accounts/tokens.py.
const TOKEN_PATTERN = /^loot_[0-9a-f]{32}$/;

export const isWellFormedToken = (value: string): boolean => TOKEN_PATTERN.test(value);

/**
 * Create a catalog. Only this response holds the new account's token. A server with a sign-up
 * password answers `invalid_signup_password` unless `signupPassword` is that password.
 */
export const createAccount = (signupPassword?: string): Promise<CreateAccountResponse> => {
  const body: CreateAccountRequest | undefined =
    signupPassword === undefined ? undefined : { signupPassword };
  return apiRequest<CreateAccountResponse>('/api/accounts', {
    method: 'POST',
    json: body,
    token: null,
  });
};

/** The account of `token`, or of the stored token when `token` is left out. */
export const readAccount = (token?: string): Promise<AccountResponse> =>
  apiRequest<AccountResponse>('/api/accounts/me', { token });

export const useAccount = () => useQuery({ queryKey: ['account'], queryFn: () => readAccount() });

/** Delete the account of the stored token, with everything it owns. The token dies with it. */
export const deleteAccount = (): Promise<void> =>
  apiRequest<void>('/api/accounts/me', { method: 'DELETE' });

/**
 * Replace the account's token. Only this response holds the new one; the old one stops working at
 * once, on every device, and the passkeys and the sign-ins stay.
 */
export const replaceToken = (): Promise<TokenResponse> =>
  apiRequest<TokenResponse>('/api/accounts/me/token', { method: 'POST' });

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
