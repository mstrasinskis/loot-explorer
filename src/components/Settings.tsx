import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useUserStore } from '../store'
import { db, type Item } from '../db'

type ExportPayload = {
  schemaVersion: number
  exportedAt: string
  data: Record<string, unknown[]>
}

type DbStats = {
  usedBytes: number
  quotaBytes: number | null
}

type SaveFilePickerOptions = {
  suggestedName?: string
  types?: Array<{
    description: string
    accept: Record<string, string[]>
  }>
}

type WritableFileLike = {
  write: (data: Blob) => Promise<void>
  close: () => Promise<void>
}

type SaveFileHandleLike = {
  createWritable: () => Promise<WritableFileLike>
}

type SaveFilePickerCapableWindow = Window & {
  showSaveFilePicker?: (options?: SaveFilePickerOptions) => Promise<SaveFileHandleLike>
}

type StorageEstimateWithDetails = StorageEstimate & {
  usageDetails?: Record<string, unknown>
}

const utf8Encoder = new TextEncoder()
const generateItemId = (): string => (
  typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
)

const pad2 = (value: number): string => value.toString().padStart(2, '0')

const buildExportFileName = (): string => {
  const now = new Date()
  const datePart = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`
  const timePart = `${pad2(now.getHours())}-${pad2(now.getMinutes())}`
  return `Saccus app ${datePart} ${timePart}.gz`
}

const formatBytes = (bytes: number): string => {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
  return `${Math.round(bytes / 1024)} KB`
}

const clampPercent = (value: number): number => Math.max(0, Math.min(100, value))

const buildUsageBarText = (usagePercent: number | null): string => {
  if (usagePercent === null) return '—'

  const normalizedPercent = clampPercent(usagePercent)
  return `${normalizedPercent.toFixed(1)}%`
}

const collectTableData = async (): Promise<Record<string, unknown[]>> => {
  const tableData: Record<string, unknown[]> = {}
  for (const table of db.tables) {
    tableData[table.name] = await table.toArray()
  }
  return tableData
}

const computeFallbackUsedBytes = (tableData: Record<string, unknown[]>): number => {
  return utf8Encoder.encode(JSON.stringify(tableData)).length
}

const compressJsonToGzipBlob = async (payload: ExportPayload): Promise<Blob> => {
  const json = JSON.stringify(payload)
  const compressedStream = new Blob([json], { type: 'application/json' })
    .stream()
    .pipeThrough(new CompressionStream('gzip'))
  return new Response(compressedStream).blob()
}

const decompressGzipToJsonText = async (file: File): Promise<string> => {
  const decompressedStream = file.stream().pipeThrough(new DecompressionStream('gzip'))
  return new Response(decompressedStream).text()
}

const parseImportedTables = (payload: unknown): Record<string, unknown[]> => {
  if (typeof payload !== 'object' || payload === null) {
    throw new Error('Invalid file content')
  }

  const candidate = payload as { data?: unknown; items?: unknown }
  const source = (candidate.data && typeof candidate.data === 'object')
    ? candidate.data as Record<string, unknown>
    : candidate as Record<string, unknown>

  if (!source || typeof source !== 'object') {
    throw new Error('Invalid data format')
  }

  const tables: Record<string, unknown[]> = {}
  for (const [name, rows] of Object.entries(source)) {
    if (Array.isArray(rows)) {
      tables[name] = rows
    }
  }

  if (Object.keys(tables).length === 0) {
    throw new Error('No importable table data found')
  }

  return tables
}

const Settings: React.FC = () => {
  const { secretKey, language, setSecretKey, setLanguage } = useUserStore()
  const [localLanguage, setLocalLanguage] = useState(language)
  const [localKey, setLocalKey] = useState(secretKey)
  const [isExporting, setIsExporting] = useState(false)
  const [isImporting, setIsImporting] = useState(false)
  const [transferStatus, setTransferStatus] = useState('')
  const [transferError, setTransferError] = useState('')
  const [dbStats, setDbStats] = useState<DbStats>({ usedBytes: 0, quotaBytes: null })
  const [isStatsLoading, setIsStatsLoading] = useState(true)
  const [statsError, setStatsError] = useState('')
  const [duplicateCount, setDuplicateCount] = useState('1')
  const [isDevProcessing, setIsDevProcessing] = useState(false)
  const [devStatus, setDevStatus] = useState('')
  const [devError, setDevError] = useState('')
  const importInputRef = useRef<HTMLInputElement>(null)

  const refreshDbStats = useCallback(async () => {
    try {
      setStatsError('')
      setIsStatsLoading(true)
      const tableData = await collectTableData()
      const fallbackUsedBytes = computeFallbackUsedBytes(tableData)

      let usedBytes = fallbackUsedBytes
      let quotaBytes: number | null = null
      if (typeof navigator.storage?.estimate === 'function') {
        const estimate = await navigator.storage.estimate() as StorageEstimateWithDetails
        const usageDetails = estimate.usageDetails
        const indexedDbUsageEntry = usageDetails
          ? Object.entries(usageDetails).find(([key]) => key.toLowerCase() === 'indexeddb')
          : undefined
        const indexedDbUsage = typeof indexedDbUsageEntry?.[1] === 'number'
          ? indexedDbUsageEntry[1]
          : undefined

        if (typeof indexedDbUsage === 'number') {
          usedBytes = indexedDbUsage
        } else if (typeof estimate.usage === 'number') {
          usedBytes = estimate.usage
        }

        quotaBytes = typeof estimate.quota === 'number' ? estimate.quota : null
      }

      setDbStats({ usedBytes, quotaBytes })
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to read indexedDB stats'
      setStatsError(message)
    } finally {
      setIsStatsLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshDbStats()
  }, [refreshDbStats])

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    setLanguage(localLanguage)
    setSecretKey(localKey)
    alert('Settings saved!')
  }

  const handleExport = async () => {
    try {
      setTransferError('')
      setTransferStatus('Collecting indexedDB data...')
      setIsExporting(true)

      const tableData = await collectTableData()

      setTransferStatus('Compressing JSON (GZIP)...')
      const exportPayload: ExportPayload = {
        schemaVersion: 1,
        exportedAt: new Date().toISOString(),
        data: tableData,
      }
      const compressedBlob = await compressJsonToGzipBlob(exportPayload)

      const suggestedName = buildExportFileName()
      setTransferStatus('Opening save dialog...')
      const pickerWindow = window as SaveFilePickerCapableWindow

      if (typeof pickerWindow.showSaveFilePicker === 'function') {
        const fileHandle = await pickerWindow.showSaveFilePicker({
          suggestedName,
          types: [
            {
              description: 'GZIP archive',
              accept: {
                'application/gzip': ['.gz'],
              },
            },
          ],
        })
        const writable = await fileHandle.createWritable()
        await writable.write(compressedBlob)
        await writable.close()
      } else {
        const url = URL.createObjectURL(compressedBlob)
        const link = document.createElement('a')
        link.href = url
        link.download = suggestedName
        link.click()
        URL.revokeObjectURL(url)
      }

      setTransferStatus('Export complete.')
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Export failed'
      setTransferError(message)
      setTransferStatus('')
    } finally {
      setIsExporting(false)
    }
  }

  const handleStartImport = () => {
    setTransferError('')
    importInputRef.current?.click()
  }

  const handleImportFileSelected = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    try {
      setTransferError('')
      setTransferStatus('Reading selected file...')
      setIsImporting(true)

      const jsonText = await decompressGzipToJsonText(file)
      setTransferStatus('Parsing JSON...')
      const parsed = JSON.parse(jsonText)
      const importedTables = parseImportedTables(parsed)

      const importedItems = Array.isArray(importedTables.items)
        ? importedTables.items as Item[]
        : []

      setTransferStatus('Importing data into indexedDB...')
      await db.transaction('rw', db.tables, async () => {
        for (const table of db.tables) {
          const importedRows = importedTables[table.name]

          if (table.name === 'items') {
            await db.items.bulkPut(importedItems)
            continue
          }

          await table.clear()
          if (Array.isArray(importedRows) && importedRows.length > 0) {
            await table.bulkPut(importedRows)
          }
        }
      })

      setTransferStatus(`Import complete. Processed ${importedItems.length} items.`)
      await refreshDbStats()
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Import failed'
      setTransferError(message)
      setTransferStatus('')
    } finally {
      setIsImporting(false)
    }
  }

  const handleDuplicateItems = async () => {
    try {
      const times = Number.parseInt(duplicateCount, 10)
      if (!Number.isFinite(times) || times < 1) {
        throw new Error('Duplicate count must be at least 1.')
      }

      setDevError('')
      setDevStatus('Duplicating items...')
      setIsDevProcessing(true)

      const sourceItems = await db.items.toArray()
      if (sourceItems.length === 0) {
        setDevStatus('No items to duplicate.')
        return
      }

      const duplicates: Item[] = []
      let offset = 0
      const baseTime = Date.now()
      for (const sourceItem of sourceItems) {
        for (let i = 0; i < times; i += 1) {
          offset += 1
          duplicates.push({
            ...sourceItem,
            id: generateItemId(),
            creationTime: baseTime + offset,
          })
        }
      }

      await db.items.bulkAdd(duplicates)
      setDevStatus(`Duplicated ${sourceItems.length} item(s) ${times}x. Added ${duplicates.length} item(s).`)
      await refreshDbStats()
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to duplicate items.'
      setDevError(message)
      setDevStatus('')
    } finally {
      setIsDevProcessing(false)
    }
  }

  const handleClearItems = async () => {
    try {
      setDevError('')
      setDevStatus('Clearing items...')
      setIsDevProcessing(true)

      await db.items.clear()
      setDevStatus('Cleared all items.')
      await refreshDbStats()
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to clear items.'
      setDevError(message)
      setDevStatus('')
    } finally {
      setIsDevProcessing(false)
    }
  }

  const usagePercentValue = (dbStats.quotaBytes !== null && dbStats.quotaBytes > 0)
    ? (dbStats.usedBytes / dbStats.quotaBytes) * 100
    : null
  const barFillPercent = usagePercentValue === null ? 0 : clampPercent(usagePercentValue)
  const usageBarText = isStatsLoading ? 'Loading...' : buildUsageBarText(usagePercentValue)
  const usageTooltip = isStatsLoading
    ? 'Loading IndexedDB usage details...'
    : `IndexedDB usage: ${formatBytes(dbStats.usedBytes)} of ${dbStats.quotaBytes !== null ? formatBytes(dbStats.quotaBytes) : 'unknown quota'}`

  return (
    <div data-test-id="settings-form-container" className="max-w-md mx-auto bg-white p-6 rounded-xl shadow-md">
      <h2 className="text-xl font-bold mb-4">Settings</h2>
      <form data-test-id="settings-form" onSubmit={handleSave} className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-700">Language</label>
          <select
            value={localLanguage}
            onChange={(e) => setLocalLanguage(e.target.value)}
            data-test-id="settings-language-select"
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
            data-test-id="settings-secret-key-input"
            placeholder="Enter your API key"
            className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm border p-2"
          />
        </div>
        <button
          type="submit"
          data-test-id="settings-save-button"
          className="w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 transition-colors font-medium disabled:opacity-50"
          disabled={isExporting || isImporting}
        >
          Save Settings
        </button>
      </form>

      <div className="mt-6 pt-6 border-t border-slate-200 space-y-3">
        <div className="space-y-1">
          <div
            data-test-id="settings-db-usage-bar"
            title={usageTooltip}
            className="relative h-8 rounded-md border border-slate-200 bg-slate-50 overflow-hidden"
          >
            <div
              className="absolute inset-y-0 left-0 bg-blue-200"
              style={{ width: `${barFillPercent}%` }}
            />
            <div className="absolute inset-0 flex items-center justify-center px-2">
              <span className="text-[11px] font-semibold text-slate-700 font-mono tracking-tight">{usageBarText}</span>
            </div>
          </div>
          <p data-test-id="settings-db-used-size" className="text-[11px] font-light text-slate-500">
            {isStatsLoading ? 'Loading...' : `${formatBytes(dbStats.usedBytes)} / ${dbStats.quotaBytes !== null ? formatBytes(dbStats.quotaBytes) : 'Unknown quota'}`}
          </p>
        </div>

        {statsError && (
          <div data-test-id="settings-db-stats-error" className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
            {statsError}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={handleExport}
            disabled={isExporting || isImporting}
            data-test-id="settings-export-button"
            className="bg-slate-800 text-white py-2 px-4 rounded-md hover:bg-slate-900 transition-colors font-medium disabled:opacity-50"
          >
            {isExporting ? 'Exporting...' : 'Export'}
          </button>
          <button
            type="button"
            onClick={handleStartImport}
            disabled={isImporting || isExporting}
            data-test-id="settings-import-button"
            className="bg-emerald-600 text-white py-2 px-4 rounded-md hover:bg-emerald-700 transition-colors font-medium disabled:opacity-50"
          >
            {isImporting ? 'Importing...' : 'Import'}
          </button>
        </div>

        <input
          ref={importInputRef}
          type="file"
          accept=".gz,application/gzip"
          data-test-id="settings-import-input"
          onChange={handleImportFileSelected}
          className="hidden"
        />

        {(isExporting || isImporting || transferStatus) && (
          <div className="text-sm text-slate-600 bg-slate-50 border border-slate-200 rounded-md px-3 py-2 flex items-center gap-2">
            {(isExporting || isImporting) && <span className="w-3 h-3 border-2 border-slate-400 border-t-transparent rounded-full animate-spin"></span>}
            <span data-test-id="settings-transfer-status">{transferStatus || 'Working...'}</span>
          </div>
        )}

        {transferError && (
          <div data-test-id="settings-transfer-error" className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
            {transferError}
          </div>
        )}
      </div>

      <div data-test-id="settings-dev-tools-section" className="mt-6 pt-6 border-t border-slate-200 space-y-3">
        <h3 className="text-sm font-semibold text-slate-700">Dev Tools</h3>

        <div className="space-y-2">
          <label className="block text-xs font-medium text-slate-600">Duplicate items</label>
          <div className="flex gap-2">
            <input
              type="number"
              min={1}
              step={1}
              value={duplicateCount}
              onChange={(e) => setDuplicateCount(e.target.value)}
              data-test-id="settings-duplicate-count-input"
              className="w-28 rounded-md border-slate-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2 text-sm"
            />
            <button
              type="button"
              onClick={handleDuplicateItems}
              disabled={isDevProcessing || isImporting || isExporting}
              data-test-id="settings-duplicate-items-button"
              className="flex-1 bg-amber-600 text-white py-2 px-3 rounded-md hover:bg-amber-700 transition-colors font-medium disabled:opacity-50"
            >
              {isDevProcessing ? 'Processing...' : 'Duplicate Items'}
            </button>
          </div>
        </div>

        <button
          type="button"
          onClick={handleClearItems}
          disabled={isDevProcessing || isImporting || isExporting}
          data-test-id="settings-clear-items-button"
          className="w-full bg-red-600 text-white py-2 px-4 rounded-md hover:bg-red-700 transition-colors font-medium disabled:opacity-50"
        >
          {isDevProcessing ? 'Processing...' : 'Clear Items'}
        </button>

        {(isDevProcessing || devStatus) && (
          <div className="text-sm text-slate-600 bg-slate-50 border border-slate-200 rounded-md px-3 py-2 flex items-center gap-2">
            {isDevProcessing && <span className="w-3 h-3 border-2 border-slate-400 border-t-transparent rounded-full animate-spin"></span>}
            <span data-test-id="settings-dev-status">{devStatus || 'Working...'}</span>
          </div>
        )}

        {devError && (
          <div data-test-id="settings-dev-error" className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
            {devError}
          </div>
        )}
      </div>
    </div>
  )
}

export default Settings
