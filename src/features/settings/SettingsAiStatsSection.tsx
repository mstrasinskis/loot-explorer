import type React from 'react';
import { useCallback, useEffect, useState } from 'react';
import { db, type AiRequestMeta } from '../../db';
import { formatTokenCount } from '../../utils/formatUtils';
import { formatAiCost } from '../../utils/aiUtils';
import { useUserStore } from '../../store';
import { RECOGNITION_MODELS } from '../../aiModels';
import { SelectField } from '../../components/fields/SelectField';
import { TextField } from '../../components/fields/TextField';

type AiStats = {
  fromTimestamp: number | null;
  toTimestamp: number | null;
  requestsCount: number;
  totalTokens: number;
  totalCents: number;
};

type SettingsAiStatsSectionProps = {
  refreshSignal: number;
};

const pad2 = (value: number): string => value.toString().padStart(2, '0');

const formatDate = (timestamp: number): string => {
  const date = new Date(timestamp);
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
};

const getFiniteNumber = (value: unknown): number => {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
};

const getRequestTokens = (tokens: AiRequestMeta['tokens']): number => {
  if (!tokens) return 0;

  const openRouterTotal = getFiniteNumber(tokens.totalTokens);
  if (openRouterTotal > 0) return openRouterTotal;

  const total = getFiniteNumber(tokens.totalTokenCount);
  if (total > 0) return total;

  const prompt = getFiniteNumber(tokens.promptTokenCount);
  const cached = getFiniteNumber(tokens.cachedContentTokenCount);
  const output = getFiniteNumber(tokens.candidatesTokenCount);
  return prompt + cached + output;
};

const SettingsAiStatsSection: React.FC<SettingsAiStatsSectionProps> = (_props) => {
  const { openRouterApiKey, recognitionModel, setOpenRouterApiKey, setRecognitionModel } =
    useUserStore();
  const [aiStats, setAiStats] = useState<AiStats>({
    fromTimestamp: null,
    toTimestamp: null,
    requestsCount: 0,
    totalTokens: 0,
    totalCents: 0,
  });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  const refreshAiStats = useCallback(async () => {
    try {
      setError('');
      setIsLoading(true);

      const requests = await db['ai-requests'].orderBy('timestamp').toArray();
      if (requests.length === 0) {
        setAiStats({
          fromTimestamp: null,
          toTimestamp: null,
          requestsCount: 0,
          totalTokens: 0,
          totalCents: 0,
        });
        return;
      }

      const totalTokens = requests.reduce(
        (sum, request) => sum + getRequestTokens(request.tokens),
        0,
      );
      const totalCents = requests.reduce((sum, request) => sum + getFiniteNumber(request.cents), 0);

      setAiStats({
        fromTimestamp: requests[0].timestamp,
        toTimestamp: requests[requests.length - 1].timestamp,
        requestsCount: requests.length,
        totalTokens,
        totalCents,
      });
    } catch (statsError) {
      const message =
        statsError instanceof Error ? statsError.message : 'Failed to read AI request stats';
      setError(message);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAiStats();
  }, [refreshAiStats]);

  const averageRequestTokens =
    aiStats.requestsCount > 0 ? aiStats.totalTokens / aiStats.requestsCount : 0;
  const averageRequestCents =
    aiStats.requestsCount > 0 ? aiStats.totalCents / aiStats.requestsCount : 0;
  const dateRangeText = `${formatDate(aiStats.fromTimestamp ?? 0)} - ${formatDate(aiStats.toTimestamp ?? 0)}`;
  const totalTokensText = formatTokenCount(aiStats.totalTokens);
  const totalCostText = formatAiCost(aiStats.totalCents);
  const averageTokensText = formatTokenCount(averageRequestTokens);
  const averageCostText = formatAiCost(averageRequestCents);

  return (
    <div data-test-id="settings-ai-section" className="space-y-4">
      <SelectField
        label="Recognition Model"
        value={recognitionModel}
        onChange={(value) => setRecognitionModel(value as typeof recognitionModel)}
        options={RECOGNITION_MODELS}
        testId="settings-model-select"
      />

      <TextField
        label="OpenRouter API Key"
        type="password"
        value={openRouterApiKey}
        onChange={setOpenRouterApiKey}
        placeholder="Enter your OpenRouter API key"
        testId="settings-secret-key-input"
      />

      <p className="theme-subtle-text pt-2 text-xs font-black uppercase tracking-widest">
        Statistics
      </p>

      <div className="space-y-3">
        {isLoading ? (
          <p className="text-sm text-slate-500 dark:text-slate-400">Loading...</p>
        ) : aiStats.requestsCount === 0 ? (
          <p
            data-test-id="settings-ai-date-range"
            className="text-[11px] font-light text-slate-500 dark:text-slate-400"
          >
            No AI requests yet.
          </p>
        ) : (
          <>
            <p
              data-test-id="settings-ai-date-range"
              className="text-[11px] font-light text-slate-500 dark:text-slate-400"
            >
              {dateRangeText}
            </p>
            <div className="grid grid-cols-2 gap-3">
              <div className="py-2">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">Total</p>
                <p
                  data-test-id="settings-ai-total-tokens"
                  className="text-sm text-slate-800 dark:text-slate-100"
                >
                  {totalTokensText}
                </p>
                <p
                  data-test-id="settings-ai-total-cost"
                  className="text-sm text-slate-800 dark:text-slate-100"
                >
                  {totalCostText}
                </p>
              </div>
              <div className="py-2">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">Average</p>
                <p
                  data-test-id="settings-ai-average-tokens"
                  className="text-sm text-slate-800 dark:text-slate-100"
                >
                  {averageTokensText}
                </p>
                <p
                  data-test-id="settings-ai-average-cost"
                  className="text-sm text-slate-800 dark:text-slate-100"
                >
                  {averageCostText}
                </p>
              </div>
            </div>
          </>
        )}

        {error && (
          <div
            data-test-id="settings-ai-stats-error"
            className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
          >
            {error}
          </div>
        )}
      </div>
    </div>
  );
};

export default SettingsAiStatsSection;
