import {
  type MutationState,
  useMutation,
  useMutationState,
  useQueryClient,
} from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useMatch, useNavigate } from 'react-router-dom';
import { v4 as uuidv4 } from 'uuid';
import Composer from '../../components/app/Composer';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { invalidateItems, useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import {
  itemLocationState,
  readAddedItems,
  readAskAbout,
  routes,
  withoutAskAbout,
} from '../../routes';
import { useStartSession as useBeforeYouBuySession } from '../beforeYouBuy/beforeYouBuyApi';
import CaptureButton from '../capture/CaptureButton';
import {
  appendExchange,
  type Exchange,
  type Location,
  MAX_MESSAGE_LENGTH,
  type AssistantResponse,
  type OutgoingMessage,
  sendMessage,
  useConversation,
} from './assistantApi';
import AssistantMessage, { type Turn } from './AssistantMessage';
import { addStep, SEND_MUTATION_KEY, setProgress, startRun, useAssistantRun } from './assistantRun';
import StepLine from './StepLine';
import { LOCATION_FAILED_MESSAGE, readLocation } from './geolocation';

// The turn that carries the person's location, after they agreed to share it.
const USE_MY_LOCATION = 'Use my location';

const CONVERSATION_LOAD_MESSAGE = 'The conversation could not be loaded.';

/** About how long a search still takes, in words: the server's figure is an estimate. */
const timeLeft = (seconds: number): string => {
  if (seconds <= 0) return 'Almost done.';
  if (seconds < 60) return 'Less than a minute left.';
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? 'About a minute left.' : `About ${minutes} minutes left.`;
};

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
 * which keeps its latest exchanges, so a reload shows them again. Opened by the capture review,
 * the chat shows the items that the review saved.
 */
const AssistantChat: React.FC = () => {
  const routerLocation = useLocation();
  const navigate = useNavigate();
  // The items that the capture review saved, with what the capture cost, shown once: a reload of
  // the page forgets them.
  const [{ items: addedItems, costCents: captureCostCents }] = useState(() =>
    readAddedItems(routerLocation.state),
  );
  const [draft, setDraft] = useState('');
  // Raised by *Ask about it*, which puts the item's name in the message
  const [focusRequest, setFocusRequest] = useState(0);
  // The person's location, once they shared it in this conversation. Every later request carries it.
  const [location, setLocation] = useState<Location | null>(null);
  const [locating, setLocating] = useState(false);
  const [locationNotice, setLocationNotice] = useState<string | null>(null);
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
  // The open item as it is when an answer arrives, which the answer's own item replaces
  const openItemIdRef = useRef(openItemId);
  useEffect(() => {
    openItemIdRef.current = openItemId;
  });
  const conversation = useConversation();
  const exchanges = conversation.data;

  // The run goes on when the person leaves the chat: its answer joins the conversation wherever
  // they are, and the chat opened again finds the run by its key, with its steps.
  const send = useMutation({
    mutationKey: SEND_MUTATION_KEY,
    mutationFn: (message: OutgoingMessage) =>
      sendMessage(message, {
        onStep: (call) => addStep(message.id, call),
        onProgress: (progress) => setProgress(message.id, progress),
      }),
    onMutate: (message) => startRun(message.id),
    // A failed request shows its retry button at once, and the user decides.
    retry: false,
    onSuccess: (answer, { id, text }) => {
      appendExchange(queryClient, { id, text, answer });
      // The assistant changed an item: the catalog is read again wherever it shows.
      if (answer.toolCalls.some((call) => call.name === 'update_item' && call.status === 'ok')) {
        void invalidateItems(queryClient);
      }
    },
  });
  // The latest message sent, from this chat or from one that the person left meanwhile
  const latest = useMutationState({
    filters: { mutationKey: SEND_MUTATION_KEY },
    select: (mutation) =>
      mutation.state as MutationState<AssistantResponse, Error, OutgoingMessage, void>,
  }).at(-1);
  const pending = latest?.status === 'pending';
  const failure = latest?.status === 'error' ? latest.error : null;
  const sending =
    latest?.status === 'pending' || latest?.status === 'error'
      ? (latest.variables ?? undefined)
      : undefined;
  const run = useAssistantRun();
  const steps = pending && run.messageId === sending?.id ? run.steps : [];
  const searchProgress = pending && run.messageId === sending?.id ? run.progress : null;

  // The item the person asked to see or change opens as a click on its card would: with an item
  // open, it replaces it, so that closing the item goes back to the chat. Only while the chat that
  // sent the message is open: nothing takes the person from another page.
  const openAnswerItem = (answer: AssistantResponse) => {
    if (answer.openItemId === null) return;
    navigate(routes.item(answer.openItemId), {
      state: itemLocationState(answer.items.map((item) => item.id)),
      replace: openItemIdRef.current !== undefined,
    });
  };
  const sendOut = (message: OutgoingMessage) => send.mutate(message, { onSuccess: openAnswerItem });
  // The Before you buy session on the thing of the last answer, when it offered one. The chat
  // waits for its start, because it opens the session once its opening turn is ready.
  const thinkItOver = useBeforeYouBuySession();
  // Nothing is sent before the conversation has loaded: the message would follow what it holds.
  const busy = exchanges === undefined || pending || thinkItOver.isPending;

  // The saved items are shown once: a reload of the page starts from the stored conversation.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs once, on the state the chat opened with
  useEffect(() => {
    if (addedItems.length > 0) {
      navigate(routerLocation.pathname, { replace: true, state: null });
    }
  }, []);

  // *Ask about it* on an item's card starts the message with the item's name, and the state lets
  // go of it, so that a reload starts no message.
  const askAbout = readAskAbout(routerLocation.state);
  useEffect(() => {
    if (askAbout === null) return;
    const start = `${askAbout}: `;
    setDraft((current) => (current.startsWith(start) ? current : start + current));
    setFocusRequest((request) => request + 1);
    navigate(routerLocation.pathname, {
      replace: true,
      state: withoutAskAbout(routerLocation.state),
    });
  }, [askAbout, navigate, routerLocation.pathname, routerLocation.state]);

  // The stored conversation, with the saved items between the exchanges that were there when the
  // chat opened and those sent since, then the message on its way, or the one whose request failed
  const turns = useMemo((): Turn[] => {
    const stored = exchanges ?? [];
    const sent = sentIds.current;
    const added: Turn[] =
      addedItems.length > 0
        ? [{ id: 'added', role: 'added', items: addedItems, costCents: captureCostCents }]
        : [];
    const onItsWay: Turn[] =
      sending === undefined
        ? []
        : [{ id: `${sending.id}-user`, role: 'user', content: sending.text }];
    return [
      ...turnsOf(stored.filter((exchange) => !sent.has(exchange.id))),
      ...added,
      ...turnsOf(stored.filter((exchange) => sent.has(exchange.id))),
      ...onItsWay,
    ];
  }, [exchanges, addedItems, captureCostCents, sending]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn or a step arrives, a request or a start begins or ends, or a notice shows
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [
    exchanges,
    steps,
    searchProgress === null,
    pending,
    failure,
    thinkItOver.isPending,
    locationNotice,
  ]);

  const sendTurn = (text: string, shared: Location | null) => {
    const id = uuidv4();
    sentIds.current.add(id);
    setLocationNotice(null);
    thinkItOver.reset();
    sendOut({ id, text, location: shared });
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
    if (sending !== undefined) sendOut(sending);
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
    !pending;
  // The thing of the last answer, when it offered to think its purchase over
  const purchase = lastTurn?.role === 'assistant' && !pending ? lastTurn.answer.purchase : null;

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-6 lg:px-8">
      <h1 className="sr-only">Assistant</h1>
      <div className="flex flex-1 flex-col justify-end gap-6 py-6">
        {/* The conversation as it grows: a screen reader reads out each turn that joins it, and
            not those that it holds when it shows, once the stored conversation has loaded. */}
        {exchanges !== undefined && (
          <div
            role="log"
            aria-label="Conversation"
            data-test-id="assistant-log"
            className="flex flex-col gap-6"
          >
            {turns.length === 0 && (
              <div data-test-id="assistant-intro" className="flex flex-col gap-4">
                <p className="max-w-prose">
                  Hi, I'm the Loot Explorer assistant. Ask me about your things, how to look after
                  them, what to wear, or how this app works.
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
            {turns.map((turn) => (
              <AssistantMessage key={turn.id} turn={turn} itemsById={itemsById} />
            ))}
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
        {pending && (
          <div className="flex flex-col gap-2">
            {steps.length > 0 && (
              <ul
                data-test-id="assistant-steps"
                className="flex flex-col gap-1 text-sm text-muted-foreground"
              >
                {steps.map((call) => (
                  <StepLine key={call.id} call={call} />
                ))}
              </ul>
            )}
            {searchProgress === null ? (
              <p
                data-test-id="assistant-progress"
                role="status"
                className="animate-pulse text-muted-foreground"
              >
                Thinking… this can take up to a minute and a half.
              </p>
            ) : (
              <p
                data-test-id="assistant-search-progress"
                role="status"
                className="animate-pulse text-muted-foreground"
              >
                Comparing your things: {searchProgress.pairsCompared} of {searchProgress.pairsTotal}{' '}
                pairs. {timeLeft(searchProgress.secondsLeft)} I'll answer when this is done.
              </p>
            )}
          </div>
        )}
        {failure !== null && (
          <LoadError
            error={failure}
            message={failure.message}
            onRetry={retry}
            testId="assistant-error"
          />
        )}
      </div>
      <Composer
        value={draft}
        onChange={setDraft}
        onSend={sendDraft}
        busy={busy}
        label="Your message"
        placeholder="Ask about your things…"
        maxLength={MAX_MESSAGE_LENGTH}
        leading={<CaptureButton />}
        inputTestId="assistant-input"
        sendTestId="assistant-send"
        focusRequest={focusRequest}
        className="sticky bottom-0 bg-background pb-4"
      />
      {/* The foot of the page, which a new turn scrolls to, so that the composer stays under it. */}
      <div ref={endRef} />
    </main>
  );
};

export default AssistantChat;
