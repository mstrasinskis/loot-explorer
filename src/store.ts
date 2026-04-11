import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'

interface UserState {
  language: string
  secretKey: string
  setLanguage: (language: string) => void
  setSecretKey: (secretKey: string) => void
}

export const useUserStore = create<UserState>()(
  persist(
    (set) => ({
      language: 'en',
      secretKey: '',
      setLanguage: (language) => set({ language }),
      setSecretKey: (secretKey) => set({ secretKey }),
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
