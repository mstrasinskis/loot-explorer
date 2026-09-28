import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { DEFAULT_MONEY_CONVERSION_RATE } from './utils/moneyUtils';

interface UserState {
  // The account's only credential. The app shows the start screen while it is null.
  accountToken: string | null;
  moneyConversionRate: number;
  setAccountToken: (token: string | null) => void;
  setMoneyConversionRate: (rate: number) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      accountToken: null,
      moneyConversionRate: DEFAULT_MONEY_CONVERSION_RATE,
      setAccountToken: (accountToken) => set({ accountToken }),
      setMoneyConversionRate: (moneyConversionRate) => set({ moneyConversionRate }),
    }),
    {
      name: 'user-storage',
      version: 11,
      storage: createJSONStorage(() => localStorage),
      migrate: (persistedState, version) => {
        const state = {
          ...(persistedState as
            | (Partial<UserState> & {
                language?: unknown;
                themeMode?: unknown;
                secretKey?: unknown;
                openRouterApiKey?: unknown;
                recognitionModel?: unknown;
                homeItemViewMode?: unknown;
                homeSortCriterion?: unknown;
                homeSortDirection?: unknown;
              })
            | undefined),
        };
        delete state.language;
        delete state.themeMode;
        delete state.secretKey;
        // Recognition moved to the backend in v9, so a key saved earlier must leave localStorage.
        delete state.openRouterApiKey;
        delete state.recognitionModel;
        // The item list left in v11, and with it its view mode and sort.
        delete state.homeItemViewMode;
        delete state.homeSortCriterion;
        delete state.homeSortDirection;

        return {
          ...state,
          // Accounts arrived in v10, so an older state holds no token.
          accountToken: version >= 10 ? (state.accountToken ?? null) : null,
          moneyConversionRate: state.moneyConversionRate ?? DEFAULT_MONEY_CONVERSION_RATE,
        };
      },
    },
  ),
);
