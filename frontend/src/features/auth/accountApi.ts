import { useQuery } from '@tanstack/react-query';
import { closeCatalog } from './authState';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type AccountResponse = components['schemas']['AccountResponse'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type PasswordSignInRequest = components['schemas']['PasswordSignInRequest'];
type SignInResponse = components['schemas']['SignInResponse'];

/**
 * Create a catalog with a name and a password, and this device's sign-in to it. A server with a
 * sign-up password answers `invalid_signup_password` unless `signupPassword` is that password, a
 * server without one `signup_closed` once it has its catalog, and a name that another catalog
 * has gets `name_taken`.
 */
export const createAccount = (body: CreateAccountRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/accounts', { method: 'POST', json: body, withoutSignIn: true });

/**
 * Open a sign-in of this device with the catalog's name and password. A wrong name or password
 * gets `unauthorized`, and too many wrong guesses in a row `rate_limited`.
 */
export const signInWithPassword = (body: PasswordSignInRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/sign-ins/password', {
    method: 'POST',
    json: body,
    withoutSignIn: true,
  });

// An import of a catalog invalidates it, because the account counts the things.
export const ACCOUNT_QUERY_KEY = ['account'] as const;

export const useAccount = () =>
  useQuery({
    queryKey: ACCOUNT_QUERY_KEY,
    queryFn: () => apiRequest<AccountResponse>('/api/accounts/me'),
  });

/**
 * Set a new password, confirmed by the current one, or `invalid_password`. Every other sign-in of
 * the catalog ends; this device's stays.
 */
export const changePassword = (password: string, newPassword: string): Promise<void> =>
  apiRequest<void>('/api/accounts/me/password', {
    method: 'PUT',
    json: { password, newPassword },
  });

/**
 * Delete the account, with everything it owns, confirmed by its password, or
 * `invalid_password`. Its passkeys and sign-ins go with it.
 */
export const deleteAccount = (password: string): Promise<void> =>
  apiRequest<void>('/api/accounts/me', { method: 'DELETE', json: { password } });

/**
 * Sign out on this device: the sign-in is ended on the server first, as far as it can be. One
 * that cannot be ended now expires on its own, and the device forgets it either way.
 */
export const signOut = async (): Promise<void> => {
  await apiRequest<void>('/api/sign-ins/current', { method: 'DELETE' }).catch(() => undefined);
  closeCatalog();
};

/** End every sign-in of the catalog, this device's too. */
export const endAllSignIns = (): Promise<void> =>
  apiRequest<void>('/api/sign-ins', { method: 'DELETE' });
