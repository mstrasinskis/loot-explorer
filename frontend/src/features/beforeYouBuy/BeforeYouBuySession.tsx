import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import AppHeader from '../../components/app/AppHeader';
import Composer from '../../components/app/Composer';
import LoadError from '../../components/app/LoadError';
import { MoneyAmount } from '../../components/MoneyAmount';
import { Button } from '../../components/ui/button';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { itemLocationState, routes } from '../../routes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import ItemThumbnail from '../inventory/ItemThumbnail';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import {
  MAX_MESSAGE_LENGTH,
  type Outcome,
  useCloseSession,
  useSendMessage,
  useSession,
  type BeforeYouBuyTurn,
} from './beforeYouBuyApi';

// The line that acknowledges the person's decision.
const OUTCOME_LINES: Record<Outcome, string> = {
  skip: "You don't need it. That's one thing less to look after.",
  buy: "You still want it, and that's your call.",
};

type TurnProps = {
  turn: BeforeYouBuyTurn;
  /** What the turn's request cost, in cents, or null when the session stored none for it. */
  costCents: number | null;
  /** The catalog, for the names and thumbnails of the items that the turn names. */
  itemsById: Map<string, Item>;
};

/**
 * One turn of the agent: its reply, the items it names as photos that open the item dialog, its
 * question, its sources, and what its request cost, unless the person hides the costs. An item
 * deleted since is left out.
 */
