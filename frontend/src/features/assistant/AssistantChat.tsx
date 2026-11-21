import { useMutation, useQueryClient } from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useMatch, useNavigate } from 'react-router-dom';
import { v4 as uuidv4 } from 'uuid';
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
  appendExchange,
  type Exchange,
  type Location,
  MAX_MESSAGE_LENGTH,
  type OutgoingMessage,
  sendMessage,
  useConversation,
} from './assistantApi';
import AssistantMessage, { ToolCallLine, type ToolCallRow, type Turn } from './AssistantMessage';
import { LOCATION_FAILED_MESSAGE, readLocation } from './geolocation';

// The turn that carries the person's location, after they agreed to share it.
const USE_MY_LOCATION = 'Use my location';

const CONVERSATION_LOAD_MESSAGE = 'The conversation could not be loaded.';

// The question that the intro's button sends: an ordinary message, which the assistant answers
// from the help with the app.
const WHAT_CAN_YOU_DO = 'What can you do?';
// Example questions, one per kind of answer, each sent as typed
const EXAMPLE_QUESTIONS = [
  'How do I add my things?',
  'What do I never use?',
  'What should I wear tomorrow?',
  'How do I wash a wool sweater?',
];

/** The turns of the exchanges: each the person's message, then the answer. */
const turnsOf = (exchanges: Exchange[]): Turn[] =>
  exchanges.flatMap(({ id, text, answer }): Turn[] => [
    { id: `${id}-user`, role: 'user', content: text },
    {
      id,
      role: 'assistant',
      answer,
      toolCalls: answer.toolCalls.map((call, index) => ({ ...call, id: index })),
    },
  ]);

/**
 * The chat, the home page: the turns from the foot of the screen up, and the composer under them,
 * with the camera. Before the first turn, the intro: a greeting, *What can you do?* and example
 * questions, each a button that sends an ordinary message. The conversation lives on the server,
 * which keeps its last ten exchanges, so a reload shows it again. Opened by the capture review,
 * the chat shows the items that the review saved.
 */
