import React, { useState } from 'react'
import { useUserStore } from '../store'
import { GEMINI_RECOGNITION_MODELS, type RecognitionModel } from '../aiModels'
import { THEME_MODE_OPTIONS, type ThemeMode } from '../themeMode'
import { useAppDialog } from '../hooks/useAppDialog'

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
        <div>
          <label className='block text-sm font-medium text-gray-700 dark:text-slate-300'>Language</label>
          <select
            value={localLanguage}
            onChange={(event) => setLocalLanguage(event.target.value)}
            data-test-id='settings-language-select'
            className='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
          >
            <option value='en'>English</option>
            <option value='lv'>Latvian</option>
            <option value='ru'>Russian</option>
          </select>
        </div>

        <div>
          <label className='block text-sm font-medium text-gray-700 dark:text-slate-300'>Recognition Model</label>
          <select
            value={localRecognitionModel}
            onChange={(event) => setLocalRecognitionModel(event.target.value as RecognitionModel)}
            data-test-id='settings-model-select'
            className='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
          >
            {GEMINI_RECOGNITION_MODELS.map((model) => (
              <option key={model.value} value={model.value}>
                {model.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className='block text-sm font-medium text-gray-700 dark:text-slate-300'>Theme</label>
          <select
            value={localThemeMode}
            onChange={(event) => setLocalThemeMode(event.target.value as ThemeMode)}
            data-test-id='settings-theme-select'
            className='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
          >
            {THEME_MODE_OPTIONS.map((mode) => (
              <option key={mode.value} value={mode.value}>
                {mode.label}
              </option>
            ))}
          </select>
          <p className='mt-1 text-xs text-gray-500 dark:text-slate-400'>
            System follows your device appearance. Light and dark override it for the app.
          </p>
        </div>

        <div>
          <label className='block text-sm font-medium text-gray-700 dark:text-slate-300'>Gemini Secret Key</label>
          <input
            type='password'
            value={localKey}
            onChange={(event) => setLocalKey(event.target.value)}
            data-test-id='settings-secret-key-input'
            placeholder='Enter your API key'
            className='theme-input mt-1 block w-full rounded-md p-2 sm:text-sm'
          />
        </div>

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
