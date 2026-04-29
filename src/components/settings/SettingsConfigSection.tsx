import React from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useUserStore } from '../../store'
import { GEMINI_RECOGNITION_MODELS } from '../../aiModels'
import { THEME_MODE_OPTIONS } from '../../themeMode'
import { useAppDialog } from '../../hooks/useAppDialog'
import { Button } from '../ui/button'
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '../ui/form'
import { Input } from '../ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../ui/select'
import { settingsConfigSchema, type SettingsConfigFormValues } from './settingsConfigSchema'

const SettingsConfigSection: React.FC = () => {
  const {
    secretKey,
    language,
    recognitionModel,
    themeMode,
    setSecretKey,
    setLanguage,
    setRecognitionModel,
    setThemeMode,
  } = useUserStore()
  const { dialogNode, showAlert } = useAppDialog()
  const form = useForm<SettingsConfigFormValues>({
    resolver: zodResolver(settingsConfigSchema),
    defaultValues: {
      language: settingsConfigSchema.shape.language.safeParse(language).success ? language as SettingsConfigFormValues['language'] : 'en',
      secretKey,
      recognitionModel,
      themeMode,
    },
  })

  React.useEffect(() => {
    form.reset({
      language: settingsConfigSchema.shape.language.safeParse(language).success ? language as SettingsConfigFormValues['language'] : 'en',
      secretKey,
      recognitionModel,
      themeMode,
    })
  }, [form, language, recognitionModel, secretKey, themeMode])

  const handleSave = (values: SettingsConfigFormValues) => {
    setLanguage(values.language)
    setSecretKey(values.secretKey)
    setRecognitionModel(values.recognitionModel)
    setThemeMode(values.themeMode)
    void showAlert({
      title: 'Settings saved',
      message: 'Your language, theme, model, and API key settings are updated.',
      variant: 'success',
    })
  }

  return (
    <>
      <Form {...form}>
        <form data-test-id="settings-form" onSubmit={form.handleSubmit(handleSave)} className="space-y-4">
          <FormField
            control={form.control}
            name="language"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Language</FormLabel>
                <Select value={field.value} onValueChange={field.onChange}>
                  <FormControl>
                    <SelectTrigger
                      data-test-id="settings-language-select"
                      data-selected-value={field.value}
                      className="theme-input mt-1 block w-full rounded-md p-2 sm:text-sm"
                      onBlur={field.onBlur}
                    >
                      <SelectValue />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    <SelectItem value="en" data-option-value="en">English</SelectItem>
                    <SelectItem value="lv" data-option-value="lv">Latvian</SelectItem>
                    <SelectItem value="ru" data-option-value="ru">Russian</SelectItem>
                  </SelectContent>
                </Select>
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="recognitionModel"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Recognition Model</FormLabel>
                <Select value={field.value} onValueChange={field.onChange}>
                  <FormControl>
                    <SelectTrigger
                      data-test-id="settings-model-select"
                      data-selected-value={field.value}
                      className="theme-input mt-1 block w-full rounded-md p-2 sm:text-sm"
                      onBlur={field.onBlur}
                    >
                      <SelectValue />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    {GEMINI_RECOGNITION_MODELS.map((modelOption) => (
                      <SelectItem key={modelOption.value} value={modelOption.value} data-option-value={modelOption.value}>
                        {modelOption.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="themeMode"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Theme</FormLabel>
                <Select value={field.value} onValueChange={field.onChange}>
                  <FormControl>
                    <SelectTrigger
                      data-test-id="settings-theme-select"
                      data-selected-value={field.value}
                      className="theme-input mt-1 block w-full rounded-md p-2 sm:text-sm"
                      onBlur={field.onBlur}
                    >
                      <SelectValue />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    {THEME_MODE_OPTIONS.map((themeOption) => (
                      <SelectItem key={themeOption.value} value={themeOption.value} data-option-value={themeOption.value}>
                        {themeOption.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormDescription>
                  System follows your device appearance. Light and dark override it for the app.
                </FormDescription>
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="secretKey"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Gemini Secret Key</FormLabel>
                <FormControl>
                  <Input
                    {...field}
                    type="password"
                    data-test-id="settings-secret-key-input"
                    placeholder="Enter your API key"
                    className="theme-input mt-1 block w-full rounded-md p-2 sm:text-sm"
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />

          <Button
            type="submit"
            data-test-id="settings-save-button"
            className="w-full rounded-md px-4 py-2 font-medium"
          >
            Save Settings
          </Button>
        </form>
      </Form>
      {dialogNode}
    </>
  )
}

export default SettingsConfigSection
