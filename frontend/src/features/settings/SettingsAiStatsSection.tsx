import type React from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';
import LoadError from '../../components/app/LoadError';
import { formatTokenCount } from '../../utils/formatUtils';
import { formatAiCost } from '../../utils/aiUtils';

type UsageResponse = components['schemas']['UsageResponse'];

const pad2 = (value: number): string => value.toString().padStart(2, '0');

const formatDate = (timestamp: number): string => {
  const date = new Date(timestamp);
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
};

type UsageStatsProps = {
  usage: UsageResponse;
};

const UsageStats: React.FC<UsageStatsProps> = ({ usage }) => {
  if (usage.requestCount === 0) {
    return (
      <p
        data-test-id="settings-ai-date-range"
        className="text-[11px] font-light text-slate-500 dark:text-slate-400"
      >
        No AI requests yet.
      </p>
    );
  }

  const dateRangeText = `${formatDate(usage.firstRequestAt ?? 0)} - ${formatDate(usage.lastRequestAt ?? 0)}`;
  const totalTokensText = formatTokenCount(usage.totalTokens);
  const totalCostText = formatAiCost(usage.totalCents);
  const averageTokensText = formatTokenCount(usage.totalTokens / usage.requestCount);
  const averageCostText = formatAiCost(usage.totalCents / usage.requestCount);

  return (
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
  );
};

const SettingsAiStatsSection: React.FC = () => {
  const {
    data: usage,
    error,
    isError,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: ['usage'],
    queryFn: () => apiRequest<UsageResponse>('/api/usage'),
  });

  return (
    <div data-test-id="settings-ai-section" className="space-y-4">
      <p className="theme-subtle-text pt-2 text-xs font-black uppercase tracking-widest">
        Statistics
      </p>

      <div className="space-y-3">
        {usage ? (
          <UsageStats usage={usage} />
        ) : isError && !isFetching ? (
          <LoadError
            error={error}
            message="Couldn't load the AI statistics."
            onRetry={() => void refetch()}
            testId="settings-ai-stats-error"
          />
        ) : (
          <p className="text-sm text-slate-500 dark:text-slate-400">Loading...</p>
        )}
      </div>
    </div>
  );
};

export default SettingsAiStatsSection;
