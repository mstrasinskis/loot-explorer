import React from 'react'
import {
  getUsageHistoryEventLabel,
  normalizeUsageHistory,
  removeUsageHistoryEntryAt,
  USAGE_HISTORY_EVENT_TYPES,
  validateUsageHistory,
  type UsageHistoryEntry,
  type UsageHistoryEventType,
} from '../usageHistory'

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
        <button
          type="button"
          data-test-id={`${testIdPrefix}-usage-history-add-button`}
          onClick={openModal}
          className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-black uppercase tracking-wide text-white transition hover:bg-slate-700 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white"
        >
          Add Entry
        </button>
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
              <button
                type="button"
                data-test-id={`${testIdPrefix}-usage-history-remove-${index + 1}`}
                aria-label={`Remove ${getUsageHistoryEventLabel(eventType)} entry`}
                onClick={() => onChange(removeUsageHistoryEntryAt(normalizedHistory, index))}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white text-slate-500 shadow-sm transition hover:bg-red-50 hover:text-red-600 dark:bg-slate-950 dark:text-slate-400 dark:hover:bg-red-950/50 dark:hover:text-red-300"
              >
                x
              </button>
            </div>
          ))}
        </div>
      )}

      {isModalOpen && (
        <div
          className="fixed inset-0 z-[70] flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm"
          onClick={() => setIsModalOpen(false)}
        >
          <div className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl dark:bg-slate-950" onClick={(event) => event.stopPropagation()}>
            <h3 className="theme-heading text-lg font-black">Add Usage Entry</h3>
            <p className="theme-muted-text mt-2 text-sm font-medium">
              Ensure state validity: a pause cannot be added while already paused, and a resume cannot be added while active. The timeline must always alternate chronologically.
            </p>

            <div className="mt-5 space-y-4">
              <label className="block space-y-2">
                <span className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Date and Time</span>
                <input
                  type="datetime-local"
                  data-test-id={`${testIdPrefix}-usage-history-modal-timestamp`}
                  value={draftTimestamp}
                  onChange={(event) => setDraftTimestamp(event.target.value)}
                  className="theme-input-soft w-full rounded-2xl p-4 text-sm font-bold"
                />
              </label>

              <label className="block space-y-2">
                <span className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Type</span>
                <select
                  data-test-id={`${testIdPrefix}-usage-history-modal-type`}
                  value={draftEventType}
                  onChange={(event) => setDraftEventType(event.target.value as UsageHistoryEventType)}
                  className="theme-input-soft w-full rounded-2xl p-4 text-sm font-bold"
                >
                  {USAGE_HISTORY_EVENT_TYPES.map((eventType) => (
                    <option key={eventType} value={eventType}>{getUsageHistoryEventLabel(eventType)}</option>
                  ))}
                </select>
              </label>

              {draftError && (
                <p data-test-id={`${testIdPrefix}-usage-history-modal-error`} className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200">
                  {draftError}
                </p>
              )}
            </div>

            <div className="mt-6 flex gap-3">
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="theme-button-secondary flex-1 rounded-xl px-4 py-3 text-sm font-bold"
              >
                Cancel
              </button>
              <button
                type="button"
                data-test-id={`${testIdPrefix}-usage-history-modal-add`}
                onClick={addEntry}
                className="flex-1 rounded-xl bg-blue-600 px-4 py-3 text-sm font-bold text-white transition hover:bg-blue-700"
              >
                Add Entry
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default UsageHistoryEditor
