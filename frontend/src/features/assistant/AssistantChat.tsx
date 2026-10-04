import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { Textarea } from '../../components/ui/textarea';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { type ChatMessage, MAX_MESSAGE_LENGTH, sendMessages } from './assistantApi';
import AssistantMessage, { type Turn } from './AssistantMessage';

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

  // The bottom padding keeps the message row clear of the floating capture button.
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-4 pt-6 pb-28 md:px-8 md:pb-32">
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
          <LoadError
            error={error}
            message={error.message}
            onRetry={() => mutate(toMessages(turns))}
            testId="assistant-error"
          />
        )}
        <div ref={endRef} />
      </div>
      <form onSubmit={handleSubmit} className="flex items-end gap-2">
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
