import type React from 'react';
import LoadError from '../../components/app/LoadError';
import { CheckboxField } from '../../components/fields/CheckboxField';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { formatTokenCount } from '../../utils/formatUtils';
import { type UsageResponse, useUsage } from './usageApi';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

const requests = (count: number): string => `${count} ${count === 1 ? 'request' : 'requests'}`;

type Stat = {
  label: string;
  value: string;
  testId: string;
};

const StatsGrid: React.FC<{ stats: Stat[] }> = ({ stats }) => (
  <dl className="grid grid-cols-2 gap-x-6 gap-y-4">
    {stats.map(({ label, value, testId }) => (
      <div key={label}>
        <dt className="text-sm text-muted-foreground">{label}</dt>
        <dd data-test-id={testId} className="font-heading text-xl font-medium tabular-nums">
          {value}
        </dd>
      </div>
    ))}
  </dl>
);

type UsageStatsProps = {
  usage: UsageResponse;
};

/**
 * The days of the account's billed requests and their count, then their totals and averages, and
 * the part of them that dictation took.
 */
const UsageStats: React.FC<UsageStatsProps> = ({ usage }) => {
  if (usage.requestCount === 0) {
    return (
      <p data-test-id="settings-ai-date-range" className="text-sm text-muted-foreground">
        No AI requests yet.
      </p>
    );
  }

  const { requestCount, totalCents, totalTokens, transcription } = usage;
  const stats = [
    { label: 'Spent', value: formatAiCost(totalCents), testId: 'settings-ai-total-cost' },
    { label: 'Tokens', value: formatTokenCount(totalTokens), testId: 'settings-ai-total-tokens' },
    {
      label: 'Per request',
      value: formatAiCost(totalCents / requestCount),
      testId: 'settings-ai-average-cost',
    },
    {
      label: 'Tokens per request',
      value: formatTokenCount(totalTokens / requestCount),
      testId: 'settings-ai-average-tokens',
    },
  ];

  return (
    <>
      <p data-test-id="settings-ai-date-range" className="text-sm text-muted-foreground">
        {dateFormat.formatRange(usage.firstRequestAt ?? 0, usage.lastRequestAt ?? 0)} ·{' '}
        {requests(requestCount)}
      </p>
      <StatsGrid stats={stats} />
      {transcription.requestCount === 0 ? (
        <p
          data-test-id="settings-ai-dictation-summary"
          className="mt-3 text-sm text-muted-foreground"
        >
          No dictation yet.
        </p>
      ) : (
        <>
          <h3
            data-test-id="settings-ai-dictation-summary"
            className="mt-3 text-sm font-normal text-muted-foreground"
          >
            Dictation · {requests(transcription.requestCount)}
          </h3>
          <StatsGrid
            stats={[
              {
                label: 'Spent',
                value: formatAiCost(transcription.totalCents),
                testId: 'settings-ai-dictation-cost',
              },
              {
                label: 'Tokens',
                value: formatTokenCount(transcription.totalTokens),
                testId: 'settings-ai-dictation-tokens',
              },
            ]}
          />
        </>
      )}
    </>
  );
};

/**
 * The AI use: the account's statistics, and whether the app shows what each billed request cost
 * under its result, a setting of the device.
 */
const SettingsAiStatsSection: React.FC = () => {
  const { data: usage, error, isError, isFetching, refetch } = useUsage();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const setShowAiCosts = useUserStore((state) => state.setShowAiCosts);

  return (
    <div data-test-id="settings-ai-section" className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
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
          <div role="status" className="flex flex-col gap-3">
            <span className="sr-only">Loading…</span>
            <div className="h-5 w-48 animate-pulse rounded-full bg-muted" />
            <div className="h-24 animate-pulse rounded-2xl bg-muted" />
          </div>
        )}
      </div>
      <CheckboxField
        label="Show what each AI request cost"
        description="Under the chat's answers, the sessions' turns, the photo recognitions and the refresh of the functions."
        value={showAiCosts}
        onChange={setShowAiCosts}
        testId="settings-show-ai-costs-checkbox"
      />
    </div>
  );
};

export default SettingsAiStatsSection;
