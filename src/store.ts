import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { DEFAULT_RECOGNITION_MODEL, type RecognitionModel } from './aiModels';
import { DEFAULT_HOME_ITEM_VIEW_MODE, type HomeItemViewMode } from './homeItemViewMode';
import type { SortCriterion, SortDirection } from './features/home';
import { DEFAULT_THEME_MODE, type ThemeMode } from './themeMode';
import { DEFAULT_MONEY_CONVERSION_RATE } from './utils/moneyUtils';

interface UserState {
  language: string;
  secretKey: string;
  recognitionModel: RecognitionModel;
  homeItemViewMode: HomeItemViewMode;
  themeMode: ThemeMode;
  homeSortCriterion: SortCriterion;
  homeSortDirection: SortDirection;
  moneyConversionRate: number;
  setLanguage: (language: string) => void;
  setSecretKey: (secretKey: string) => void;
  setRecognitionModel: (recognitionModel: RecognitionModel) => void;
  setHomeItemViewMode: (viewMode: HomeItemViewMode) => void;
  setThemeMode: (themeMode: ThemeMode) => void;
  setHomeSortCriterion: (criterion: SortCriterion) => void;
  setHomeSortDirection: (direction: SortDirection) => void;
  setMoneyConversionRate: (rate: number) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      language: 'en',
      secretKey: '',
      recognitionModel: DEFAULT_RECOGNITION_MODEL,
      homeItemViewMode: DEFAULT_HOME_ITEM_VIEW_MODE,
      themeMode: DEFAULT_THEME_MODE,
      homeSortCriterion: 'purchaseDate',
      homeSortDirection: 'desc',
      moneyConversionRate: DEFAULT_MONEY_CONVERSION_RATE,
      setLanguage: (language) => set({ language }),
      setSecretKey: (secretKey) => set({ secretKey }),
      setRecognitionModel: (recognitionModel) => set({ recognitionModel }),
      setHomeItemViewMode: (homeItemViewMode) => set({ homeItemViewMode }),
      setThemeMode: (themeMode) => set({ themeMode }),
      setHomeSortCriterion: (homeSortCriterion) => set({ homeSortCriterion }),
      setHomeSortDirection: (homeSortDirection) => set({ homeSortDirection }),
      setMoneyConversionRate: (moneyConversionRate) => set({ moneyConversionRate }),
    }),
    {
      name: 'user-storage',
      version: 3,
      storage: createJSONStorage(() => localStorage),
      migrate: (persistedState) => {
        const state = persistedState as Partial<UserState> | undefined;
        const rawHomeItemViewMode = (persistedState as { homeItemViewMode?: unknown } | undefined)
          ?.homeItemViewMode;

        return {
          ...state,
          homeItemViewMode:
            rawHomeItemViewMode === 'auto'
              ? DEFAULT_HOME_ITEM_VIEW_MODE
              : (state?.homeItemViewMode ?? DEFAULT_HOME_ITEM_VIEW_MODE),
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

interface HomeFiltersState {
  isSearchOpen: boolean;
  searchQuery: string;
  isGraveyardMode: boolean;
  setSearchOpen: (open: boolean) => void;
  setSearchQuery: (query: string) => void;
  setGraveyardMode: (enabled: boolean) => void;
}

export const useHomeFiltersStore = create<HomeFiltersState>()(
  persist(
    (set) => ({
      isSearchOpen: false,
      searchQuery: '',
      isGraveyardMode: false,
      setSearchOpen: (isSearchOpen) => set({ isSearchOpen }),
      setSearchQuery: (searchQuery) => set({ searchQuery }),
      setGraveyardMode: (isGraveyardMode) => set({ isGraveyardMode }),
    }),
    {
      name: 'home-filters-storage',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        searchQuery: state.searchQuery,
      }),
    },
  ),
);
