import type React from 'react';
import { ChevronDown } from 'lucide-react';
import { Link, useMatch } from 'react-router-dom';
import type { Item } from '../../item/itemTypes';
import { type AddedItem, itemLocationState, routes } from '../../routes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import type { AssistantResponse, ToolCall } from './assistantApi';
import ReplaceableGroups from './ReplaceableGroups';
import WeatherLines from './WeatherLines';

/** A tool call with a key of its own, because the API gives the calls none. */
export type ToolCallRow = ToolCall & { id: number };

export type Turn =
  | { id: string; role: 'user'; content: string }
  | { id: string; role: 'assistant'; answer: AssistantResponse; toolCalls: ToolCallRow[] }
  // The items that the capture review saved, which the chat shows and the assistant never reads,
  // with what the capture cost, null when unknown
  | { id: string; role: 'added'; items: AddedItem[]; costCents: number | null };

type AssistantMessageProps = {
  turn: Turn;
  /** The catalog, for the thumbnails of the cited items. */
  itemsById: Map<string, Item>;
};

/** One tool call: its name with its arguments, its status, its summary and its duration. */
export const ToolCallLine: React.FC<{ call: ToolCall }> = ({ call }) => (
  <li className="wrap-anywhere">
    {call.name}({JSON.stringify(call.arguments)}) → {call.status}, {call.summary}, {call.durationMs}{' '}
    ms
  </li>
);

type ItemCardsProps = {
  items: { id: string; name: string }[];
  itemsById: Map<string, Item>;
};

/** The items' photos with their names, each a link to the item. */
const ItemCards: React.FC<ItemCardsProps> = ({ items, itemsById }) => {
  // The open item, which on the desktop stands in a panel beside the chat
  const openItemId = useMatch(routes.item(':id'))?.params.id;
  // Each card's link carries the cards' items, so that the item dialog pages through them.
  const itemIds = items.map((item) => item.id);
  return (
    <ul className="grid grid-cols-3 gap-3 lg:grid-cols-4">
      {items.map(({ id, name }) => (
        <li key={id}>
          {/* With an item open, a card replaces it, so that closing the item goes back to the chat. */}
          <Link
            data-test-id="assistant-item-card"
            to={routes.item(id)}
            state={itemLocationState(itemIds)}
            replace={openItemId !== undefined}
            aria-current={id === openItemId ? 'true' : undefined}
            className="group flex flex-col gap-2 rounded-2xl"
          >
            <StoredItemThumbnail
              itemId={id}
              name={name}
              photoVersion={itemsById.get(id)?.photoVersion ?? null}
              alt=""
              className="aspect-square w-full rounded-2xl transition duration-150 group-hover:brightness-95 group-aria-[current=true]:outline-2 group-aria-[current=true]:outline-offset-2 group-aria-[current=true]:outline-primary"
            />
            <span className="text-sm font-medium">{name}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
};

const AssistantMessage: React.FC<AssistantMessageProps> = ({ turn, itemsById }) => {
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  if (turn.role === 'user') {
    return (
      <div
        data-test-id="assistant-message-user"
        className="ml-auto max-w-4/5 rounded-3xl bg-muted px-4 py-2 whitespace-pre-wrap"
      >
        {turn.content}
      </div>
    );
  }
  if (turn.role === 'added') {
    const count = turn.items.length;
    return (
      <div data-test-id="assistant-added" className="flex flex-col gap-4">
        <p className="max-w-prose">
          Added {count} {count === 1 ? 'thing' : 'things'} to your catalog.
        </p>
        <ItemCards items={turn.items} itemsById={itemsById} />
        {showAiCosts && turn.costCents !== null && (
          <div className="flex text-sm text-muted-foreground">
            <p data-test-id="assistant-added-price" className="ml-auto">
              {formatAiCost(turn.costCents)}
            </p>
          </div>
        )}
      </div>
    );
  }

  const { reply, question, sources, usage } = turn.answer;
  const replaceable = turn.answer.replaceable ?? null;
  // An answer stored before the weather's lines has none.
  const weather = turn.answer.weather ?? [];
  // The things of a search's groups stand in the groups, not among the cards besides.
  const grouped = new Set(
    (replaceable?.groups ?? []).flatMap((group) => group.items.map((item) => item.id)),
  );
  const items = turn.answer.items.filter((item) => !grouped.has(item.id));
  // The whole answer's price, its model calls and its searches' embeddings. The API sends no
  // usage when the provider billed nothing.
  const price = formatAiCost(usage?.costCents ?? 0);
  // Open-Meteo's forecast is free for non-commercial use with a credit (ADR-0018).
  const creditsWeather = turn.toolCalls.some(
    (call) => call.name === 'get_weather' && call.status === 'ok',
  );
  return (
    <div data-test-id="assistant-message-assistant" className="flex flex-col gap-4">
      {weather.length > 0 && <WeatherLines weather={weather} />}
      <p className="max-w-prose whitespace-pre-wrap">{reply}</p>
      {question !== null && (
        <p data-test-id="assistant-question" className="max-w-prose whitespace-pre-wrap">
          {question}
        </p>
      )}
      {replaceable !== null && (
        <ReplaceableGroups replaceable={replaceable} itemsById={itemsById} />
      )}
      {items.length > 0 && <ItemCards items={items} itemsById={itemsById} />}
      {sources.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
          {sources.map((source) => (
            <li key={source.chunkId} data-test-id="assistant-source">
              Source: {source.title} · {source.sectionPath}
            </li>
          ))}
        </ul>
      )}
      {(creditsWeather || turn.toolCalls.length > 0 || showAiCosts) && (
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm text-muted-foreground">
          {creditsWeather && (
            <p data-test-id="assistant-weather-credit">
              Weather:{' '}
              <a
                href="https://open-meteo.com/"
                target="_blank"
                rel="noreferrer"
                className="underline underline-offset-4 hover:text-foreground"
              >
                Open-Meteo
              </a>
            </p>
          )}
          {/* Open, the list of the calls takes a line of its own under the credit. */}
          {turn.toolCalls.length > 0 ? (
            <details data-test-id="assistant-tool-calls" className="group ml-auto open:basis-full">
              <summary className="flex cursor-pointer list-none items-center justify-end gap-1 hover:text-foreground [&::-webkit-details-marker]:hidden">
                <span>
                  {turn.toolCalls.length === 1
                    ? '1 tool call'
                    : `${turn.toolCalls.length} tool calls`}
                  {showAiCosts && (
                    <>
                      {' · '}
                      <span data-test-id="assistant-price">{price}</span>
                    </>
                  )}
                </span>
                <ChevronDown aria-hidden="true" className="size-4 group-open:rotate-180" />
              </summary>
              <ul className="mt-2 flex flex-col gap-1">
                {turn.toolCalls.map((call) => (
                  <ToolCallLine key={call.id} call={call} />
                ))}
              </ul>
            </details>
          ) : (
            showAiCosts && (
              <p data-test-id="assistant-price" className="ml-auto">
                {price}
              </p>
            )
          )}
        </div>
      )}
    </div>
  );
};

export default AssistantMessage;
