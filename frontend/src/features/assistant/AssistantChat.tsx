import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { Textarea } from '../../components/ui/textarea';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { routes } from '../../routes';
import { useRunAnalysis } from '../decluttering/declutteringApi';
import {
  type ChatMessage,
  type Conversation,
  type Location,
  MAX_MESSAGE_LENGTH,
  sendMessages,
} from './assistantApi';
import AssistantMessage, { ToolCallLine, type ToolCallRow, type Turn } from './AssistantMessage';
import { LOCATION_FAILED_MESSAGE, readLocation } from './geolocation';

// The turn that carries the person's location, after they agreed to share it.
const USE_MY_LOCATION = 'Use my location';

const toMessages = (turns: Turn[]): ChatMessage[] =>
  turns.map((turn) =>
    turn.role === 'user'
      ? { role: 'user', content: turn.content }
      : { role: 'assistant', content: turn.answer.reply },
  );

/** The chat, the home page. The conversation lives here, and a reload starts a new one. */
const AssistantChat: React.FC = () => {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  // The person's location, once they shared it in this conversation. Every later request carries it.
  const [location, setLocation] = useState<Location | null>(null);
  const [locating, setLocating] = useState(false);
  const [locationNotice, setLocationNotice] = useState<string | null>(null);
  // The tool calls of the run in progress, each shown once it has ended
  const [steps, setSteps] = useState<ToolCallRow[]>([]);
  const nextId = useRef(0);
  const endRef = useRef<HTMLDivElement>(null);
  const { data: items } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((items ?? []).map((item) => [item.id, item])),
    [items],
  );

  const { mutate, isPending, error } = useMutation({
    mutationFn: (conversation: Conversation) =>
      sendMessages(conversation, (call) =>
        setSteps((previous) => [...previous, { ...call, id: nextId.current++ }]),
      ),
    onMutate: () => setSteps([]),
    // A failed request shows its retry button at once, and the user decides.
    retry: false,
    onSuccess: (answer) => {
      const toolCalls = answer.toolCalls.map((call) => ({ ...call, id: nextId.current++ }));
      setTurns((previous) => [
        ...previous,
        { id: nextId.current++, role: 'assistant', answer, toolCalls },
      ]);
    },
  });
  // The run of decluttering on the items of the last answer, when it offered one. The chat waits
  // for it, because it opens the decluttering page when the run is done.
  const findExcess = useRunAnalysis();
  const navigate = useNavigate();
  const busy = isPending || findExcess.isPending;

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn or a step arrives, a request or a run starts, or a notice shows
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [turns, steps, isPending, findExcess.isPending, locationNotice]);

  const sendTurn = (content: string, shared: Location | null) => {
    const nextTurns: Turn[] = [...turns, { id: nextId.current++, role: 'user', content }];
    setTurns(nextTurns);
    setLocationNotice(null);
    findExcess.reset();
    mutate({ messages: toMessages(nextTurns), location: shared });
  };

  const send = () => {
    const content = draft.trim();
    if (content === '' || busy) return;
    setDraft('');
    sendTurn(content, location);
  };

  const shareLocation = async () => {
    setLocating(true);
    setLocationNotice(null);
    try {
      const shared = await readLocation();
      setLocation(shared);
      sendTurn(USE_MY_LOCATION, shared);
    } catch (failure) {
      setLocationNotice(failure instanceof Error ? failure.message : LOCATION_FAILED_MESSAGE);
    } finally {
      setLocating(false);
    }
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    send();
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  };

  const lastTurn = turns.at(-1);
  const offersLocation =
    lastTurn?.role === 'assistant' &&
    lastTurn.answer.needsLocation &&
    location === null &&
    !isPending;
  // The items of the last answer, when it offered decluttering on them
  const excessCandidates =
    lastTurn?.role === 'assistant' && lastTurn.answer.offersDecluttering && !isPending
      ? lastTurn.answer.items.map((item) => item.id)
      : null;

  // The bottom padding keeps the message row clear of the floating capture button.
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-4 pt-6 pb-28 md:px-8 md:pb-32">
      <div>
        <h1 className="theme-heading text-2xl font-bold">Assistant</h1>
        <p className="theme-subtle-text mt-1 text-sm">
          Ask where something is, what you own in a color, how to care for an item, what to wear
          tomorrow, or what your catalog is worth. Or ask to declutter a part of it, such as your
          bags.
        </p>
      </div>
      <div className="flex flex-col gap-3">
        {turns.map((turn) => (
          <AssistantMessage key={turn.id} turn={turn} itemsById={itemsById} />
        ))}
        {offersLocation && (
          <div className="mr-auto flex max-w-[85%] flex-col items-start gap-2">
            {locationNotice !== null && (
              <p
                data-test-id="assistant-location-notice"
                role="status"
                className="theme-subtle-text text-sm"
              >
                {locationNotice}
              </p>
            )}
            <Button
              type="button"
              variant="outline"
              data-test-id="assistant-share-location"
              onClick={shareLocation}
              disabled={locating}
            >
              {locating ? 'Finding your location…' : 'Share my location'}
            </Button>
          </div>
        )}
        {excessCandidates !== null && (
          <div className="mr-auto flex max-w-[85%] flex-col items-start gap-2">
            <Button
              type="button"
              variant="outline"
              data-test-id="assistant-find-excess"
              onClick={() =>
                findExcess.mutate(excessCandidates, {
                  onSuccess: () => navigate(routes.decluttering),
                })
              }
              disabled={findExcess.isPending}
            >
              {findExcess.isPending
                ? 'Looking…'
                : `Find excess among these ${excessCandidates.length} items`}
            </Button>
            {findExcess.isPending && (
              <p
                data-test-id="assistant-find-excess-pending"
                role="status"
                className="theme-subtle-text animate-pulse text-sm"
              >
                Reading the items and grouping them. This takes up to two minutes.
              </p>
            )}
            {findExcess.error !== null && !findExcess.isPending && (
              <p
                role="alert"
                data-test-id="assistant-find-excess-error"
                className="text-sm text-destructive"
              >
                {findExcess.error.message}
              </p>
            )}
          </div>
        )}
        {isPending && (
          <div className="mr-auto flex max-w-[85%] flex-col gap-2">
            {steps.length > 0 && (
              <ul data-test-id="assistant-steps" className="flex flex-col gap-1 text-xs">
                {steps.map((call) => (
                  <ToolCallLine key={call.id} call={call} />
                ))}
              </ul>
            )}
            <p
              data-test-id="assistant-progress"
              role="status"
              className="theme-subtle-text animate-pulse text-sm"
            >
              Thinking… this can take up to a minute and a half.
            </p>
          </div>
        )}
        {error !== null && !isPending && (
          <LoadError
            error={error}
            message={error.message}
            onRetry={() => mutate({ messages: toMessages(turns), location })}
            testId="assistant-error"
          />
        )}
        <div ref={endRef} />
      </div>
      <form onSubmit={handleSubmit} className="flex items-end gap-2">
        <Textarea
          data-test-id="assistant-input"
          className="field-sizing-content"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={MAX_MESSAGE_LENGTH}
          disabled={busy}
          placeholder="Where are my hiking boots?"
          aria-label="Your message"
          rows={2}
        />
        <Button type="submit" data-test-id="assistant-send" disabled={busy || draft.trim() === ''}>
          Send
        </Button>
      </form>
    </main>
  );
};

export default AssistantChat;
