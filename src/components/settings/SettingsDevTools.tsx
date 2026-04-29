import React, { useState } from 'react'
import { db, type Item, type ItemPhoto } from '../../db'
import { clearAllItemData, getAllItemPhotos, getAllItems } from '../../itemStore'
import { TextField } from '../fields/TextField'
import { Button } from '../ui/button'

type SettingsDevToolsProps = {
  disabled?: boolean
  onDataChanged?: () => Promise<void> | void
}

const generateItemId = (): string => (
  typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
)

const SettingsDevTools: React.FC<SettingsDevToolsProps> = ({ disabled = false, onDataChanged }) => {
  const [duplicateCount, setDuplicateCount] = useState('1')
  const [isDevProcessing, setIsDevProcessing] = useState(false)
  const [devStatus, setDevStatus] = useState('')
  const [devError, setDevError] = useState('')

  const handleDuplicateItems = async () => {
    try {
      const times = Number.parseInt(duplicateCount, 10)
      if (!Number.isFinite(times) || times < 1) {
        throw new Error('Duplicate count must be at least 1.')
      }

      setDevError('')
      setDevStatus('Duplicating items...')
      setIsDevProcessing(true)

      const sourceItems = await getAllItems()
      if (sourceItems.length === 0) {
        setDevStatus('No items to duplicate.')
        return
      }
      const sourcePhotos = await getAllItemPhotos()
      const photoByItemId = new Map(
        sourcePhotos
          .filter((photoRecord): photoRecord is ItemPhoto => photoRecord !== undefined)
          .map((photoRecord) => [photoRecord.itemId, photoRecord])
      )

      const duplicates: Item[] = []
      const duplicatePhotos: ItemPhoto[] = []
      let offset = 0
      const baseTime = Date.now()
      for (const sourceItem of sourceItems) {
        for (let i = 0; i < times; i += 1) {
          offset += 1
          const duplicatedId = generateItemId()
          duplicates.push({
            ...sourceItem,
            id: duplicatedId,
            creationTime: baseTime + offset,
            lastEditedTime: baseTime + offset,
          })
          const photoRecord = photoByItemId.get(sourceItem.id)
          if (photoRecord) {
            duplicatePhotos.push({
              itemId: duplicatedId,
              photo: photoRecord.photo,
              thumbnail: photoRecord.thumbnail,
              updatedAt: baseTime + offset,
            })
          }
        }
      }

      await db.transaction('rw', db.items, db.itemPhotos, async () => {
        await db.items.bulkAdd(duplicates)
        if (duplicatePhotos.length > 0) {
          await db.itemPhotos.bulkAdd(duplicatePhotos)
        }
      })
      setDevStatus(`Duplicated ${sourceItems.length} item(s) ${times}x. Added ${duplicates.length} item(s).`)
      if (onDataChanged) {
        await onDataChanged()
      }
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

      await clearAllItemData()
      setDevStatus('Cleared all items.')
      if (onDataChanged) {
        await onDataChanged()
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to clear items.'
      setDevError(message)
      setDevStatus('')
    } finally {
      setIsDevProcessing(false)
    }
  }

  const isDisabled = isDevProcessing || disabled

  return (
    <div data-test-id="settings-dev-tools-section" className="mt-6 space-y-3 border-t border-slate-200 pt-6 dark:border-slate-800">
      <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300">Dev Tools</h3>

      <div className="space-y-2">
        <div className="flex gap-2">
          <TextField
            type="number"
            min={1}
            step={1}
            value={duplicateCount}
            onChange={setDuplicateCount}
            testId="settings-duplicate-count-input"
            controlClassName="theme-input w-28 rounded-md p-2 text-sm"
          />
          <Button
            type="button"
            onClick={handleDuplicateItems}
            disabled={isDisabled}
            data-test-id="settings-duplicate-items-button"
            className="flex-1 bg-amber-600 text-white py-2 px-3 rounded-md hover:bg-amber-700 transition-colors font-medium disabled:opacity-50"
          >
            {isDevProcessing ? 'Processing...' : 'Duplicate Items x Times'}
          </Button>
        </div>
      </div>

      <Button
        type="button"
        variant="destructive"
        onClick={handleClearItems}
        disabled={isDisabled}
        data-test-id="settings-clear-items-button"
        className="w-full bg-red-600 text-white py-2 px-4 rounded-md hover:bg-red-700 transition-colors font-medium disabled:opacity-50"
      >
        {isDevProcessing ? 'Processing...' : 'Clear Items'}
      </Button>

      {(isDevProcessing || devStatus) && (
        <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
          {isDevProcessing && <span className="h-3 w-3 animate-spin rounded-full border-2 border-slate-400 border-t-transparent dark:border-slate-500"></span>}
          <span data-test-id="settings-dev-status">{devStatus || 'Working...'}</span>
        </div>
      )}

      {devError && (
        <div data-test-id="settings-dev-error" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
          {devError}
        </div>
      )}
    </div>
  )
}

export default SettingsDevTools
