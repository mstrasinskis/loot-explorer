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
      // Only the two fields come along. What older versions stored, such as the API key that
      // recognition used before it moved to the backend, stays behind.
      migrate: (persistedState, version) => {
        const state = persistedState as Partial<UserState> | undefined;
        return {
          // Accounts arrived in v10, so an older state holds no token.
          accountToken: version >= 10 ? (state?.accountToken ?? null) : null,
          moneyConversionRate: state?.moneyConversionRate ?? DEFAULT_MONEY_CONVERSION_RATE,
        };
      },
    },
  ),
);
