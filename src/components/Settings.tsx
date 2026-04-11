import React, { useState } from 'react'
import { useUserStore } from '../store'

const Settings: React.FC = () => {
  const { secretKey, language, setSecretKey, setLanguage } = useUserStore()
  const [localKey, setLocalKey] = useState(secretKey)

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    setSecretKey(localKey)
    alert('Settings saved!')
  }

  return (
    <div className="max-w-md mx-auto bg-white p-6 rounded-xl shadow-md">
      <h2 className="text-xl font-bold mb-4">Settings</h2>
      <form onSubmit={handleSave} className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-700">Language</label>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2"
          >
            <option value="en">English</option>
            <option value="lv">Latvian</option>
            <option value="ru">Russian</option>
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700">Gemini Secret Key</label>
          <input
            type="password"
            value={localKey}
            onChange={(e) => setLocalKey(e.target.value)}
            placeholder="Enter your API key"
            className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2"
          />
        </div>
        <button
          type="submit"
          className="w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 transition-colors font-medium"
        >
          Save Settings
        </button>
      </form>
    </div>
  )
}

export default Settings
