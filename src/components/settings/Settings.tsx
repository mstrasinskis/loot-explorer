import React, { useCallback, useState } from 'react'
import SettingsDevTools from './SettingsDevTools'
import SettingsConfigSection from './SettingsConfigSection'
import SettingsStorageSection from './SettingsStorageSection'
import SettingsAiStatsSection from './SettingsAiStatsSection'

const Settings: React.FC = () => {
  const [storageRefreshSignal, setStorageRefreshSignal] = useState(0)
  const [aiRefreshSignal, setAiRefreshSignal] = useState(0)
  const [isStorageBusy, setIsStorageBusy] = useState(false)

  const triggerStorageRefresh = useCallback(() => {
    setStorageRefreshSignal((value) => value + 1)
  }, [])

  const triggerAiRefresh = useCallback(() => {
    setAiRefreshSignal((value) => value + 1)
  }, [])

  return (
    <div data-test-id='settings-form-container' className='theme-surface w-full rounded-3xl p-6 shadow-xl md:p-8'>
      <h2 className='theme-heading mb-6 text-2xl font-black tracking-tight'>Settings</h2>

      <SettingsConfigSection />

      <SettingsStorageSection
        refreshSignal={storageRefreshSignal}
        onImportCompleted={triggerAiRefresh}
        onBusyChange={setIsStorageBusy}
      />

      <SettingsAiStatsSection refreshSignal={aiRefreshSignal} />

      <SettingsDevTools
        disabled={isStorageBusy}
        onDataChanged={triggerStorageRefresh}
      />
    </div>
  )
}

export default Settings
