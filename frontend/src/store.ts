import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import {
  DEFAULT_HOME_ITEM_VIEW_MODE,
  resolveHomeItemViewMode,
  type HomeItemViewMode,
} from './homeItemViewMode';
import type { SortCriterion, SortDirection } from './features/home';
import { DEFAULT_MONEY_CONVERSION_RATE } from './utils/moneyUtils';

interface UserState {
  // The account's only credential. The app shows the start screen while it is null.
  accountToken: string | null;
  homeItemViewMode: HomeItemViewMode;
  homeSortCriterion: SortCriterion;
  homeSortDirection: SortDirection;
  moneyConversionRate: number;
  setAccountToken: (token: string | null) => void;
  setHomeItemViewMode: (viewMode: HomeItemViewMode) => void;
  setHomeSortCriterion: (criterion: SortCriterion) => void;
  setHomeSortDirection: (direction: SortDirection) => void;
  setMoneyConversionRate: (rate: number) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      accountToken: null,
      homeItemViewMode: DEFAULT_HOME_ITEM_VIEW_MODE,
      homeSortCriterion: 'purchaseDate',
      homeSortDirection: 'desc',
      moneyConversionRate: DEFAULT_MONEY_CONVERSION_RATE,
      setAccountToken: (accountToken) => set({ accountToken }),
      setHomeItemViewMode: (homeItemViewMode) => set({ homeItemViewMode }),
      setHomeSortCriterion: (homeSortCriterion) => set({ homeSortCriterion }),
      setHomeSortDirection: (homeSortDirection) => set({ homeSortDirection }),
      setMoneyConversionRate: (moneyConversionRate) => set({ moneyConversionRate }),
    }),
    {
      name: 'user-storage',
      version: 10,
      storage: createJSONStorage(() => localStorage),
      migrate: (persistedState) => {
        const state = {
          ...(persistedState as
            | (Partial<UserState> & {
                language?: unknown;
                themeMode?: unknown;
                secretKey?: unknown;
                openRouterApiKey?: unknown;
                recognitionModel?: unknown;
              })
            | undefined),
        };
        delete state.language;
        delete state.themeMode;
        delete state.secretKey;
        // Recognition moved to the backend in v9, so a key saved earlier must leave localStorage.
        delete state.openRouterApiKey;
        delete state.recognitionModel;
        const rawHomeItemViewMode = (persistedState as { homeItemViewMode?: unknown } | undefined)
          ?.homeItemViewMode;

        return {
          ...state,
          // Accounts arrived in v10, so no older state holds a token.
          accountToken: null,
          homeItemViewMode: resolveHomeItemViewMode(rawHomeItemViewMode),
          moneyConversionRate: state?.moneyConversionRate ?? DEFAULT_MONEY_CONVERSION_RATE,
        };
      },
    },
  ),
);

interface CounterState {
  count: number;
  inc: () => void;
}

export const useCounterStore = create<CounterState>((set) => ({
  count: 0,
  inc: () => set((state) => ({ count: state.count + 1 })),
}));
