import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useUserStore } from '../store'
import { db, type AiRequestMeta, type Item } from '../db'
import SettingsDevTools from './SettingsDevTools'
import { formatTokenCount } from '../utils/formatUtils'

type ExportPayload = {
  schemaVersion: number
  exportedAt: string
  data: Record<string, unknown[]>
}

type DbStats = {
  usedBytes: number
  quotaBytes: number | null
}

type AiStats = {
  fromTimestamp: number | null
  toTimestamp: number | null
  requestsCount: number
  totalTokens: number
  totalCents: number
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
  if (usagePercent === null) return ``

  const normalizedPercent = clampPercent(usagePercent)
  return `${normalizedPercent.toFixed(1)}%`
}

const getFiniteNumber = (value: unknown): number => {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

const getRequestTokens = (tokens: AiRequestMeta['tokens']): number => {
  if (!tokens) return 0

  const total = getFiniteNumber(tokens.totalTokenCount)
  if (total > 0) return total

  const prompt = getFiniteNumber(tokens.promptTokenCount)
  const cached = getFiniteNumber(tokens.cachedContentTokenCount)
  const output = getFiniteNumber(tokens.candidatesTokenCount)
  return prompt + cached + output
}

const formatDate = (timestamp: number): string => {
  const date = new Date(timestamp)
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}

const formatCurrencty = (cents: number): string => {
  if (Math.abs(cents) >= 100) {
    return `${(cents / 100).toFixed(2)} EUR`
  }

  return `${cents.toFixed(4)} ct`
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
  const [aiStats, setAiStats] = useState<AiStats>({
    fromTimestamp: null,
    toTimestamp: null,
    requestsCount: 0,
    totalTokens: 0,
    totalCents: 0,
  })
  const [isAiStatsLoading, setIsAiStatsLoading] = useState(true)
  const [aiStatsError, setAiStatsError] = useState('')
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

  const refreshAiStats = useCallback(async () => {
    try {
      setAiStatsError('')
      setIsAiStatsLoading(true)

      const requests = await db['ai-requests'].orderBy('timestamp').toArray()
      if (requests.length === 0) {
        setAiStats({
          fromTimestamp: null,
          toTimestamp: null,
          requestsCount: 0,
          totalTokens: 0,
          totalCents: 0,
        })
        return
      }

      const totalTokens = requests.reduce((sum, request) => sum + getRequestTokens(request.tokens), 0)
      const totalCents = requests.reduce((sum, request) => sum + getFiniteNumber(request.cents), 0)

      setAiStats({
        fromTimestamp: requests[0].timestamp,
        toTimestamp: requests[requests.length - 1].timestamp,
        requestsCount: requests.length,
        totalTokens,
        totalCents,
      })
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to read AI request stats'
      setAiStatsError(message)
    } finally {
      setIsAiStatsLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshDbStats()
    void refreshAiStats()
  }, [refreshDbStats, refreshAiStats])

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
      await Promise.all([refreshDbStats(), refreshAiStats()])
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Import failed'
      setTransferError(message)
      setTransferStatus('')
    } finally {
      setIsImporting(false)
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
  const averageRequestTokens = aiStats.requestsCount > 0 ? aiStats.totalTokens / aiStats.requestsCount : 0
  const averageRequestCents = aiStats.requestsCount > 0 ? aiStats.totalCents / aiStats.requestsCount : 0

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
        <h3 className="text-sm font-semibold text-slate-700">Storage</h3>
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

      <div data-test-id="settings-ai-section" className="mt-6 pt-6 border-t border-slate-200 space-y-3">
        <h3 className="text-sm font-semibold text-slate-700">AI</h3>

        {isAiStatsLoading ? (
          <p className="text-sm text-slate-500">Loading...</p>
        ) : aiStats.requestsCount === 0 ? (
          <p data-test-id="settings-ai-date-range" className="text-[11px] font-light text-slate-500">
            No AI requests yet.
          </p>
        ) : (
          <>
            <p data-test-id="settings-ai-date-range" className="text-[11px] font-light text-slate-500">
              {formatDate(aiStats.fromTimestamp ?? 0)} - {formatDate(aiStats.toTimestamp ?? 0)}
            </p>
            <div className="grid grid-cols-2 gap-3">
              <div className="py-2">
                <p className="text-xs font-semibold text-slate-700">Total</p>
                <p data-test-id="settings-ai-total-tokens" className="text-sm text-slate-800">
                  {formatTokenCount(aiStats.totalTokens)}
                </p>
                <p data-test-id="settings-ai-total-cost" className="text-sm text-slate-800">
                  {formatCurrencty(aiStats.totalCents)}
                </p>
              </div>
              <div className="py-2">
                <p className="text-xs font-semibold text-slate-700">Average</p>
                <p data-test-id="settings-ai-average-tokens" className="text-sm text-slate-800">
                  {formatTokenCount(averageRequestTokens)}
                </p>
                <p data-test-id="settings-ai-average-cost" className="text-sm text-slate-800">
                  {formatCurrencty(averageRequestCents)}
                </p>
              </div>
            </div>
          </>
        )}

        {aiStatsError && (
          <div data-test-id="settings-ai-stats-error" className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
            {aiStatsError}
          </div>
        )}
      </div>

      <SettingsDevTools
        disabled={isImporting || isExporting}
        onDataChanged={refreshDbStats}
      />
    </div>
  )
}

export default Settings
