import React, { useCallback, useEffect, useRef, useState } from 'react'
import { db, type Item, type ItemPhoto } from '../db'
import { DEFAULT_ITEM_SIZE, ITEM_SIZES } from '../itemSize'
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from '../itemPurchaseDate'

const ITEM_SIZE_SET: ReadonlySet<string> = new Set(ITEM_SIZES)

type DbStats = {
  usedBytes: number
  quotaBytes: number | null
}

type ExportPayload = {
  schemaVersion: number
  exportedAt: string
  data: Record<string, unknown[]>
}

type ImportedItemCandidate = Partial<Item> & {
  id?: string
  creationTime?: number
  photo?: unknown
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

type SettingsStorageSectionProps = {
  refreshSignal: number
  onImportCompleted?: () => void
  onBusyChange?: (isBusy: boolean) => void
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

const SettingsStorageSection: React.FC<SettingsStorageSectionProps> = ({
  refreshSignal,
  onImportCompleted,
  onBusyChange,
}) => {
  const [isExporting, setIsExporting] = useState(false)
  const [isImporting, setIsImporting] = useState(false)
  const [transferStatus, setTransferStatus] = useState('')
  const [transferError, setTransferError] = useState('')
  const [dbStats, setDbStats] = useState<DbStats>({ usedBytes: 0, quotaBytes: null })
  const [isStatsLoading, setIsStatsLoading] = useState(true)
  const [statsError, setStatsError] = useState('')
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
  }, [refreshDbStats, refreshSignal])

  useEffect(() => {
    onBusyChange?.(isExporting || isImporting)
  }, [isExporting, isImporting, onBusyChange])

  const handleExport = async () => {
    try {
      setTransferError('')
      setTransferStatus('Collecting indexedDB data...')
      setIsExporting(true)

      const tableData = await collectTableData()

      setTransferStatus('Compressing JSON (GZIP)...')
      const exportPayload: ExportPayload = {
        schemaVersion: 2,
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
        ? (importedTables.items as ImportedItemCandidate[]).flatMap((item) => {
          if (typeof item.id !== 'string' || item.id.trim() === '' || typeof item.creationTime !== 'number') {
            return []
          }

          return [{
            id: item.id,
            creationTime: item.creationTime,
            lastEditedTime: typeof item.lastEditedTime === 'number' ? item.lastEditedTime : item.creationTime,
            name: typeof item.name === 'string' ? item.name : '',
            owner: (typeof item.owner === 'string' && item.owner.trim() !== '') ? item.owner : 'me',
            description: typeof item.description === 'string' ? item.description : '',
            size: (typeof item.size === 'string' && ITEM_SIZE_SET.has(item.size)) ? item.size : DEFAULT_ITEM_SIZE,
            tags: Array.isArray(item.tags) ? item.tags.filter((tag): tag is string => typeof tag === 'string') : [],
            color: typeof item.color === 'string' ? item.color : '',
            material: typeof item.material === 'string' ? item.material : '',
            purchaseDate: typeof item.purchaseDate === 'number' ? item.purchaseDate : Date.now(),
            purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
            isPresent: item.isPresent === true,
            purchasePrice: item.isPresent === true
              ? 0
              : typeof item.purchasePrice === 'number'
                ? item.purchasePrice
                : 0,
            weight: typeof item.weight === 'number' ? item.weight : undefined,
          }]
        })
        : []
      const importedItemPhotos = Array.isArray(importedTables.itemPhotos)
        ? (importedTables.itemPhotos as ItemPhoto[]).flatMap((itemPhoto) => {
          if (typeof itemPhoto?.itemId !== 'string' || typeof itemPhoto.photo !== 'string') {
            return []
          }

          return [{
            itemId: itemPhoto.itemId,
            photo: itemPhoto.photo,
            updatedAt: typeof itemPhoto.updatedAt === 'number' ? itemPhoto.updatedAt : Date.now(),
          }]
        })
        : (importedTables.items as ImportedItemCandidate[] | undefined)?.flatMap((item) => {
          if (typeof item?.id !== 'string' || typeof item.photo !== 'string' || item.photo.trim() === '') {
            return []
          }

          return [{
            itemId: item.id,
            photo: item.photo,
            updatedAt: Date.now(),
          }]
        }) ?? []

      setTransferStatus('Importing data into indexedDB...')
      await db.transaction('rw', db.tables, async () => {
        for (const table of db.tables) {
          const importedRows = importedTables[table.name]

          if (table.name === 'items') {
            await db.items.clear()
            await db.items.bulkPut(importedItems)
            continue
          }

          if (table.name === 'itemPhotos') {
            await db.itemPhotos.clear()
            if (importedItemPhotos.length > 0) {
              await db.itemPhotos.bulkPut(importedItemPhotos)
            }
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
      onImportCompleted?.()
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

  return (
    <div className='mt-6 space-y-3 border-t border-slate-200 pt-6 dark:border-slate-800'>
      <h3 className='text-sm font-semibold text-slate-700 dark:text-slate-300'>Storage</h3>
      <div className='space-y-1'>
        <div
          data-test-id='settings-db-usage-bar'
          title={usageTooltip}
          className='relative h-8 overflow-hidden rounded-md border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-950'
        >
          <div
            className='absolute inset-y-0 left-0 bg-blue-200 dark:bg-blue-900'
            style={{ width: `${barFillPercent}%` }}
          />
          <div className='absolute inset-0 flex items-center justify-center px-2'>
            <span className='font-mono text-[11px] font-semibold tracking-tight text-slate-700 dark:text-slate-200'>{usageBarText}</span>
          </div>
        </div>
      </div>

      {statsError && (
        <div data-test-id='settings-db-stats-error' className='rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300'>
          {statsError}
        </div>
      )}

      <div className='grid grid-cols-2 gap-3'>
        <button
          type='button'
          onClick={handleExport}
          disabled={isExporting || isImporting}
          data-test-id='settings-export-button'
          className='rounded-md bg-slate-800 px-4 py-2 font-medium text-white transition-colors hover:bg-slate-900 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white'
        >
          {isExporting ? 'Exporting...' : 'Export'}
        </button>
        <button
          type='button'
          onClick={handleStartImport}
          disabled={isImporting || isExporting}
          data-test-id='settings-import-button'
          className='bg-emerald-600 text-white py-2 px-4 rounded-md hover:bg-emerald-700 transition-colors font-medium disabled:opacity-50'
        >
          {isImporting ? 'Importing...' : 'Import'}
        </button>
      </div>

      <input
        ref={importInputRef}
        type='file'
        accept='.gz,application/gzip'
        data-test-id='settings-import-input'
        onChange={handleImportFileSelected}
        className='hidden'
      />

      {(isExporting || isImporting || transferStatus) && (
        <div className='flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300'>
          {(isExporting || isImporting) && <span className='h-3 w-3 animate-spin rounded-full border-2 border-slate-400 border-t-transparent dark:border-slate-500'></span>}
          <span data-test-id='settings-transfer-status'>{transferStatus || 'Working...'}</span>
        </div>
      )}

      {transferError && (
        <div data-test-id='settings-transfer-error' className='rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300'>
          {transferError}
        </div>
      )}
    </div>
  )
}

export default SettingsStorageSection
