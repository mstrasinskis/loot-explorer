import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { closeCatalog } from './authState';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type AccountResponse = components['schemas']['AccountResponse'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type PasswordSignInRequest = components['schemas']['PasswordSignInRequest'];
export type SignInResponse = components['schemas']['SignInResponse'];
export type ChatMode = components['schemas']['ChatModeRequest']['chatMode'];

/**
 * Create a catalog with a name and a password, and this device's sign-in to it, whose secret the
 * answer's cookie carries. A server with a sign-up password answers `invalid_signup_password`
 * unless `signupPassword` is that password, a server without one `signup_closed` once it has its
 * catalog, and a name that another catalog has gets `name_taken`.
 */
export const createAccount = (body: CreateAccountRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/accounts', { method: 'POST', json: body, withoutSignIn: true });

/**
 * Open a sign-in of this device with the catalog's name and password, whose secret the answer's
 * cookie carries. A wrong name or password gets `unauthorized`, and too many wrong guesses in a
 * row `rate_limited`.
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
 * Set the mode of the chat and the Before you buy sessions, quick or thorough, which the account
 * keeps for every device. The account's query shows the new mode at once, and the old one again
 * when the save fails, before the refetch shows what the server holds.
 */
export const useSetChatMode = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (chatMode: ChatMode) =>
      apiRequest<void>('/api/accounts/me/chat-mode', { method: 'PUT', json: { chatMode } }),
    onMutate: async (chatMode) => {
      await queryClient.cancelQueries({ queryKey: ACCOUNT_QUERY_KEY });
      const previous = queryClient.getQueryData<AccountResponse>(ACCOUNT_QUERY_KEY);
      queryClient.setQueryData<AccountResponse>(
        ACCOUNT_QUERY_KEY,
        (account) => account && { ...account, chatMode },
      );
      return { previous };
    },
    onError: (_error, _chatMode, context) =>
      queryClient.setQueryData(ACCOUNT_QUERY_KEY, context?.previous),
    // Not awaited: the mutation would stay pending, its failure unsaid, through the refetch's
    // retries.
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ACCOUNT_QUERY_KEY });
    },
  });
};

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
 * Sign out on this device: the sign-in is ended on the server first, as far as it can be, and the
 * answer has the browser drop its cookie and the cached pictures. One that cannot be ended now
 * expires on its own, and the device forgets it either way.
 */
export const signOut = async (): Promise<void> => {
  await apiRequest<void>('/api/sign-ins/current', { method: 'DELETE' }).catch(() => undefined);
  closeCatalog();
};

/** End every sign-in of the catalog, this device's too. */
export const endAllSignIns = (): Promise<void> =>
  apiRequest<void>('/api/sign-ins', { method: 'DELETE' });
