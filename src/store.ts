import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import { DEFAULT_RECOGNITION_MODEL, type RecognitionModel } from './aiModels'

interface UserState {
  language: string
  secretKey: string
  recognitionModel: RecognitionModel
  setLanguage: (language: string) => void
  setSecretKey: (secretKey: string) => void
  setRecognitionModel: (recognitionModel: RecognitionModel) => void
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      language: 'en',
      secretKey: '',
      recognitionModel: DEFAULT_RECOGNITION_MODEL,
      setLanguage: (language) => set({ language }),
      setSecretKey: (secretKey) => set({ secretKey }),
      setRecognitionModel: (recognitionModel) => set({ recognitionModel }),
    }),
    {
      name: 'user-storage',
      storage: createJSONStorage(() => localStorage),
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
