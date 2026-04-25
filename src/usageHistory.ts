import { DEFAULT_ANNUAL_USAGE_FREQUENCY, normalizeAnnualUsageFrequency } from './annualUsageFrequency'

export const USAGE_HISTORY_EVENT_TYPES = ['pause', 'single-use', 'resume'] as const

export type UsageHistoryEventType = (typeof USAGE_HISTORY_EVENT_TYPES)[number]
export type UsageHistoryEntry = [number, UsageHistoryEventType]

type UsageHistoryValidationResult = {
  isValid: boolean
  message: string | null
}

const USAGE_HISTORY_EVENT_TYPE_SET: ReadonlySet<string> = new Set(USAGE_HISTORY_EVENT_TYPES)
const MILLISECONDS_IN_DAY = 24 * 60 * 60 * 1000
const AVERAGE_DAYS_IN_YEAR = 365.25

export const isUsageHistoryEventType = (value: unknown): value is UsageHistoryEventType => (
  typeof value === 'string' && USAGE_HISTORY_EVENT_TYPE_SET.has(value)
)

export const normalizeUsageHistory = (value: unknown): UsageHistoryEntry[] => {
  if (!Array.isArray(value)) {
    return []
  }

  return value
    .flatMap((entry): UsageHistoryEntry[] => {
      if (!Array.isArray(entry) || entry.length !== 2) {
        return []
      }

      const [timestamp, eventType] = entry
      if (typeof timestamp !== 'number' || !Number.isFinite(timestamp) || !isUsageHistoryEventType(eventType)) {
        return []
      }

      return [[timestamp, eventType]]
    })
    .sort((left, right) => left[0] - right[0])
}

export const getUsageHistoryEventLabel = (eventType: UsageHistoryEventType): string => {
  switch (eventType) {
    case 'pause':
      return 'Pause'
    case 'single-use':
      return 'Single Use'
    case 'resume':
      return 'Resume'
    default:
      return 'Unknown'
  }
}

export const isUsagePaused = (usageHistory: unknown): boolean => {
  return normalizeUsageHistory(usageHistory).reduce((isPaused, [, eventType]) => {
    if (eventType === 'pause') return true
    if (eventType === 'resume') return false
    return isPaused
  }, false)
}

export const appendUsageHistoryEntry = (
  usageHistory: unknown,
  eventType: UsageHistoryEventType,
  timestamp: number = Date.now(),
): UsageHistoryEntry[] => normalizeUsageHistory([
  ...normalizeUsageHistory(usageHistory),
  [timestamp, eventType],
])

export const removeUsageHistoryEntryAt = (
  usageHistory: unknown,
  entryIndex: number,
): UsageHistoryEntry[] => {
  const normalizedHistory = normalizeUsageHistory(usageHistory)
  const targetEntry = normalizedHistory[entryIndex]
  if (!targetEntry) {
    return normalizedHistory
  }

  if (targetEntry[1] !== 'pause') {
    return normalizedHistory.filter((_, index) => index !== entryIndex)
  }

  const resumeIndex = normalizedHistory.findIndex(([, eventType], index) => (
    index > entryIndex && eventType === 'resume'
  ))
  const deleteThroughIndex = resumeIndex < 0 ? normalizedHistory.length - 1 : resumeIndex

  return normalizedHistory.filter((_, index) => index < entryIndex || index > deleteThroughIndex)
}

export const validateUsageHistory = (usageHistory: unknown): UsageHistoryValidationResult => {
  let isPaused = false

  for (const [timestamp, eventType] of normalizeUsageHistory(usageHistory)) {
    if (!Number.isFinite(timestamp)) {
      return { isValid: false, message: 'Usage history contains an invalid timestamp.' }
    }

    if (eventType === 'pause') {
      if (isPaused) {
        return { isValid: false, message: 'Usage history cannot contain two pause entries in a row.' }
      }

      isPaused = true
      continue
    }

    if (eventType === 'resume') {
      if (!isPaused) {
        return { isValid: false, message: 'Usage history cannot resume before a pause.' }
      }

      isPaused = false
      continue
    }

    if (!isPaused) {
      return { isValid: false, message: 'Single-use entries can only be logged while usage is paused.' }
    }
  }

  return { isValid: true, message: null }
}

export const calculateExpectedUsesFromUsageHistory = (
  purchaseDate: number,
  annualUsageFrequency: number = DEFAULT_ANNUAL_USAGE_FREQUENCY,
  usageHistory: unknown = [],
  now: number = Date.now(),
): number => {
  const safeNow = Number.isFinite(now) ? now : Date.now()
  const safePurchaseDate = Number.isFinite(purchaseDate) ? purchaseDate : safeNow
  const annualUseCount = AVERAGE_DAYS_IN_YEAR / normalizeAnnualUsageFrequency(annualUsageFrequency)
  const countActiveIntervalUses = (start: number, end: number): number => {
    const activeMilliseconds = Math.max(0, end - start)
    return annualUseCount * (activeMilliseconds / (AVERAGE_DAYS_IN_YEAR * MILLISECONDS_IN_DAY))
  }

  let expectedUses = 0
  let activeStart = safePurchaseDate
  let isPaused = false

  // AUF only applies while the item is active. While paused, explicit
  // single-use entries are counted one by one instead of projecting AUF.
  for (const [timestamp, eventType] of normalizeUsageHistory(usageHistory)) {
    const clampedTimestamp = Math.max(safePurchaseDate, Math.min(timestamp, safeNow))

    if (eventType === 'pause') {
      if (!isPaused) {
        expectedUses += countActiveIntervalUses(activeStart, clampedTimestamp)
        isPaused = true
      }
      continue
    }

    if (eventType === 'resume') {
      if (isPaused) {
        activeStart = clampedTimestamp
        isPaused = false
      }
      continue
    }

    if (isPaused) {
      expectedUses += 1
    }
  }

  if (!isPaused) {
    expectedUses += countActiveIntervalUses(activeStart, safeNow)
  }

  return expectedUses
}
