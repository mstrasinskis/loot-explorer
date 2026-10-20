import { useQuery } from '@tanstack/react-query';
import { apiOrigin, apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type AccountResponse = components['schemas']['AccountResponse'];
export type CreateAccountResponse = components['schemas']['CreateAccountResponse'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type UpdateAccountRequest = components['schemas']['UpdateAccountRequest'];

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

/** Switch the MCP server for the account of the stored token. */
export const updateAccount = (body: UpdateAccountRequest): Promise<AccountResponse> =>
  apiRequest<AccountResponse>('/api/accounts/me', { method: 'PATCH', json: body });

/** The address of the MCP server, over which AI assistants read the catalog with the token. */
export const mcpServerUrl = (): string => `${apiOrigin()}/mcp`;

/** Delete the account of the stored token, with everything it owns. The token dies with it. */
export const deleteAccount = (): Promise<void> =>
  apiRequest<void>('/api/accounts/me', { method: 'DELETE' });
