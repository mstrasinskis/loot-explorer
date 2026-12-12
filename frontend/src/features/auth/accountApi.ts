import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { closeCatalog } from './authState';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type AccountResponse = components['schemas']['AccountResponse'];
type AccountOptionsRequest = components['schemas']['AccountOptionsRequest'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
export type SignInResponse = components['schemas']['SignInResponse'];
export type ChatMode = components['schemas']['ChatModeRequest']['chatMode'];

/**
 * The options of the passkey that creates a catalog under `name`. A server with a sign-up
 * password answers `invalid_signup_password` unless `signupPassword` is that password, a server
 * without one `signup_closed` once it has its catalog, and a name that another catalog has gets
 * `name_taken`. Nothing is created yet.
 */
export const readAccountOptions = (
  body: AccountOptionsRequest,
): Promise<PasskeyRegistrationOptions> =>
  apiRequest<PasskeyRegistrationOptions>('/api/accounts/options', {
    method: 'POST',
    json: body,
    withoutSignIn: true,
  });

/**
 * Create the catalog with the passkey that its options made, and this device's sign-in to it,
 * whose secret the answer's cookie carries. A name that another catalog took meanwhile gets
 * `name_taken`, and the passkey stays unused.
 */
export const createAccount = (body: CreateAccountRequest): Promise<SignInResponse> =>
  apiRequest<SignInResponse>('/api/accounts', { method: 'POST', json: body, withoutSignIn: true });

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
 * Delete the account, with everything it owns, confirmed by a passkey of the account, or
 * `unconfirmed`. Its passkeys and sign-ins go with it.
 */
export const deleteAccount = (confirmation: Record<string, unknown>): Promise<void> =>
  apiRequest<void>('/api/accounts/me', { method: 'DELETE', json: { confirmation } });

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
