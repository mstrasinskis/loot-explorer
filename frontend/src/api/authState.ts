import { create } from 'zustand';
import { clearPictures } from '../item/itemPictures';
import { useUserStore } from '../store';
import { queryClient } from './queryClient';
import type { components } from './schema.gen';

type CreateAccountResponse = components['schemas']['CreateAccountResponse'];

type AuthState = {
  // The server answered 401 to the stored token.
  tokenRejected: boolean;
  // A catalog created in this tab, whose token the start screen shows until the user saved it.
  newAccount: CreateAccountResponse | null;
};

// In memory only, because `useUserStore` persists all its state. After a reload, the app tries
// the stored token again.
export const useAuthState = create<AuthState>(() => ({ tokenRejected: false, newAccount: null }));

/** Store a token that the server accepted. */
export const storeAccountToken = (token: string): void => {
  useAuthState.setState({ tokenRejected: false });
  useUserStore.getState().setAccountToken(token);
};

/**
 * Store the token of a catalog that the server has just created, at once, so that closing the
 * tab loses nothing. The start screen keeps showing it until `confirmNewAccountSaved()`.
 */
export const storeNewAccount = (account: CreateAccountResponse): void => {
  // The new account first, so the start screen never gives way to the catalog in between.
  useAuthState.setState({ tokenRejected: false, newAccount: account });
  useUserStore.getState().setAccountToken(account.token);
};

export const confirmNewAccountSaved = (): void => {
  useAuthState.setState({ newAccount: null });
};

/**
 * The server answered 401 to `token`. The start screen comes back and keeps the stored token in
 * its field.
 */
export const rejectAccountToken = (token: string): void => {
  // A request sent before a sign-out or a new token must not reject the token stored since.
  if (useUserStore.getState().accountToken !== token) return;
  useAuthState.setState({ tokenRejected: true });
  queryClient.clear();
  void clearPictures();
};

/** Close the catalog on this device: forget its token, and the data and pictures loaded. */
export const signOut = (): void => {
  useUserStore.getState().setAccountToken(null);
  queryClient.clear();
  void clearPictures();
};
