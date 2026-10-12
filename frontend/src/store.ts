import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { DEFAULT_MONEY_CONVERSION_RATE } from './utils/moneyUtils';

/** The device's theme. Auto follows the system's scheme. */
export type Theme = 'auto' | 'light' | 'dark';

interface UserState {
  // The account's only credential. The app shows the start screen while it is null.
  accountToken: string | null;
  moneyConversionRate: number;
  theme: Theme;
  setAccountToken: (token: string | null) => void;
  setMoneyConversionRate: (rate: number) => void;
  setTheme: (theme: Theme) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      accountToken: null,
      moneyConversionRate: DEFAULT_MONEY_CONVERSION_RATE,
      theme: 'auto',
      setAccountToken: (accountToken) => set({ accountToken }),
      setMoneyConversionRate: (moneyConversionRate) => set({ moneyConversionRate }),
      setTheme: (theme) => set({ theme }),
    }),
    {
      // public/theme.js reads the theme from the persisted JSON before the first paint, under this
      // key and the field `theme`, so a change to either goes there too.
      name: 'user-storage',
      version: 12,
      storage: createJSONStorage(() => localStorage),
      // Only these fields come along. What older versions stored, such as the API key that
      // recognition used before it moved to the backend, stays behind.
      migrate: (persistedState, version) => {
        const state = persistedState as Partial<UserState> | undefined;
        return {
          // Accounts arrived in v10, so an older state holds no token.
          accountToken: version >= 10 ? (state?.accountToken ?? null) : null,
          moneyConversionRate: state?.moneyConversionRate ?? DEFAULT_MONEY_CONVERSION_RATE,
          // The theme arrived in v12, so an older state takes Auto.
          theme: state?.theme ?? 'auto',
        };
      },
    },
  ),
);
