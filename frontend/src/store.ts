import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

/** The device's theme. Auto follows the system's scheme. */
export type Theme = 'auto' | 'light' | 'dark';

interface UserState {
  // What every request carries as its Bearer: the account's token, or the secret of a sign-in that
  // a passkey opened. The app shows the start screen while it is null.
  accountToken: string | null;
  // Whether `accountToken` is a passkey's sign-in, which expires, rather than the account's token
  signedInWithPasskey: boolean;
  theme: Theme;
  // Whether a line under each billed request's result, such as an answer, says what it cost
  showAiCosts: boolean;
  setAccountToken: (token: string | null, signedInWithPasskey: boolean) => void;
  setTheme: (theme: Theme) => void;
  setShowAiCosts: (showAiCosts: boolean) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      accountToken: null,
      signedInWithPasskey: false,
      theme: 'auto',
      showAiCosts: true,
      setAccountToken: (accountToken, signedInWithPasskey) =>
        set({ accountToken, signedInWithPasskey }),
      setTheme: (theme) => set({ theme }),
      setShowAiCosts: (showAiCosts) => set({ showAiCosts }),
    }),
    {
      // public/theme.js reads the theme from the persisted JSON before the first paint, under this
      // key and the field `theme`, so a change to either goes there too.
      name: 'user-storage',
      version: 15,
      storage: createJSONStorage(() => localStorage),
      // Only these fields come along. What older versions stored, such as the API key that
      // recognition used before it moved to the backend, or the exchange rate for the prices,
      // stays behind.
      migrate: (persistedState, version) => {
        const state = persistedState as Partial<UserState> | undefined;
        return {
          // Accounts arrived in v10, so an older state holds no token.
          accountToken: version >= 10 ? (state?.accountToken ?? null) : null,
          // The passkey flag arrived in v15, so an older state signed in with a token.
          signedInWithPasskey: state?.signedInWithPasskey ?? false,
          // The theme arrived in v12, so an older state takes Auto.
          theme: state?.theme ?? 'auto',
          // The costs' setting arrived in v14, so an older state shows them.
          showAiCosts: state?.showAiCosts ?? true,
        };
      },
    },
  ),
);
