import React, { useState } from 'react'
import { useUserStore } from '../../store'
import { GEMINI_RECOGNITION_MODELS, type RecognitionModel } from '../../aiModels'
import { THEME_MODE_OPTIONS, type ThemeMode } from '../../themeMode'
import { useAppDialog } from '../../hooks/useAppDialog'
import { SelectField } from '../fields/SelectField'
import { TextField } from '../fields/TextField'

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
  const [localLanguage, setLocalLanguage] = useState(language)
  const [localKey, setLocalKey] = useState(secretKey)
  const [localRecognitionModel, setLocalRecognitionModel] = useState<RecognitionModel>(recognitionModel)
  const [localThemeMode, setLocalThemeMode] = useState<ThemeMode>(themeMode)
  const { dialogNode, showAlert } = useAppDialog()

  const handleSave = (event: React.FormEvent) => {
    event.preventDefault()
    setLanguage(localLanguage)
    setSecretKey(localKey)
    setRecognitionModel(localRecognitionModel)
    setThemeMode(localThemeMode)
    void showAlert({
      title: 'Settings saved',
      message: 'Your language, theme, model, and API key settings are updated.',
      variant: 'success',
    })
  }

  return (
    <>
      <form data-test-id='settings-form' onSubmit={handleSave} className='space-y-4'>
        <SelectField
          label='Language'
          value={localLanguage}
          onChange={setLocalLanguage}
          options={[
            { value: 'en', label: 'English' },
            { value: 'lv', label: 'Latvian' },
            { value: 'ru', label: 'Russian' },
          ]}
          testId='settings-language-select'
          controlClassName='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
        />

        <SelectField
          label='Recognition Model'
          value={localRecognitionModel}
          onChange={setLocalRecognitionModel}
          options={GEMINI_RECOGNITION_MODELS}
          testId='settings-model-select'
          controlClassName='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
        />

        <SelectField
          label='Theme'
          value={localThemeMode}
          onChange={setLocalThemeMode}
          options={THEME_MODE_OPTIONS}
          description='System follows your device appearance. Light and dark override it for the app.'
          descriptionClassName='mt-1 text-xs text-gray-500 dark:text-slate-400'
          testId='settings-theme-select'
          controlClassName='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
        />

        <TextField
          label='Gemini Secret Key'
          type='password'
          value={localKey}
          onChange={setLocalKey}
          testId='settings-secret-key-input'
          placeholder='Enter your API key'
          controlClassName='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
        />

        <button
          type='submit'
          data-test-id='settings-save-button'
          className='w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 transition-colors font-medium disabled:opacity-50'
        >
          Save Settings
        </button>
      </form>
      {dialogNode}
    </>
  )
}

export default SettingsConfigSection
