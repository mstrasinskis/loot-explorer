import type React from 'react';
import { useEffect, useRef, useState } from 'react';
import Composer from '../../components/app/Composer';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import DeclutteringGroupDetail from './DeclutteringGroupDetail';
import DeclutteringTurnCard from './DeclutteringTurnCard';
import { useCatalog } from './groups';
import { MAX_MESSAGE_LENGTH, useCloseSession, useSendMessage, useSession } from './sessionsApi';

type DeclutteringSessionProps = {
  sessionId: string;
};

/**
 * A decluttering session beside its group: the thread of the person's messages and the agent's
 * turns, and the composer, until the session is closed. The opening message is the app's, so the
 * thread starts with the agent's first turn.
 */
const DeclutteringSession: React.FC<DeclutteringSessionProps> = ({ sessionId }) => {
  const session = useSession(sessionId);
  const send = useSendMessage(sessionId);
  const close = useCloseSession();
  const [draft, setDraft] = useState('');
  const endRef = useRef<HTMLDivElement>(null);
  const { itemsById, loaded } = useCatalog();
  const messageCount = session.data?.messages.length ?? 0;

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn arrives, a request starts, or the catalog fills in the candidates' cards
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [messageCount, send.isPending, loaded]);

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
  const { group, status, messages } = session.data;
  const open = status === 'open';
  // The candidate cards of the latest turn hold the heather action, Live without it.
  const offersTrial = open && (messages.at(-1)?.turn.candidates.length ?? 0) > 0;

  const sendText = (text: string) => {
    if (text === '' || send.isPending || !open) return;
    setDraft('');
    send.mutate(text);
  };

  return (
    <DeclutteringGroupDetail group={group}>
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
                onSend={open && index === messages.length - 1 ? sendText : undefined}
                disabled={send.isPending}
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
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={close.isPending || send.isPending}
              onClick={() => close.mutate(sessionId)}
              data-test-id="decluttering-session-close"
            >
              {close.isPending ? 'Closing…' : 'Close session'}
            </Button>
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
            This session is closed.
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
          placeholder="Answer or ask about these things…"
          maxLength={MAX_MESSAGE_LENGTH}
          sendVariant={offersTrial ? 'default' : 'heather'}
          inputTestId="decluttering-session-input"
          sendTestId="decluttering-session-send"
          className="sticky bottom-0 bg-background px-6 pb-4 lg:pb-6"
        />
      )}
      <div ref={endRef} />
    </DeclutteringGroupDetail>
  );
};

export default DeclutteringSession;