const AssistantChat: React.FC = () => {
  const routerLocation = useLocation();
  const navigate = useNavigate();
  // The items that the capture review saved, shown once: a reload of the page forgets them.
  const [addedItems] = useState(() => readAddedItems(routerLocation.state));
  const [draft, setDraft] = useState('');
  // The person's location, once they shared it in this conversation. Every later request carries it.
  const [location, setLocation] = useState<Location | null>(null);
  const [locating, setLocating] = useState(false);
  const [locationNotice, setLocationNotice] = useState<string | null>(null);
  // The tool calls of the run in progress, each shown once it has ended
  const [steps, setSteps] = useState<ToolCallRow[]>([]);
  const nextStepId = useRef(0);
  // The IDs of the messages sent since the chat opened, whose exchanges stand after the saved items
  const sentIds = useRef(new Set<string>());
  const endRef = useRef<HTMLDivElement>(null);
  const { data: items } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((items ?? []).map((item) => [item.id, item])),
    [items],
  );
  const queryClient = useQueryClient();
  // The open item, which on the desktop stands in a panel beside the chat
  const openItemId = useMatch(routes.item(':id'))?.params.id;
  const conversation = useConversation();
  const exchanges = conversation.data;

  const send = useMutation({
    mutationFn: (message: OutgoingMessage) =>
      sendMessage(message, (call) =>
        setSteps((previous) => [...previous, { ...call, id: nextStepId.current++ }]),
      ),
    onMutate: () => setSteps([]),
    // A failed request shows its retry button at once, and the user decides.
    retry: false,
    onSuccess: (answer, { id, text }) => {
      appendExchange(queryClient, { id, text, answer });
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
  // Nothing is sent before the conversation has loaded: the message would follow what it holds.
  const busy =
    exchanges === undefined || send.isPending || declutter.isPending || thinkItOver.isPending;

  // The saved items are shown once: a reload of the page starts from the stored conversation.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs once, on the state the chat opened with
  useEffect(() => {
    if (addedItems.length > 0) {
      navigate(routerLocation.pathname, { replace: true, state: null });
    }
  }, []);

  // The stored conversation, with the saved items between the exchanges that were there when the
  // chat opened and those sent since, then the message on its way, or the one whose request failed
  const turns = useMemo((): Turn[] => {
    const stored = exchanges ?? [];
    const sent = sentIds.current;
    const added: Turn[] =
      addedItems.length > 0 ? [{ id: 'added', role: 'added', items: addedItems }] : [];
    const sending: Turn[] =
      send.variables !== undefined && (send.isPending || send.isError)
        ? [{ id: `${send.variables.id}-user`, role: 'user', content: send.variables.text }]
        : [];
    return [
      ...turnsOf(stored.filter((exchange) => !sent.has(exchange.id))),
      ...added,
      ...turnsOf(stored.filter((exchange) => sent.has(exchange.id))),
      ...sending,
    ];
  }, [exchanges, addedItems, send.variables, send.isPending, send.isError]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn or a step arrives, a request or a start begins or ends with nothing, or a notice shows
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [
    exchanges,
    steps,
    send.isPending,
    send.isError,
    declutter.isPending,
    declutter.data,
    thinkItOver.isPending,
    locationNotice,
  ]);

  const sendTurn = (text: string, shared: Location | null) => {
    const id = uuidv4();
    sentIds.current.add(id);
    setLocationNotice(null);
    declutter.reset();
    thinkItOver.reset();
    send.mutate({ id, text, location: shared });
  };

  const sendDraft = () => {
    const text = draft.trim();
    if (text === '' || busy) return;
    setDraft('');
    sendTurn(text, location);
  };

  // The failed message again, under its ID: an answer that the server stored meanwhile comes back
  // without another run.
  const retry = () => {
    if (send.variables !== undefined) send.mutate(send.variables);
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
    !send.isPending;
  // The items of the last answer, when it offered decluttering on them
  const declutterItems =
    lastTurn?.role === 'assistant' && lastTurn.answer.offersDecluttering && !send.isPending
      ? lastTurn.answer.items.map((item) => item.id)
      : null;
  // What the last start of decluttering answered, when nothing stood out
  const nothingToDeclutter = declutter.data?.type === 'nothing' ? declutter.data : null;
  // The thing of the last answer, when it offered to think its purchase over
  const purchase =
    lastTurn?.role === 'assistant' && !send.isPending ? lastTurn.answer.purchase : null;

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-6 lg:px-8">
      <h1 className="sr-only">Assistant</h1>
      <div className="flex flex-1 flex-col justify-end gap-6 py-6">
        {conversation.isSuccess && turns.length === 0 && (
          <div data-test-id="assistant-intro" className="flex flex-col gap-4">
            <p className="max-w-prose">
              Hi, I'm the Loot Explorer assistant. Ask me about your things, how to look after them,
              what to wear, or how this app works.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="heather"
                size="sm"
                data-test-id="assistant-what-can-you-do"
                onClick={() => sendTurn(WHAT_CAN_YOU_DO, location)}
                disabled={busy}
              >
                {WHAT_CAN_YOU_DO}
              </Button>
              {EXAMPLE_QUESTIONS.map((question) => (
                <Button
                  key={question}
                  type="button"
                  variant="outline"
                  size="sm"
                  data-test-id="assistant-example-question"
                  onClick={() => sendTurn(question, location)}
                  disabled={busy}
                >
                  {question}
                </Button>
              ))}
            </div>
          </div>
        )}
        {conversation.isError && !conversation.isFetching && (
          <LoadError
            error={conversation.error}
            message={CONVERSATION_LOAD_MESSAGE}
            onRetry={() => void conversation.refetch()}
            testId="assistant-conversation-error"
          />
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
        {send.isPending && (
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
        {send.error !== null && !send.isPending && (
          <LoadError
            error={send.error}
            message={send.error.message}
            onRetry={retry}
            testId="assistant-error"
          />
        )}
      </div>
      <Composer
        value={draft}
        onChange={setDraft}
        onSend={sendDraft}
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
