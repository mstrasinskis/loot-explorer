import type React from 'react';
import { useEffect, useRef, useState } from 'react';
import Composer from '../../components/app/Composer';
import LoadError from '../../components/app/LoadError';
import { SegmentedControl } from '../../components/fields/SegmentedControl';
import { Button } from '../../components/ui/button';
import { useCatalog } from './catalog';
import { formatDay } from './dates';
import DeclutteringTarget from './DeclutteringTarget';
import DeclutteringTurnCard from './DeclutteringTurnCard';
import {
  MAX_MESSAGE_LENGTH,
  type SessionOutcome,
  useCloseSession,
  useSendMessage,
  useSession,
} from './sessionsApi';
import { useTrials } from './trialsApi';

/** The trials the session offers, in days. */
const TRIAL_DAYS = [
  { value: '14', label: '14 d' },
  { value: '30', label: '30 d' },
  { value: '90', label: '90 d' },
] as const;

type TrialDays = (typeof TRIAL_DAYS)[number]['value'];

// The line that acknowledges the person's decision.
const OUTCOME_LINES: Record<SessionOutcome, string> = {
  keep: 'You keep it. Decluttering leaves it alone until you edit it.',
  skip: 'Skipped for now. Decluttering leaves it alone for thirty days.',
};

type DeclutteringSessionProps = {
  sessionId: string;
};

/**
 * A decluttering session beside its item: the thread of the person's messages and the agent's
 * turns, and until the session is closed, the trial's length with *Live without it*, which asks
 * the agent for the trial as the person's message, the two decisions, and the composer. Once the
 * item is in a trial, the trial's line stands in for them, with *Close session*. The opening
 * message is the app's, so the thread starts with the agent's first turn.
 */