const Turn: React.FC<TurnProps> = ({ turn, costCents, itemsById }) => {
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const items = turn.itemIds.flatMap((id) => itemsById.get(id) ?? []);
  // Each card's link carries the turn's items, so that the item dialog pages through them.
  const itemIds = items.map((item) => item.id);
  return (
    <div data-test-id="before-you-buy-session-turn" className="flex flex-col gap-4">
      <p className="max-w-prose whitespace-pre-wrap">{turn.reply}</p>
      {items.length > 0 && (
        <ul className="grid grid-cols-3 gap-3 lg:grid-cols-4">
          {items.map((item) => (
            <li key={item.id}>
              <Link
                data-test-id="before-you-buy-session-item-card"
                to={routes.item(item.id)}
                state={itemLocationState(itemIds)}
                className="group flex flex-col gap-2 rounded-2xl"
              >
                <StoredItemThumbnail
                  itemId={item.id}
                  name={item.name}
                  photoVersion={item.photoVersion}
                  alt=""
                  className="aspect-square w-full rounded-2xl transition duration-150 group-hover:brightness-95"
                />
                <span className="text-sm font-medium">{item.name}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {turn.question !== null && (
        <p
          data-test-id="before-you-buy-session-question"
          className="max-w-prose whitespace-pre-wrap"
        >
          {turn.question}
        </p>
      )}
      {turn.sources.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
          {turn.sources.map((source) => (
            <li key={source.chunkId} data-test-id="before-you-buy-session-source">
              Source: {source.title} · {source.sectionPath}
            </li>
          ))}
        </ul>
      )}
      {showAiCosts && costCents !== null && (
        <p
          data-test-id="before-you-buy-session-turn-cost"
          className="text-right text-sm text-muted-foreground"
        >
          {formatAiCost(costCents)}
        </p>
      )}
    </div>
  );
};

type BeforeYouBuySessionProps = {
  sessionId: string;
};

/**
 * A Before you buy session, the page at its URL: the thing, the thread of the person's messages
 * and the agent's turns, and until the session is closed, the two decisions and the composer;
 * after the decision, *Back to chat*. The opening message is the app's, so the thread starts with
 * the agent's first turn. Leaving keeps the session open, and its URL opens it again.
 */
const BeforeYouBuySession: React.FC<BeforeYouBuySessionProps> = ({ sessionId }) => {
  const session = useSession(sessionId);
  const send = useSendMessage(sessionId);
  const close = useCloseSession(sessionId);
  const [draft, setDraft] = useState('');
  const endRef = useRef<HTMLDivElement>(null);
  const { data: catalog, isPending: catalogPending } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((catalog ?? []).map((item) => [item.id, item])),
    [catalog],
  );
  const messageCount = session.data?.messages.length ?? 0;
  const status = session.data?.status;

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn arrives, a request starts, the catalog fills in the cards, or the session closes
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [messageCount, send.isPending, catalogPending, status]);

  let content: React.ReactNode;
  if (session.isPending) {
    content = (
      <div
        data-test-id="before-you-buy-session-loading"
        role="status"
        className="flex flex-1 flex-col gap-6 px-6 pt-2 pb-6 lg:px-8"
      >
        <span className="sr-only">Loading…</span>
        <div className="h-16 w-2/3 animate-pulse rounded-2xl bg-muted" />
        <div className="h-32 animate-pulse rounded-2xl bg-muted" />
      </div>
    );
  } else if (session.isError) {
    content = (
      <div className="flex-1 px-6 pt-2 pb-6 lg:px-8">
        <LoadError
          error={session.error}
          message="The session could not be loaded."
          onRetry={() => session.refetch()}
          testId="before-you-buy-session-error"
        />
      </div>
    );
  } else {
    const { thing, thumbnail, messages, outcome } = session.data;
    const open = session.data.status === 'open';
    const sendText = (text: string) => {
      if (text === '' || send.isPending || !open) return;
      setDraft('');
      send.mutate(text);
    };

    content = (
      <>
        <div className="flex flex-1 flex-col gap-6 px-6 pt-2 pb-6 lg:px-8">
          <div className="flex items-center gap-3">
            <ItemThumbnail
              name={thing.name}
              photo={thumbnail}
              alt=""
              className="size-16 rounded-2xl"
            />
            <div className="min-w-0">
              <h1 className="font-heading text-xl font-medium wrap-anywhere">{thing.name}</h1>
              {thing.purchasePrice !== null && (
                <p
                  data-test-id="before-you-buy-session-price"
                  className="text-sm text-muted-foreground"
                >
                  <MoneyAmount usd={thing.purchasePrice} />
                </p>
              )}
            </div>
          </div>
          <ol className="flex flex-col gap-6">
            {messages.map((message, index) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: the messages only grow at the end
              <li key={index} className="flex flex-col gap-6">
                {index > 0 && (
                  <div
                    data-test-id="before-you-buy-session-message-user"
                    className="ml-auto max-w-4/5 rounded-3xl bg-muted px-4 py-2 whitespace-pre-wrap"
                  >
                    {message.text}
                  </div>
                )}
                <Turn
                  turn={message.turn}
                  costCents={message.usage?.costCents ?? null}
                  itemsById={itemsById}
                />
              </li>
            ))}
            {(send.isPending || send.isError) && send.variables !== undefined && (
              <li className="flex flex-col gap-6">
                <div
                  data-test-id="before-you-buy-session-message-user"
                  className="ml-auto max-w-4/5 rounded-3xl bg-muted px-4 py-2 whitespace-pre-wrap"
                >
                  {send.variables}
                </div>
                {send.isPending ? (
                  <p
                    data-test-id="before-you-buy-session-progress"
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
                    testId="before-you-buy-session-send-error"
                  />
                )}
              </li>
            )}
          </ol>
          {open ? (
            <div className="flex flex-col gap-2">
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  variant="heather"
                  disabled={close.isPending || send.isPending}
                  onClick={() => close.mutate('skip')}
                  data-test-id="before-you-buy-session-skip-button"
                >
                  {close.isPending && close.variables === 'skip' ? 'Closing…' : "I don't need it"}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  disabled={close.isPending || send.isPending}
                  onClick={() => close.mutate('buy')}
                  data-test-id="before-you-buy-session-buy-button"
                >
                  {close.isPending && close.variables === 'buy' ? 'Closing…' : 'Still wanna buy'}
                </Button>
              </div>
              {close.error !== null && (
                <p
                  role="alert"
                  data-test-id="before-you-buy-session-close-error"
                  className="text-sm text-destructive"
                >
                  The session could not be closed. Try again.
                </p>
              )}
            </div>
          ) : (
            // The session is over, so the way back is the screen's one action.
            <div className="flex flex-col items-start gap-3">
              <p data-test-id="before-you-buy-session-closed" className="text-muted-foreground">
                {outcome === null ? 'This session is closed.' : OUTCOME_LINES[outcome]}
              </p>
              <Button asChild variant="heather">
                <Link to={routes.home} data-test-id="before-you-buy-session-back-to-chat-link">
                  Back to chat
                </Link>
              </Button>
            </div>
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
            sendVariant="default"
            inputTestId="before-you-buy-session-input"
            sendTestId="before-you-buy-session-send"
            className="sticky bottom-0 bg-background px-6 pb-4 lg:px-8 lg:pb-6"
          />
        )}
      </>
    );
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader
        title="Before you buy"
        back={{ to: routes.home, testId: 'before-you-buy-session-back-link' }}
      />
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col">
        {content}
        <div ref={endRef} />
      </main>
    </div>
  );
};

export default BeforeYouBuySession;
