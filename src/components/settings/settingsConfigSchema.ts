import { z } from 'zod'

export const settingsConfigSchema = z.object({
  language: z.enum(['en', 'lv', 'ru']),
  recognitionModel: z.enum([
    'gemini-3.1-pro-preview',
    'gemini-3.1-flash-lite-preview',
    'gemini-3-flash-preview',
    'gemini-2.5-flash',
  ]),
  themeMode: z.enum(['system', 'light', 'dark']),
  secretKey: z.string(),
})

export type SettingsConfigFormValues = z.infer<typeof settingsConfigSchema>
