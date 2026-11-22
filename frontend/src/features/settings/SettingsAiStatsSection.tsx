import type React from 'react';
import { userMessage } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { CheckboxField } from '../../components/fields/CheckboxField';
import { SegmentedControl, type SegmentedOption } from '../../components/fields/SegmentedControl';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { formatTokenCount } from '../../utils/formatUtils';
import { type ChatMode, useAccount, useSetChatMode } from '../auth/accountApi';
import { type UsageResponse, type UsageTotals, useUsage } from './usageApi';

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

type UsagePartProps = {
  /** The part's name, such as "Dictation" */
  name: string;
  totals: UsageTotals;
  /** The line while the part has no request */
  emptyText: string;
  /** The test IDs' middle, such as `dictation` for `settings-ai-dictation-cost` */
  testId: string;
};

/** A part of the totals, such as what dictation took, with its count, cost and tokens. */
const UsagePart: React.FC<UsagePartProps> = ({ name, totals, emptyText, testId }) =>
  totals.requestCount === 0 ? (
    <p
      data-test-id={`settings-ai-${testId}-summary`}
      className="mt-3 text-sm text-muted-foreground"
    >
      {emptyText}
    </p>
  ) : (
    <>
      <h3
        data-test-id={`settings-ai-${testId}-summary`}
        className="mt-3 text-sm font-normal text-muted-foreground"
      >
        {name} · {requests(totals.requestCount)}
      </h3>
      <StatsGrid
        stats={[
          {
            label: 'Spent',
            value: formatAiCost(totals.totalCents),
            testId: `settings-ai-${testId}-cost`,
          },
          {
            label: 'Tokens',
            value: formatTokenCount(totals.totalTokens),
            testId: `settings-ai-${testId}-tokens`,
          },
        ]}
      />
    </>
  );

type UsageStatsProps = {
  usage: UsageResponse;
};

/**
 * The days of the account's billed requests and their count, then their totals and averages, and
 * the parts of them that dictation and the privacy checks of photos took.
 */
const UsageStats: React.FC<UsageStatsProps> = ({ usage }) => {
  if (usage.requestCount === 0) {
    return (
      <p data-test-id="settings-ai-date-range" className="text-sm text-muted-foreground">
        No AI requests yet.
      </p>
    );
  }

  const { requestCount, totalCents, totalTokens, transcription, privacy } = usage;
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
      <UsagePart
        name="Dictation"
        totals={transcription}
        emptyText="No dictation yet."
        testId="dictation"
      />
      <UsagePart
        name="Privacy checks"
        totals={privacy}
        emptyText="No privacy checks of photos yet."
        testId="privacy"
      />
    </>
  );
};

const CHAT_MODES: SegmentedOption<ChatMode>[] = [
  { value: 'quick', label: 'Quick' },
  { value: 'thorough', label: 'Thorough' },
];

const CHAT_MODE_TEXTS: Record<ChatMode, string> = {
  quick: 'Answers come sooner and cost less.',
  thorough: 'Answers are fuller, but take longer and cost more.',
};

/**
 * The mode of the chat and the Before you buy sessions, which the account keeps for every device,
 * shown only when the server offers a choice: its account then has a mode.
 */
const ChatModeSetting: React.FC = () => {
  const { data: account } = useAccount();
  const setChatMode = useSetChatMode();
  const chatMode = account?.chatMode;
  if (!chatMode) return null;

  // A fieldset lays its legend out apart, so the gaps are margins.
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-2 text-sm font-medium">Answers</legend>
      <SegmentedControl
        value={chatMode}
        onChange={(mode) => {
          if (mode !== chatMode) setChatMode.mutate(mode);
        }}
        options={CHAT_MODES}
        testIdPrefix="settings-chat"
      />
      <p data-test-id="settings-chat-description" className="text-sm text-muted-foreground">
        {CHAT_MODE_TEXTS[chatMode]} For the chat and Before you buy, on all your devices.
      </p>
      {setChatMode.isError && (
        <p role="alert" data-test-id="settings-chat-error" className="text-sm text-destructive">
          {userMessage(setChatMode.error, "Couldn't change how answers are made. Try again.")}
        </p>
      )}
    </fieldset>
  );
};

/**
 * The AI use: the mode of the chats, which the account keeps, the account's statistics, and
 * whether the app shows what each billed request cost under its result, a setting of the device.
 */
const SettingsAiStatsSection: React.FC = () => {
  const { data: usage, error, isError, isFetching, refetch } = useUsage();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const setShowAiCosts = useUserStore((state) => state.setShowAiCosts);

  return (
    <div data-test-id="settings-ai-section" className="flex flex-col gap-6">
      <ChatModeSetting />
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
        description="Under the chat's answers, the sessions' turns, the photo recognitions, the privacy checks of photos, the refresh of the functions and the import of a catalog."
        value={showAiCosts}
        onChange={setShowAiCosts}
        testId="settings-show-ai-costs-checkbox"
      />
    </div>
  );
};

export default SettingsAiStatsSection;
