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
    <div data-test-id='settings-form-container' className='w-full bg-white p-6 md:p-8 rounded-3xl shadow-xl border border-slate-100'>
      <h2 className='text-2xl font-black text-slate-900 tracking-tight mb-6'>Settings</h2>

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
