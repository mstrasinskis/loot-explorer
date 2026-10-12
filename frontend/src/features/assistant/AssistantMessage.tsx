import type React from 'react';
import { Link } from 'react-router-dom';
import type { Item } from '../../item/itemTypes';
import { itemLocationState, routes } from '../../routes';
import { formatAiCost } from '../../utils/aiUtils';
import ItemAvatar from '../inventory/ItemAvatar';
import type { AssistantResponse, ToolCall } from './assistantApi';

/** A tool call with a key of its own, because the API gives the calls none. */
export type ToolCallRow = ToolCall & { id: number };

export type Turn =
  | { id: number; role: 'user'; content: string }
  | { id: number; role: 'assistant'; answer: AssistantResponse; toolCalls: ToolCallRow[] };

type AssistantMessageProps = {
  turn: Turn;
  /** The catalog, for the thumbnails of the cited items. */
  itemsById: Map<string, Item>;
};

/** One tool call: its name with its arguments, its status, its summary and its duration. */
export const ToolCallLine: React.FC<{ call: ToolCall }> = ({ call }) => (
  <li className="rounded-lg bg-muted/50 px-2 py-1 font-mono">
    {call.name}({JSON.stringify(call.arguments)}) → {call.status}, {call.summary}, {call.durationMs}{' '}
    ms
  </li>
);

const AssistantMessage: React.FC<AssistantMessageProps> = ({ turn, itemsById }) => {
  if (turn.role === 'user') {
    return (
      <div
        data-test-id="assistant-message-user"
        className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-2xl bg-primary px-4 py-2 text-primary-foreground"
      >
        {turn.content}
      </div>
    );
  }

  const { reply, question, items, sources, usage } = turn.answer;
  // The whole answer's price, its model calls and its searches' embeddings. The API sends no
  // usage when the provider billed nothing.
  const price = formatAiCost(usage?.costCents ?? 0);
  // Each card's link carries the answer's items, so that the item dialog pages through them.
  const itemIds = items.map((item) => item.id);
  // Open-Meteo's forecast is free for non-commercial use with a credit (ADR-0018).
  const creditsWeather = turn.toolCalls.some(
    (call) => call.name === 'get_weather' && call.status === 'ok',
  );
  return (
    <div
      data-test-id="assistant-message-assistant"
      className="mr-auto flex max-w-[85%] flex-col gap-3 rounded-2xl border border-border bg-card px-4 py-3"
    >
      <p className="whitespace-pre-wrap">{reply}</p>
      {question !== null && (
        <p data-test-id="assistant-question" className="theme-subtle-text italic">
          {question}
        </p>
      )}
      {items.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {items.map(({ id, name }) => {
            const item = itemsById.get(id);
            return (
              <li key={id}>
                <Link
                  data-test-id="assistant-item-card"
                  to={routes.item(id)}
                  state={itemLocationState(itemIds)}
                  className="flex items-center gap-2 rounded-xl border border-border px-3 py-2 transition-colors hover:bg-accent"
                >
                  {item !== undefined && (
                    <ItemAvatar item={item} photo={item.thumbnail} size="default" />
                  )}
                  <span className="text-sm font-medium">{name}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
      {sources.length > 0 && (
        <ul className="flex flex-col gap-1">
          {sources.map((source) => (
            <li
              key={source.chunkId}
              data-test-id="assistant-source"
              className="theme-subtle-text text-xs"
            >
              Source: {source.title} · {source.sectionPath}
            </li>
          ))}
        </ul>
      )}
      {creditsWeather && (
        <p data-test-id="assistant-weather-credit" className="theme-subtle-text text-xs">
          Weather:{' '}
          <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline">
            Open-Meteo
          </a>
        </p>
      )}
      {turn.toolCalls.length > 0 ? (
        <details data-test-id="assistant-tool-calls" className="text-xs">
          <summary className="theme-subtle-text cursor-pointer">
            {turn.toolCalls.length === 1 ? '1 tool call' : `${turn.toolCalls.length} tool calls`}
            {' · '}
            <span data-test-id="assistant-price">{price}</span>
          </summary>
          <ul className="mt-2 flex flex-col gap-1">
            {turn.toolCalls.map((call) => (
              <ToolCallLine key={call.id} call={call} />
            ))}
          </ul>
        </details>
      ) : (
        <p data-test-id="assistant-price" className="theme-subtle-text text-xs">
          {price}
        </p>
      )}
    </div>
  );
};

export default AssistantMessage;
