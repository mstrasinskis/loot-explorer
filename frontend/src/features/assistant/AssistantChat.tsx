import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Button } from '../../components/ui/button';
import { Textarea } from '../../components/ui/textarea';
import { useAllItems } from '../../itemQueries';
import type { Item } from '../../itemTypes';
import { type ChatMessage, MAX_MESSAGE_LENGTH, sendMessages } from './assistantApi';
import AssistantMessage, { type Turn } from './AssistantMessage';

const toMessages = (turns: Turn[]): ChatMessage[] =>
  turns.map((turn) =>
    turn.role === 'user'
      ? { role: 'user', content: turn.content }
      : { role: 'assistant', content: turn.answer.reply },
  );

type AssistantChatProps = {
  /** The button that starts a capture, at the start of the message row. */
  addItemButton?: React.ReactNode;
};

/** The chat, the home page. The conversation lives here, and a reload starts a new one. */
const AssistantChat: React.FC<AssistantChatProps> = ({ addItemButton }) => {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  const nextId = useRef(0);
  const endRef = useRef<HTMLDivElement>(null);
  const { data: items } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((items ?? []).map((item) => [item.id, item])),
    [items],
  );

  const { mutate, isPending, error } = useMutation({
    mutationFn: sendMessages,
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

  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when a turn arrives or a request starts
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [turns, isPending]);

  const send = () => {
    const content = draft.trim();
    if (content === '' || isPending) return;
    const nextTurns: Turn[] = [...turns, { id: nextId.current++, role: 'user', content }];
    setTurns(nextTurns);
    setDraft('');
    mutate(toMessages(nextTurns));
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

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-6 md:px-8">
      <div>
        <h1 className="theme-heading text-2xl font-bold">Assistant</h1>
        <p className="theme-subtle-text mt-1 text-sm">
          Ask where something is, what you own in a color, how to care for an item, or what your
          catalog is worth.
        </p>
      </div>
      <div className="flex flex-col gap-3">
        {turns.map((turn) => (
          <AssistantMessage key={turn.id} turn={turn} itemsById={itemsById} />
        ))}
        {isPending && (
          <p
            data-test-id="assistant-progress"
            role="status"
            className="theme-subtle-text animate-pulse text-sm"
          >
            Thinking… this can take up to a minute and a half.
          </p>
        )}
        {error !== null && !isPending && (
          <div
            role="alert"
            data-test-id="assistant-error"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
          >
            <span>{error.message}</span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => mutate(toMessages(turns))}
              data-test-id="assistant-retry"
            >
              Retry
            </Button>
          </div>
        )}
        <div ref={endRef} />
      </div>
      <form onSubmit={handleSubmit} className="flex items-end gap-2">
        {addItemButton}
        <Textarea
          data-test-id="assistant-input"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={MAX_MESSAGE_LENGTH}
          disabled={isPending}
          placeholder="Where are my hiking boots?"
          aria-label="Your message"
          rows={2}
        />
        <Button
          type="submit"
          data-test-id="assistant-send"
          disabled={isPending || draft.trim() === ''}
        >
          Send
        </Button>
      </form>
    </main>
  );
};

export default AssistantChat;
