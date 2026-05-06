import React from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useUserStore } from '../../store'
import { GEMINI_RECOGNITION_MODELS } from '../../aiModels'
import { useAppDialog } from '../../hooks/useAppDialog'
import { Button } from '../ui/button'
import { Form, FormField } from '../ui/form'
import { SelectField } from '../fields/SelectField'
import { TextField } from '../fields/TextField'
import { settingsConfigSchema, type SettingsConfigFormValues } from './settingsConfigSchema'

const LANGUAGE_OPTIONS = [
  { value: 'en' as const, label: 'English' },
  { value: 'lv' as const, label: 'Latvian' },
  { value: 'ru' as const, label: 'Russian' },
]

const SettingsConfigSection: React.FC = () => {
  const { secretKey, language, recognitionModel, setSecretKey, setLanguage, setRecognitionModel } = useUserStore()
  const { dialogNode, showAlert } = useAppDialog()
  const form = useForm<SettingsConfigFormValues>({
    resolver: zodResolver(settingsConfigSchema),
    defaultValues: {
      language: settingsConfigSchema.shape.language.safeParse(language).success ? language as SettingsConfigFormValues['language'] : 'en',
      secretKey,
      recognitionModel,
    },
  })

  React.useEffect(() => {
    form.reset({
      language: settingsConfigSchema.shape.language.safeParse(language).success ? language as SettingsConfigFormValues['language'] : 'en',
      secretKey,
      recognitionModel,
    })
  }, [form, language, recognitionModel, secretKey])

  const handleSave = (values: SettingsConfigFormValues) => {
    setLanguage(values.language)
    setSecretKey(values.secretKey)
    setRecognitionModel(values.recognitionModel)
    void showAlert({
      title: 'Settings saved',
      message: 'Your language, model, and API key settings are updated.',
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
            render={({ field, fieldState }) => (
              <SelectField
                label="Language"
                value={field.value}
                onChange={field.onChange}
                onBlur={field.onBlur}
                options={LANGUAGE_OPTIONS}
                testId="settings-language-select"
                invalid={fieldState.invalid}
                errorMessage={fieldState.error?.message}
              />
            )}
          />

          <FormField
            control={form.control}
            name="recognitionModel"
            render={({ field, fieldState }) => (
              <SelectField
                label="Recognition Model"
                value={field.value}
                onChange={field.onChange}
                onBlur={field.onBlur}
                options={GEMINI_RECOGNITION_MODELS}
                testId="settings-model-select"
                invalid={fieldState.invalid}
                errorMessage={fieldState.error?.message}
              />
            )}
          />

          <FormField
            control={form.control}
            name="secretKey"
            render={({ field, fieldState }) => (
              <TextField
                label="Gemini Secret Key"
                type="password"
                value={field.value}
                onChange={field.onChange}
                onBlur={field.onBlur}
                placeholder="Enter your API key"
                testId="settings-secret-key-input"
                invalid={fieldState.invalid}
                errorMessage={fieldState.error?.message}
              />
            )}
          />

          <Button type="submit" data-test-id="settings-save-button" variant="secondary">
            Save Settings
          </Button>
        </form>
      </Form>
      {dialogNode}
    </>
  )
}

export default SettingsConfigSection
