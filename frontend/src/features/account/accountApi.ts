import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type AccountResponse = components['schemas']['AccountResponse'];
export type CreateAccountResponse = components['schemas']['CreateAccountResponse'];

// The backend's format, from app/accounts/tokens.py.
const TOKEN_PATTERN = /^saccus_[0-9a-f]{32}$/;

export const isWellFormedToken = (value: string): boolean => TOKEN_PATTERN.test(value);

/** Create a catalog. Only this response holds the new account's token. */
export const createAccount = (): Promise<CreateAccountResponse> =>
  apiRequest<CreateAccountResponse>('/api/accounts', { method: 'POST', token: null });

/** The account of `token`, or of the stored token when `token` is left out. */
export const readAccount = (token?: string): Promise<AccountResponse> =>
  apiRequest<AccountResponse>('/api/accounts/me', { token });

export const useAccount = () => useQuery({ queryKey: ['account'], queryFn: () => readAccount() });

/** Delete the account of the stored token, with everything it owns. The token dies with it. */
export const deleteAccount = (): Promise<void> =>
  apiRequest<void>('/api/accounts/me', { method: 'DELETE' });
