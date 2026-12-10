import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

/** The device's theme. Auto follows the system scheme. */
export type Theme = 'auto' | 'light' | 'dark';

/**
 * This device's sign-in as the app knows it. Its secret lives only in the server's HttpOnly
 * cookie, which no script reads and the browser sends with every request.
 */
type SignIn = {
  // Made on the device for each sign-in, not a secret, so that a 401 to a request sent under an
  // earlier sign-in rejects nothing stored since
  id: string;
  // When the server ends it, in Unix milliseconds
  expiresAt: number;
};

interface UserState {
  // The app shows the start screen while it is null.
  signIn: SignIn | null;
  theme: Theme;
  // Whether a line under each billed request's result, such as an answer, says what it cost
  showAiCosts: boolean;
  setSignIn: (signIn: SignIn | null) => void;
  setTheme: (theme: Theme) => void;
  setShowAiCosts: (showAiCosts: boolean) => void;
}

// Where versions before 17 kept the items' pictures (ADR-0029). The HTTP cache holds them now.
const OLD_PICTURES_CACHE = 'loot-explorer-pictures';

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      signIn: null,
      theme: 'auto',
      showAiCosts: true,
      setSignIn: (signIn) => set({ signIn }),
      setTheme: (theme) => set({ theme }),
      setShowAiCosts: (showAiCosts) => set({ showAiCosts }),
    }),
    {
      // public/theme.js reads the theme from the persisted JSON before the first paint, under this
      // key and the field `theme`, so a change to either goes there too.
      name: 'user-storage',
      version: 17,
      storage: createJSONStorage(() => localStorage),
      // Only these fields come along. What older versions stored, such as the API key that
      // recognition used before it moved to the backend, the exchange rate for the prices, or the
      // sign-in's secret, stays behind.
      migrate: (persistedState, version) => {
        const state = persistedState as Partial<UserState> | undefined;
        // The pictures that a version before 17 kept go once, with the secret that loaded them.
        if (version < 17 && 'caches' in window) {
          void window.caches.delete(OLD_PICTURES_CACHE).catch(() => undefined);
        }
        return {
          // The cookie arrived in v17, so a device signed in before signs in once more.
          signIn: version >= 17 ? (state?.signIn ?? null) : null,
          // The theme arrived in v12, so an older state takes Auto.
          theme: state?.theme ?? 'auto',
          // The costs' setting arrived in v14, so an older state shows them.
          showAiCosts: state?.showAiCosts ?? true,
        };
      },
    },
  ),
);
