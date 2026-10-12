import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { Textarea } from '../../components/ui/textarea';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import ItemAvatar from '../inventory/ItemAvatar';
import DeclutteringTurnCard from './DeclutteringTurnCard';
import { MAX_MESSAGE_LENGTH, useCloseSession, useSendMessage, useSession } from './sessionsApi';

type DeclutteringSessionProps = {
  sessionId: string;
};

/**
 * A decluttering session: the group at the top, the thread of the person's messages and the agent's
 * turns, and the composer, until the session is closed. The opening message is the app's, so the
 * thread starts with the agent's first turn.
 */
const DeclutteringSession: React.FC<DeclutteringSessionProps> = ({ sessionId }) => {
  const session = useSession(sessionId);
  const send = useSendMessage(sessionId);
  const close = useCloseSession();
  const [draft, setDraft] = useState('');
  const endRef = useRef<HTMLDivElement>(null);
  const { data: items } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((items ?? []).map((item) => [item.id, item])),
    [items],
  );
  const messageCount = session.data?.messages.length ?? 0;

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn arrives or a request starts
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [messageCount, send.isPending]);

  if (session.isPending) {
    return (
      <p data-test-id="decluttering-session-loading" className="theme-subtle-text text-sm">
        Loading…
      </p>
    );
  }
  if (session.isError) {
    return (
      <LoadError
        error={session.error}
        message="The session could not be loaded."
        onRetry={() => session.refetch()}
        testId="decluttering-session-error"
      />
    );
  }
  const { group, status, messages } = session.data;
  const open = status === 'open';
  const groupItems = group.itemIds.flatMap((id) => itemsById.get(id) ?? []);

  const sendText = (text: string) => {
    if (text === '' || send.isPending || !open) return;
    setDraft('');
    send.mutate(text);
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    sendText(draft.trim());
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      sendText(draft.trim());
    }
  };

  return (
    <>
      <div>
        <h1 className="theme-heading text-2xl font-bold">{group.title}</h1>
        <p className="theme-subtle-text mt-1 text-sm">{group.why}</p>
        {groupItems.length > 0 && (
          <ul data-test-id="decluttering-session-items" className="mt-3 flex flex-wrap gap-2">
            {groupItems.map((item) => (
              <li
                key={item.id}
                className="flex items-center gap-2 rounded-xl border border-border px-3 py-2"
              >
                <ItemAvatar item={item} photo={item.thumbnail} size="default" />
                <span className="text-sm font-medium">{item.name}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <ol className="flex flex-col gap-3">
        {messages.map((message, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: the messages only grow at the end
          <li key={index} className="flex flex-col gap-3">
            {index > 0 && (
              <div
                data-test-id="decluttering-session-message-user"
                className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-2xl bg-primary px-4 py-2 text-primary-foreground"
              >
                {message.text}
              </div>
            )}
            <DeclutteringTurnCard
              turn={message.turn}
              itemsById={itemsById}
              onSend={open && index === messages.length - 1 ? sendText : undefined}
              disabled={send.isPending}
            />
          </li>
        ))}
        {(send.isPending || send.isError) && send.variables !== undefined && (
          <li className="flex flex-col gap-3">
            <div
              data-test-id="decluttering-session-message-user"
              className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-2xl bg-primary px-4 py-2 text-primary-foreground"
            >
              {send.variables}
            </div>
            {send.isPending ? (
              <p
                data-test-id="decluttering-session-progress"
                role="status"
                className="theme-subtle-text animate-pulse text-sm"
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
        <div ref={endRef} />
      </ol>
      {open ? (
        <>
          <form onSubmit={handleSubmit} className="flex items-end gap-2">
            <Textarea
              data-test-id="decluttering-session-input"
              className="field-sizing-content"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              maxLength={MAX_MESSAGE_LENGTH}
              disabled={send.isPending}
              placeholder="Answer, or say what you decide"
              aria-label="Your message"
              rows={2}
            />
            <Button
              type="submit"
              data-test-id="decluttering-session-send"
              disabled={send.isPending || draft.trim() === ''}
            >
              Send
            </Button>
          </form>
          <div className="flex flex-wrap items-center gap-3">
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
        </>
      ) : (
        <p data-test-id="decluttering-session-closed" className="theme-subtle-text text-sm">
          This session is closed.
        </p>
      )}
    </>
  );
};

export default DeclutteringSession;