const DeclutteringSession: React.FC<DeclutteringSessionProps> = ({ sessionId }) => {
  const session = useSession(sessionId);
  const send = useSendMessage(sessionId);
  const close = useCloseSession(sessionId);
  const trials = useTrials();
  const [draft, setDraft] = useState('');
  const [days, setDays] = useState<TrialDays>('14');
  const endRef = useRef<HTMLDivElement>(null);
  const { itemsById, loaded } = useCatalog();
  const messageCount = session.data?.messages.length ?? 0;
  const status = session.data?.status;

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn arrives, a request starts, the catalog fills in the names, or the session closes
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [messageCount, send.isPending, loaded, status]);

  if (session.isPending) {
    return (
      <div
        data-test-id="decluttering-session-loading"
        role="status"
        className="flex flex-1 flex-col gap-6 px-6 pt-2 pb-6 lg:px-8"
      >
        <span className="sr-only">Loading…</span>
        <div className="h-8 w-2/3 animate-pulse rounded-full bg-muted" />
        <div className="h-32 animate-pulse rounded-2xl bg-muted" />
      </div>
    );
  }
  if (session.isError) {
    return (
      <div className="flex-1 px-6 pt-2 pb-6 lg:px-8">
        <LoadError
          error={session.error}
          message="The session could not be loaded."
          onRetry={() => session.refetch()}
          testId="decluttering-session-error"
        />
      </div>
    );
  }
  const { target, messages, outcome } = session.data;
  const open = status === 'open';
  const item = itemsById.get(target.itemId);
  // The trial on the item, once the agent started one
  const trial = trials.data?.find((candidate) => candidate.itemId === target.itemId);
  const busy = send.isPending || close.isPending;

  const sendText = (text: string) => {
    if (text === '' || send.isPending || !open) return;
    setDraft('');
    send.mutate(text);
  };

  return (
    <DeclutteringTarget target={target}>
      <div className="flex flex-1 flex-col gap-6 px-6 pt-2 pb-6">
        <ol className="flex flex-col gap-6">
          {messages.map((message, index) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: the messages only grow at the end
            <li key={index} className="flex flex-col gap-6">
              {index > 0 && (
                <div
                  data-test-id="decluttering-session-message-user"
                  className="ml-auto max-w-4/5 rounded-3xl bg-muted px-4 py-2 whitespace-pre-wrap"
                >
                  {message.text}
                </div>
              )}
              <DeclutteringTurnCard
                turn={message.turn}
                costCents={message.usage?.costCents ?? null}
                itemsById={itemsById}
              />
            </li>
          ))}
          {(send.isPending || send.isError) && send.variables !== undefined && (
            <li className="flex flex-col gap-6">
              <div
                data-test-id="decluttering-session-message-user"
                className="ml-auto max-w-4/5 rounded-3xl bg-muted px-4 py-2 whitespace-pre-wrap"
              >
                {send.variables}
              </div>
              {send.isPending ? (
                <p
                  data-test-id="decluttering-session-progress"
                  role="status"
                  className="animate-pulse text-muted-foreground"
                >
                  Thinking… this can take up to two minutes.
                </p>
              ) : (
                <LoadError
                  error={send.error}
                  message={send.error.message}
                  onRetry={() => send.mutate(send.variables)}
                  testId="decluttering-session-send-error"
                />
              )}
            </li>
          )}
        </ol>
        {open ? (
          <div className="flex flex-col gap-4">
            {trial === undefined ? (
              <>
                {item !== undefined && (
                  <div className="flex flex-wrap items-center gap-3">
                    <SegmentedControl
                      value={days}
                      onChange={setDays}
                      options={TRIAL_DAYS}
                      testIdPrefix="decluttering-trial-days"
                    />
                    <Button
                      type="button"
                      variant="heather"
                      disabled={busy}
                      onClick={() => sendText(`Try living without ${item.name} for ${days} days.`)}
                      data-test-id="decluttering-trial-button"
                      className="flex-1"
                    >
                      {/* One text, so the button's gap stays out of it. */}
                      <span>
                        Live without it<span className="max-lg:sr-only"> for {days} days</span>
                      </span>
                    </Button>
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-3">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={busy}
                    onClick={() => close.mutate('keep')}
                    data-test-id="decluttering-session-keep-button"
                  >
                    {close.isPending && close.variables === 'keep' ? 'Closing…' : 'Keep it'}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={busy}
                    onClick={() => close.mutate('skip')}
                    data-test-id="decluttering-session-skip-button"
                  >
                    {close.isPending && close.variables === 'skip' ? 'Closing…' : 'Skip for now'}
                  </Button>
                </div>
              </>
            ) : (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <p
                  data-test-id="decluttering-session-trial-running"
                  className="text-muted-foreground"
                >
                  Living without it until {formatDay(trial.endsOn)}.
                </p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={busy}
                  onClick={() => close.mutate(null)}
                  data-test-id="decluttering-session-close-button"
                >
                  {close.isPending ? 'Closing…' : 'Close session'}
                </Button>
              </div>
            )}
            {close.error !== null && (
              <p
                role="alert"
                data-test-id="decluttering-session-close-error"
                className="text-sm text-destructive"
              >
                The session could not be closed. Try again.
              </p>
            )}
          </div>
        ) : (
          <p data-test-id="decluttering-session-closed" className="text-muted-foreground">
            {outcome === null ? 'This session is closed.' : OUTCOME_LINES[outcome]}
          </p>
        )}
      </div>
      {open && (
        <Composer
          value={draft}
          onChange={setDraft}
          onSend={() => sendText(draft.trim())}
          disabled={send.isPending}
          label="Your message"
          placeholder="Answer or ask about it…"
          maxLength={MAX_MESSAGE_LENGTH}
          // The trial's button holds the heather action, until the trial runs.
          sendVariant={trial === undefined && item !== undefined ? 'default' : 'heather'}
          inputTestId="decluttering-session-input"
          sendTestId="decluttering-session-send"
          className="sticky bottom-0 bg-background px-6 pb-4 lg:pb-6"
        />
      )}
      <div ref={endRef} />
    </DeclutteringTarget>
  );
};

export default DeclutteringSession;
