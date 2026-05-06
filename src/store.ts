import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import { DEFAULT_RECOGNITION_MODEL, type RecognitionModel } from './aiModels'
import { DEFAULT_HOME_ITEM_VIEW_MODE, type HomeItemViewMode } from './homeItemViewMode'
import type { SortCriterion, SortDirection } from './components/home/itemList/homeItemListUtils'
import type { ItemSize } from './itemSize'
import { DEFAULT_THEME_MODE, type ThemeMode } from './themeMode'

interface UserState {
  language: string
  secretKey: string
  recognitionModel: RecognitionModel
  homeItemViewMode: HomeItemViewMode
  themeMode: ThemeMode
  homeSortCriterion: SortCriterion
  homeSortDirection: SortDirection
  setLanguage: (language: string) => void
  setSecretKey: (secretKey: string) => void
  setRecognitionModel: (recognitionModel: RecognitionModel) => void
  setHomeItemViewMode: (viewMode: HomeItemViewMode) => void
  setThemeMode: (themeMode: ThemeMode) => void
  setHomeSortCriterion: (criterion: SortCriterion) => void
  setHomeSortDirection: (direction: SortDirection) => void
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
      setLanguage: (language) => set({ language }),
      setSecretKey: (secretKey) => set({ secretKey }),
      setRecognitionModel: (recognitionModel) => set({ recognitionModel }),
      setHomeItemViewMode: (homeItemViewMode) => set({ homeItemViewMode }),
      setThemeMode: (themeMode) => set({ themeMode }),
      setHomeSortCriterion: (homeSortCriterion) => set({ homeSortCriterion }),
      setHomeSortDirection: (homeSortDirection) => set({ homeSortDirection }),
    }),
    {
      name: 'user-storage',
      version: 2,
      storage: createJSONStorage(() => localStorage),
      migrate: (persistedState) => {
        const state = persistedState as Partial<UserState> | undefined
        const rawHomeItemViewMode = (persistedState as { homeItemViewMode?: unknown } | undefined)?.homeItemViewMode

        return {
          ...state,
          homeItemViewMode: rawHomeItemViewMode === 'auto'
            ? DEFAULT_HOME_ITEM_VIEW_MODE
            : state?.homeItemViewMode ?? DEFAULT_HOME_ITEM_VIEW_MODE,
        }
      },
    }
  )
)

interface CounterState {
  count: number
  inc: () => void
}

export const useCounterStore = create<CounterState>((set) => ({
  count: 0,
  inc: () => set((state) => ({ count: state.count + 1 })),
}))

interface HomeFiltersState {
  isFiltersCollapsed: boolean
  isSearchOpen: boolean
  searchQuery: string
  deselectedTags: string[]
  deselectedMaterials: string[]
  deselectedColors: string[]
  deselectedSizes: ItemSize[]
  setFiltersCollapsed: (collapsed: boolean) => void
  setSearchOpen: (open: boolean) => void
  setSearchQuery: (query: string) => void
  setDeselectedTags: (tags: string[]) => void
  setDeselectedMaterials: (materials: string[]) => void
  setDeselectedColors: (colors: string[]) => void
  setDeselectedSizes: (sizes: ItemSize[]) => void
  toggleTagSelection: (tag: string) => void
  toggleMaterialSelection: (material: string) => void
  toggleColorSelection: (color: string) => void
  toggleSizeSelection: (size: ItemSize) => void
}

const toggleArrayValue = <T extends string>(values: readonly T[], value: T): T[] => {
  if (values.includes(value)) {
    return values.filter((currentValue) => currentValue !== value)
  }

  return [...values, value]
}

export const useHomeFiltersStore = create<HomeFiltersState>()(
  persist(
    (set) => ({
      isFiltersCollapsed: true,
      isSearchOpen: false,
      searchQuery: '',
      deselectedTags: [],
      deselectedMaterials: [],
      deselectedColors: [],
      deselectedSizes: [],
      setFiltersCollapsed: (collapsed) => set({ isFiltersCollapsed: collapsed }),
      setSearchOpen: (isSearchOpen) => set({ isSearchOpen }),
      setSearchQuery: (searchQuery) => set({ searchQuery }),
      setDeselectedTags: (tags) => set({ deselectedTags: tags }),
      setDeselectedMaterials: (materials) => set({ deselectedMaterials: materials }),
      setDeselectedColors: (colors) => set({ deselectedColors: colors }),
      setDeselectedSizes: (sizes) => set({ deselectedSizes: sizes }),
      toggleTagSelection: (tag) => set((state) => ({
        deselectedTags: toggleArrayValue(state.deselectedTags, tag),
      })),
      toggleMaterialSelection: (material) => set((state) => ({
        deselectedMaterials: toggleArrayValue(state.deselectedMaterials, material),
      })),
      toggleColorSelection: (color) => set((state) => ({
        deselectedColors: toggleArrayValue(state.deselectedColors, color),
      })),
      toggleSizeSelection: (size) => set((state) => ({
        deselectedSizes: toggleArrayValue(state.deselectedSizes, size),
      })),
    }),
    {
      name: 'home-filters-storage',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        searchQuery: state.searchQuery,
        deselectedTags: state.deselectedTags,
        deselectedMaterials: state.deselectedMaterials,
        deselectedColors: state.deselectedColors,
        deselectedSizes: state.deselectedSizes,
      }),
    }
  )
)
