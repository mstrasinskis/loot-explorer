import React from 'react'
import {
  getUsageHistoryEventLabel,
  normalizeUsageHistory,
  removeUsageHistoryEntryAt,
  USAGE_HISTORY_EVENT_TYPES,
  validateUsageHistory,
  type UsageHistoryEntry,
  type UsageHistoryEventType,
} from '../../usageHistory'
import { SelectField } from '../fields/SelectField'
import { TextField } from '../fields/TextField'
import { Button } from '../ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from '../ui/dialog'

type UsageHistoryEditorProps = {
  usageHistory: UsageHistoryEntry[]
  onChange: (usageHistory: UsageHistoryEntry[]) => void
  testIdPrefix: string
  error?: string | null
}

const toDateTimeInputValue = (timestamp: number): string => {
  const date = new Date(timestamp)
  const localDate = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return localDate.toISOString().slice(0, 16)
}

const parseDateTimeInputValue = (value: string): number => {
  const timestamp = new Date(value).getTime()
  return Number.isFinite(timestamp) ? timestamp : Date.now()
}

const UsageHistoryEditor: React.FC<UsageHistoryEditorProps> = ({
  usageHistory,
  onChange,
  testIdPrefix,
  error,
}) => {
  const normalizedHistory = normalizeUsageHistory(usageHistory)
  const [isModalOpen, setIsModalOpen] = React.useState(false)
  const [draftTimestamp, setDraftTimestamp] = React.useState(() => toDateTimeInputValue(Date.now()))
  const [draftEventType, setDraftEventType] = React.useState<UsageHistoryEventType>('pause')
  const [draftError, setDraftError] = React.useState<string | null>(null)

  const openModal = () => {
    setDraftTimestamp(toDateTimeInputValue(Date.now()))
    setDraftEventType('pause')
    setDraftError(null)
    setIsModalOpen(true)
  }

  const addEntry = () => {
    const nextHistory = normalizeUsageHistory([
      ...normalizedHistory,
      [parseDateTimeInputValue(draftTimestamp), draftEventType],
    ])
    const validation = validateUsageHistory(nextHistory)
    if (!validation.isValid) {
      setDraftError(validation.message)
      return
    }

    onChange(nextHistory)
    setIsModalOpen(false)
  }

  return (
    <div data-test-id={`${testIdPrefix}-usage-history-section`} className="space-y-3 rounded-3xl border border-slate-100 p-4 dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="theme-heading text-sm font-black uppercase tracking-widest">Usage History</h3>
          <p className="theme-muted-text mt-1 text-xs font-medium">
            Pauses stop projected AUF usage. Single-use entries count only while paused.
          </p>
        </div>
        <Button
          type="button"
          data-test-id={`${testIdPrefix}-usage-history-add-button`}
          onClick={openModal}
          className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-black uppercase tracking-wide text-white transition hover:bg-slate-700 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white"
        >
          Add Entry
        </Button>
      </div>

      {error && (
        <p data-test-id={`${testIdPrefix}-usage-history-error`} className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200">
          {error}
        </p>
      )}

      {normalizedHistory.length === 0 ? (
        <p data-test-id={`${testIdPrefix}-usage-history-empty`} className="theme-muted-text rounded-2xl bg-slate-50 px-4 py-3 text-sm font-semibold dark:bg-slate-900">
          No usage history yet.
        </p>
      ) : (
        <div className="space-y-2">
          {normalizedHistory.map(([timestamp, eventType], index) => (
            <div
              key={`${timestamp}-${eventType}-${index}`}
              data-test-id={`${testIdPrefix}-usage-history-entry-${index + 1}`}
              className="flex items-center justify-between gap-3 rounded-2xl bg-slate-50 px-4 py-3 dark:bg-slate-900"
            >
              <div className="min-w-0">
                <p className="theme-heading text-sm font-bold">{getUsageHistoryEventLabel(eventType)}</p>
                <p className="theme-muted-text text-xs font-semibold">{new Date(timestamp).toLocaleString()}</p>
              </div>
              <Button
                type="button"
                variant="ghost"
                data-test-id={`${testIdPrefix}-usage-history-remove-${index + 1}`}
                aria-label={`Remove ${getUsageHistoryEventLabel(eventType)} entry`}
                onClick={() => onChange(removeUsageHistoryEntryAt(normalizedHistory, index))}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white text-slate-500 shadow-sm transition hover:bg-red-50 hover:text-red-600 dark:bg-slate-950 dark:text-slate-400 dark:hover:bg-red-950/50 dark:hover:text-red-300"
              >
                x
              </Button>
            </div>
          ))}
        </div>
      )}

      <Dialog open={isModalOpen} onOpenChange={setIsModalOpen}>
        <DialogContent
          showCloseButton={false}
          overlayProps={{
            className: 'z-[70] bg-black/40 backdrop-blur-sm',
          }}
          className="z-[71] w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl dark:bg-slate-950"
        >
            <DialogTitle className="theme-heading text-lg font-black">Add Usage Entry</DialogTitle>
            <DialogDescription className="theme-muted-text mt-2 text-sm font-medium">
              Ensure state validity: a pause cannot be added while already paused, and a resume cannot be added while active. The timeline must always alternate chronologically.
            </DialogDescription>

            <div className="mt-5 space-y-4">
              <TextField
                label="Date and Time"
                labelClassName="theme-subtle-text block text-xs font-black uppercase tracking-widest"
                className="block space-y-2"
                type="datetime-local"
                testId={`${testIdPrefix}-usage-history-modal-timestamp`}
                value={draftTimestamp}
                onChange={setDraftTimestamp}
                controlClassName="theme-input-soft w-full rounded-2xl p-4 text-sm font-bold"
              />

              <SelectField
                label="Type"
                labelClassName="theme-subtle-text block text-xs font-black uppercase tracking-widest"
                className="block space-y-2"
                testId={`${testIdPrefix}-usage-history-modal-type`}
                value={draftEventType}
                onChange={setDraftEventType}
                options={USAGE_HISTORY_EVENT_TYPES.map((eventType) => ({
                  value: eventType,
                  label: getUsageHistoryEventLabel(eventType),
                }))}
                controlClassName="theme-input-soft w-full rounded-2xl p-4 text-sm font-bold"
              />

              {draftError && (
                <p data-test-id={`${testIdPrefix}-usage-history-modal-error`} className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200">
                  {draftError}
                </p>
              )}
            </div>

            <DialogFooter className="mt-6 flex-row gap-3">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setIsModalOpen(false)}
                className="theme-button-secondary flex-1 rounded-xl px-4 py-3 text-sm font-bold"
              >
                Cancel
              </Button>
              <Button
                type="button"
                data-test-id={`${testIdPrefix}-usage-history-modal-add`}
                onClick={addEntry}
                className="flex-1 rounded-xl bg-blue-600 px-4 py-3 text-sm font-bold text-white transition hover:bg-blue-700"
              >
                Add Entry
              </Button>
            </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default UsageHistoryEditor
