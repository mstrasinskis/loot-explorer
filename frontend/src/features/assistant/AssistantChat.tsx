import { useMutation, useQueryClient } from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useMatch, useNavigate } from 'react-router-dom';
import Composer from '../../components/app/Composer';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { invalidateItems, useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { itemLocationState, readAddedItems, routes } from '../../routes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { useStartSession as useBeforeYouBuySession } from '../beforeYouBuy/beforeYouBuyApi';
import CaptureButton from '../capture/CaptureButton';
import {
  NOTHING_LINES,
  useStartSession as useDeclutteringSession,
} from '../decluttering/sessionsApi';
import StartProgress from '../decluttering/StartProgress';
import {
  type AssistantResponse,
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

// An answer goes back as the chat shows it, its clarifying question under the reply, so that the
// assistant knows what the person's next message answers.
const answerText = ({ reply, question }: AssistantResponse): string =>
  question === null ? reply : `${reply}\n\n${question}`;

const toMessages = (turns: Turn[]): ChatMessage[] =>
  turns.flatMap((turn): ChatMessage[] => {
    if (turn.role === 'user') return [{ role: 'user', content: turn.content }];
    if (turn.role === 'assistant') return [{ role: 'assistant', content: answerText(turn.answer) }];
    return [];
  });

/**
 * The chat, the home page: the turns from the foot of the screen up, and the composer under them,
 * with the camera. The conversation lives here, and a reload starts a new one. Opened by the
 * capture review, it starts with the items that the review saved.
 */
const AssistantChat: React.FC = () => {
  const routerLocation = useLocation();
  const navigate = useNavigate();
  const [turns, setTurns] = useState<Turn[]>(() => {
    const addedItems = readAddedItems(routerLocation.state);
    // Its key is below those of the counter, which starts at 0.
    return addedItems.length > 0 ? [{ id: -1, role: 'added', items: addedItems }] : [];
  });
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
  const queryClient = useQueryClient();
  // The open item, which on the desktop stands in a panel beside the chat
  const openItemId = useMatch(routes.item(':id'))?.params.id;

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
      // The assistant changed an item: the catalog is read again wherever it shows.
      if (answer.toolCalls.some((call) => call.name === 'update_item' && call.status === 'ok')) {
        void invalidateItems(queryClient);
      }
      // The item the person asked to see or change opens as a click on its card would: with an
      // item open, it replaces it, so that closing the item goes back to the chat.
      if (answer.openItemId !== null) {
        navigate(routes.item(answer.openItemId), {
          state: itemLocationState(answer.items.map((item) => item.id)),
          replace: openItemId !== undefined,
        });
      }
    },
  });
  // The decluttering session on the items of the last answer, when it offered one. The chat
  // waits for its start, because it opens the session's page once the session is ready.
  const { start: declutter, step: declutterStep } = useDeclutteringSession();
  // The Before you buy session on the thing of the last answer, when it offered one. The chat
  // waits for its start, because it opens the session once its opening turn is ready.
  const thinkItOver = useBeforeYouBuySession();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const busy = isPending || declutter.isPending || thinkItOver.isPending;

  // The saved items are shown once: a reload of the page starts an empty chat.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs once, on the state the chat opened with
  useEffect(() => {
    if (readAddedItems(routerLocation.state).length > 0) {
      navigate(routerLocation.pathname, { replace: true, state: null });
    }
  }, []);

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn or a step arrives, a request or a start begins or ends with nothing, or a notice shows
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [
    turns,
    steps,
    isPending,
    declutter.isPending,
    declutter.data,
    thinkItOver.isPending,
    locationNotice,
  ]);

  const sendTurn = (content: string, shared: Location | null) => {
    const nextTurns: Turn[] = [...turns, { id: nextId.current++, role: 'user', content }];
    setTurns(nextTurns);
    setLocationNotice(null);
    declutter.reset();
    thinkItOver.reset();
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

  const lastTurn = turns.at(-1);
  const offersLocation =
    lastTurn?.role === 'assistant' &&
    lastTurn.answer.needsLocation &&
    location === null &&
    !isPending;
  // The items of the last answer, when it offered decluttering on them
  const declutterItems =
    lastTurn?.role === 'assistant' && lastTurn.answer.offersDecluttering && !isPending
      ? lastTurn.answer.items.map((item) => item.id)
      : null;
  // What the last start of decluttering answered, when nothing stood out
  const nothingToDeclutter = declutter.data?.type === 'nothing' ? declutter.data : null;
  // The thing of the last answer, when it offered to think its purchase over
  const purchase = lastTurn?.role === 'assistant' && !isPending ? lastTurn.answer.purchase : null;

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-6 lg:px-8">
      <h1 className="sr-only">Assistant</h1>
      <div className="flex flex-1 flex-col justify-end gap-6 py-6">
        {turns.length === 0 && !isPending && (
          <p className="max-w-prose text-muted-foreground">
            Ask where something is, what you own in a color, how to care for an item, what to wear
            tomorrow, or what your catalog is worth. Ask to declutter a part of it, such as your
            bags, or think over something you want to buy. Ask to open a thing, or to change its
            name, its price or how often you use it.
          </p>
        )}
        {turns.map((turn) => (
          <AssistantMessage key={turn.id} turn={turn} itemsById={itemsById} />
        ))}
        {offersLocation && (
          <div className="flex flex-col items-start gap-2">
            {locationNotice !== null && (
              <p
                data-test-id="assistant-location-notice"
                role="status"
                className="text-sm text-muted-foreground"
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
        {declutterItems !== null && (
          <div className="flex flex-col items-start gap-2">
            <Button
              type="button"
              variant="outline"
              data-test-id="assistant-declutter"
              onClick={() =>
                declutter.mutate(declutterItems, {
                  onSuccess: (result) => {
                    if (result.type === 'session') {
                      navigate(routes.declutteringSession(result.session.id));
                    }
                  },
                })
              }
              disabled={busy}
            >
              {declutter.isPending
                ? 'Looking…'
                : declutterItems.length === 1
                  ? 'Declutter this thing'
                  : `Declutter these ${declutterItems.length} things`}
            </Button>
            {declutter.isPending && (
              <StartProgress
                step={declutterStep}
                testId="assistant-declutter-pending"
                className="text-sm"
              />
            )}
            {nothingToDeclutter !== null && !declutter.isPending && (
              <p
                data-test-id="assistant-declutter-nothing"
                role="status"
                className="text-sm text-muted-foreground"
              >
                {NOTHING_LINES[nothingToDeclutter.reason]}
                {showAiCosts && nothingToDeclutter.usage !== null && (
                  <>
                    {' · '}
                    <span data-test-id="assistant-declutter-cost" className="whitespace-nowrap">
                      {formatAiCost(nothingToDeclutter.usage.costCents)}
                    </span>
                  </>
                )}
              </p>
            )}
            {declutter.error !== null && !declutter.isPending && (
              <p
                role="alert"
                data-test-id="assistant-declutter-error"
                className="text-sm text-destructive"
              >
                {declutter.error.message}
              </p>
            )}
          </div>
        )}
        {purchase !== null && (
          <div className="flex flex-col items-start gap-2">
            <Button
              type="button"
              variant="outline"
              data-test-id="assistant-think-it-over"
              onClick={() =>
                thinkItOver.mutate(
                  { thing: purchase, photo: null },
                  { onSuccess: (session) => navigate(routes.beforeYouBuySession(session.id)) },
                )
              }
              disabled={busy}
            >
              {thinkItOver.isPending ? 'Thinking it over…' : 'Think it over'}
            </Button>
            {thinkItOver.isPending && (
              <p
                data-test-id="assistant-think-it-over-pending"
                role="status"
                className="animate-pulse text-sm text-muted-foreground"
              >
                Looking through what you own like it. This takes up to two minutes.
              </p>
            )}
            {thinkItOver.error !== null && !thinkItOver.isPending && (
              <p
                role="alert"
                data-test-id="assistant-think-it-over-error"
                className="text-sm text-destructive"
              >
                {thinkItOver.error.message}
              </p>
            )}
          </div>
        )}
        {isPending && (
          <div className="flex flex-col gap-2">
            {steps.length > 0 && (
              <ul
                data-test-id="assistant-steps"
                className="flex flex-col gap-1 text-sm text-muted-foreground"
              >
                {steps.map((call) => (
                  <ToolCallLine key={call.id} call={call} />
                ))}
              </ul>
            )}
            <p
              data-test-id="assistant-progress"
              role="status"
              className="animate-pulse text-muted-foreground"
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
      </div>
      <Composer
        value={draft}
        onChange={setDraft}
        onSend={send}
        disabled={busy}
        label="Your message"
        placeholder="Ask about your things…"
        maxLength={MAX_MESSAGE_LENGTH}
        leading={<CaptureButton />}
        inputTestId="assistant-input"
        sendTestId="assistant-send"
        className="sticky bottom-0 bg-background pb-4"
      />
      {/* The foot of the page, which a new turn scrolls to, so that the composer stays under it. */}
      <div ref={endRef} />
    </main>
  );
};

export default AssistantChat;
