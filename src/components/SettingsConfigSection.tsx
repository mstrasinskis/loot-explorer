import React, { useState } from 'react'
import { useUserStore } from '../store'
import { GEMINI_RECOGNITION_MODELS, type RecognitionModel } from '../aiModels'
import { HOME_ITEM_VIEW_MODES, type HomeItemViewMode } from '../homeItemViewMode'

const SettingsConfigSection: React.FC = () => {
  const {
    secretKey,
    language,
    recognitionModel,
    homeItemViewMode,
    setSecretKey,
    setLanguage,
    setRecognitionModel,
    setHomeItemViewMode,
  } = useUserStore()
  const [localLanguage, setLocalLanguage] = useState(language)
  const [localKey, setLocalKey] = useState(secretKey)
  const [localRecognitionModel, setLocalRecognitionModel] = useState<RecognitionModel>(recognitionModel)
  const [localHomeItemViewMode, setLocalHomeItemViewMode] = useState<HomeItemViewMode>(homeItemViewMode)

  const handleSave = (event: React.FormEvent) => {
    event.preventDefault()
    setLanguage(localLanguage)
    setSecretKey(localKey)
    setRecognitionModel(localRecognitionModel)
    setHomeItemViewMode(localHomeItemViewMode)
    alert('Settings saved!')
  }

  return (
    <form data-test-id='settings-form' onSubmit={handleSave} className='space-y-4'>
      <div>
        <label className='block text-sm font-medium text-gray-700'>Language</label>
        <select
          value={localLanguage}
          onChange={(event) => setLocalLanguage(event.target.value)}
          data-test-id='settings-language-select'
          className='mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2'
        >
          <option value='en'>English</option>
          <option value='lv'>Latvian</option>
          <option value='ru'>Russian</option>
        </select>
      </div>

      <div>
        <label className='block text-sm font-medium text-gray-700'>Recognition Model</label>
        <select
          value={localRecognitionModel}
          onChange={(event) => setLocalRecognitionModel(event.target.value as RecognitionModel)}
          data-test-id='settings-model-select'
          className='mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2'
        >
          {GEMINI_RECOGNITION_MODELS.map((model) => (
            <option key={model.value} value={model.value}>
              {model.label}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className='block text-sm font-medium text-gray-700'>Home Item View</label>
        <select
          value={localHomeItemViewMode}
          onChange={(event) => setLocalHomeItemViewMode(event.target.value as HomeItemViewMode)}
          data-test-id='settings-home-view-select'
          className='mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2'
        >
          {HOME_ITEM_VIEW_MODES.map((mode) => (
            <option key={mode.value} value={mode.value}>
              {mode.label}
            </option>
          ))}
        </select>
        <p className='mt-1 text-xs text-gray-500'>
          Compact shows only photo, color, and name. Auto uses compact on small screens and standard on larger screens.
        </p>
      </div>

      <div>
        <label className='block text-sm font-medium text-gray-700'>Gemini Secret Key</label>
        <input
          type='password'
          value={localKey}
          onChange={(event) => setLocalKey(event.target.value)}
          data-test-id='settings-secret-key-input'
          placeholder='Enter your API key'
          className='mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2'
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
  )
}

export default SettingsConfigSection
