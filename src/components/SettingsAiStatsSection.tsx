import React, { useCallback, useEffect, useState } from 'react'
import { db, type AiRequestMeta } from '../db'
import { formatTokenCount } from '../utils/formatUtils'

type AiStats = {
  fromTimestamp: number | null
  toTimestamp: number | null
  requestsCount: number
  totalTokens: number
  totalCents: number
}

type SettingsAiStatsSectionProps = {
  refreshSignal: number
}

const pad2 = (value: number): string => value.toString().padStart(2, '0')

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

const SettingsAiStatsSection: React.FC<SettingsAiStatsSectionProps> = ({ refreshSignal }) => {
  const [aiStats, setAiStats] = useState<AiStats>({
    fromTimestamp: null,
    toTimestamp: null,
    requestsCount: 0,
    totalTokens: 0,
    totalCents: 0,
  })
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')

  const refreshAiStats = useCallback(async () => {
    try {
      setError('')
      setIsLoading(true)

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
    } catch (statsError) {
      const message = statsError instanceof Error ? statsError.message : 'Failed to read AI request stats'
      setError(message)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshAiStats()
  }, [refreshAiStats, refreshSignal])

  const averageRequestTokens = aiStats.requestsCount > 0 ? aiStats.totalTokens / aiStats.requestsCount : 0
  const averageRequestCents = aiStats.requestsCount > 0 ? aiStats.totalCents / aiStats.requestsCount : 0
  const dateRangeText = `${formatDate(aiStats.fromTimestamp ?? 0)} - ${formatDate(aiStats.toTimestamp ?? 0)}`
  const totalTokensText = formatTokenCount(aiStats.totalTokens)
  const totalCostText = formatCurrencty(aiStats.totalCents)
  const averageTokensText = formatTokenCount(averageRequestTokens)
  const averageCostText = formatCurrencty(averageRequestCents)

  return (
    <div data-test-id='settings-ai-section' className='mt-6 pt-6 border-t border-slate-200 space-y-3'>
      <h3 className='text-sm font-semibold text-slate-700'>AI</h3>

      {isLoading ? (
        <p className='text-sm text-slate-500'>Loading...</p>
      ) : aiStats.requestsCount === 0 ? (
        <p data-test-id='settings-ai-date-range' className='text-[11px] font-light text-slate-500'>
          No AI requests yet.
        </p>
      ) : (
        <>
          <p data-test-id='settings-ai-date-range' className='text-[11px] font-light text-slate-500'>
            {dateRangeText}
          </p>
          <div className='grid grid-cols-2 gap-3'>
            <div className='py-2'>
              <p className='text-xs font-semibold text-slate-700'>Total</p>
              <p data-test-id='settings-ai-total-tokens' className='text-sm text-slate-800'>
                {totalTokensText}
              </p>
              <p data-test-id='settings-ai-total-cost' className='text-sm text-slate-800'>
                {totalCostText}
              </p>
            </div>
            <div className='py-2'>
              <p className='text-xs font-semibold text-slate-700'>Average</p>
              <p data-test-id='settings-ai-average-tokens' className='text-sm text-slate-800'>
                {averageTokensText}
              </p>
              <p data-test-id='settings-ai-average-cost' className='text-sm text-slate-800'>
                {averageCostText}
              </p>
            </div>
          </div>
        </>
      )}

      {error && (
        <div data-test-id='settings-ai-stats-error' className='text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2'>
          {error}
        </div>
      )}
    </div>
  )
}

export default SettingsAiStatsSection
