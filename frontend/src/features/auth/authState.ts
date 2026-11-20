import { create } from 'zustand';
import { clearPictures } from '../../item/itemPictures';
import { useUserStore } from '../../store';
import { queryClient } from '../../api/queryClient';

type AuthState = {
  // The server answered 401 to the stored sign-in: it expired, or it was ended.
  signInRejected: boolean;
};

// In memory only, because `useUserStore` persists all its state. After a reload, the app tries
// the stored sign-in again.
export const useAuthState = create<AuthState>(() => ({ signInRejected: false }));

/**
 * Store the secret of a sign-in that the password or a passkey opened, or that a new catalog
 * came with, which every request then carries until it expires or is ended.
 */
export const storeSignIn = (secret: string): void => {
  useAuthState.setState({ signInRejected: false });
  useUserStore.getState().setSignInSecret(secret);
};

/**
 * The server answered 401 to `secret`. The start screen comes back and says that the sign-in
 * ended.
 */
export const rejectSignIn = (secret: string): void => {
  // A request sent before a sign-out or a new sign-in must not reject the sign-in stored since.
  if (useUserStore.getState().signInSecret !== secret) return;
  useAuthState.setState({ signInRejected: true });
  queryClient.clear();
  void clearPictures();
};

/**
 * Close the catalog on this device: forget its sign-in, and the data and pictures loaded.
 * `signOut()` in `accountApi.ts` ends the sign-in on the server first; this module sends no
 * request, because `client.ts` imports it.
 */
export const closeCatalog = (): void => {
  useAuthState.setState({ signInRejected: false });
  useUserStore.getState().setSignInSecret(null);
  queryClient.clear();
  void clearPictures();
};
