import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

/** The device's theme. Auto follows the system's scheme. */
export type Theme = 'auto' | 'light' | 'dark';

interface UserState {
  // The secret of this device's sign-in, opened by the password or a passkey, which every request
  // carries as its Bearer until it expires or is ended. The app shows the start screen while it is
  // null.
  signInSecret: string | null;
  theme: Theme;
  // Whether a line under each billed request's result, such as an answer, says what it cost
  showAiCosts: boolean;
  setSignInSecret: (secret: string | null) => void;
  setTheme: (theme: Theme) => void;
  setShowAiCosts: (showAiCosts: boolean) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      signInSecret: null,
      theme: 'auto',
      showAiCosts: true,
      setSignInSecret: (signInSecret) => set({ signInSecret }),
      setTheme: (theme) => set({ theme }),
      setShowAiCosts: (showAiCosts) => set({ showAiCosts }),
    }),
    {
      // public/theme.js reads the theme from the persisted JSON before the first paint, under this
      // key and the field `theme`, so a change to either goes there too.
      name: 'user-storage',
      version: 16,
      storage: createJSONStorage(() => localStorage),
      // Only these fields come along. What older versions stored, such as the API key that
      // recognition used before it moved to the backend, the exchange rate for the prices, or the
      // account's token, stays behind.
      migrate: (persistedState, version) => {
        const state = persistedState as Partial<UserState> | undefined;
        return {
          // Accounts with a name and a password arrived in v16, and an older state's token or
          // sign-in opens no catalog of theirs.
          signInSecret: version >= 16 ? (state?.signInSecret ?? null) : null,
          // The theme arrived in v12, so an older state takes Auto.
          theme: state?.theme ?? 'auto',
          // The costs' setting arrived in v14, so an older state shows them.
          showAiCosts: state?.showAiCosts ?? true,
        };
      },
    },
  ),
);
