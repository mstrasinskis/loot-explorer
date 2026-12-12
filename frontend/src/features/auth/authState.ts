import { create } from 'zustand';
import type { components } from '../../api/schema.gen';
import { useUserStore } from '../../store';
import { queryClient } from '../../api/queryClient';

type SignInResponse = components['schemas']['SignInResponse'];

type AuthState = {
  // The server answered 401 to the sign-in that was stored: it expired, or it was ended.
  signInRejected: boolean;
};

// In memory only, because `useUserStore` persists all its state: the start screen says that the
// sign-in ended until the next one, or a reload.
export const useAuthState = create<AuthState>(() => ({ signInRejected: false }));

// Unique on the device, which is all it needs: it is not a secret. `crypto.randomUUID()` needs
// a secure context, which a phone on the local network over HTTP lacks.
const newSignInId = (): string =>
  Array.from(crypto.getRandomValues(new Uint32Array(4)), (part) => part.toString(16)).join('-');

/**
 * Store the sign-in that a passkey or a one-time code opened, or that a new catalog came with. Its
 * secret is the server's cookie, which the browser sends with every request until it expires or
 * is ended.
 */
export const storeSignIn = ({ expiresAt }: SignInResponse): void => {
  useAuthState.setState({ signInRejected: false });
  useUserStore.getState().setSignIn({ id: newSignInId(), expiresAt });
};

/** The local ID of the stored sign-in, or null, which a request keeps from the moment it is sent. */
export const storedSignInId = (): string | null => useUserStore.getState().signIn?.id ?? null;

/**
 * The server answered 401 to a request sent under the sign-in `signInId`, which the device
 * forgets. The start screen comes back and says that the sign-in ended.
 */
export const rejectSignIn = (signInId: string): void => {
  // A request sent before a sign-out or a new sign-in must not reject the sign-in stored since.
  if (storedSignInId() !== signInId) return;
  useAuthState.setState({ signInRejected: true });
  useUserStore.getState().setSignIn(null);
  queryClient.clear();
};

/**
 * Close the catalog on this device: forget its sign-in and the data loaded. `signOut()` in
 * `accountApi.ts` ends the sign-in on the server first, and the server's answer has the browser
 * drop its cookie and the cached pictures; this module sends no request, because `client.ts`
 * imports it.
 */
export const closeCatalog = (): void => {
  useAuthState.setState({ signInRejected: false });
  useUserStore.getState().setSignIn(null);
  queryClient.clear();
};
