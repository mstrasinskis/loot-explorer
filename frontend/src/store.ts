import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { DEFAULT_RECOGNITION_MODEL, isRecognitionModel, type RecognitionModel } from './aiModels';
import {
  DEFAULT_HOME_ITEM_VIEW_MODE,
  resolveHomeItemViewMode,
  type HomeItemViewMode,
} from './homeItemViewMode';
import type { SortCriterion, SortDirection } from './features/home';
import { DEFAULT_MONEY_CONVERSION_RATE } from './utils/moneyUtils';

interface UserState {
  openRouterApiKey: string;
  recognitionModel: RecognitionModel;
  homeItemViewMode: HomeItemViewMode;
  homeSortCriterion: SortCriterion;
  homeSortDirection: SortDirection;
  moneyConversionRate: number;
  setOpenRouterApiKey: (openRouterApiKey: string) => void;
  setRecognitionModel: (recognitionModel: RecognitionModel) => void;
  setHomeItemViewMode: (viewMode: HomeItemViewMode) => void;
  setHomeSortCriterion: (criterion: SortCriterion) => void;
  setHomeSortDirection: (direction: SortDirection) => void;
  setMoneyConversionRate: (rate: number) => void;
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      openRouterApiKey: '',
      recognitionModel: DEFAULT_RECOGNITION_MODEL,
      homeItemViewMode: DEFAULT_HOME_ITEM_VIEW_MODE,
      homeSortCriterion: 'purchaseDate',
      homeSortDirection: 'desc',
      moneyConversionRate: DEFAULT_MONEY_CONVERSION_RATE,
      setOpenRouterApiKey: (openRouterApiKey) => set({ openRouterApiKey }),
      setRecognitionModel: (recognitionModel) => set({ recognitionModel }),
      setHomeItemViewMode: (homeItemViewMode) => set({ homeItemViewMode }),
      setHomeSortCriterion: (homeSortCriterion) => set({ homeSortCriterion }),
      setHomeSortDirection: (homeSortDirection) => set({ homeSortDirection }),
      setMoneyConversionRate: (moneyConversionRate) => set({ moneyConversionRate }),
    }),
    {
      name: 'user-storage',
      version: 8,
      storage: createJSONStorage(() => localStorage),
      migrate: (persistedState) => {
        const state = {
          ...(persistedState as
            | (Partial<UserState> & {
                language?: unknown;
                themeMode?: unknown;
                secretKey?: unknown;
              })
            | undefined),
        };
        delete state.language;
        delete state.themeMode;
        delete state.secretKey;
        const rawHomeItemViewMode = (persistedState as { homeItemViewMode?: unknown } | undefined)
          ?.homeItemViewMode;

        return {
          ...state,
          openRouterApiKey:
            typeof state.openRouterApiKey === 'string' ? state.openRouterApiKey : '',
          recognitionModel: isRecognitionModel(state.recognitionModel)
            ? state.recognitionModel
            : DEFAULT_RECOGNITION_MODEL,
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
