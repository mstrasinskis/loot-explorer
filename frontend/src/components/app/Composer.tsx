import type React from 'react';
import { useEffect, useRef, useState } from 'react';
import { ArrowUp } from 'lucide-react';
import { DictationButton, DictationStatus } from '../../features/dictation/DictationControls';
import { appendDictated, useDictation } from '../../features/dictation/useDictation';
import { cn } from '../../lib/utils';
import { Button } from '../ui/button';

type ComposerProps = {
  value: string;
  onChange: (value: string) => void;
  /** Sends the text. Enter sends it too, and Shift+Enter breaks the line. */
  onSend: () => void;
  /**
   * Holds the send, Enter and a new dictation while a message is on its way. The text stays
   * editable, and keeps its focus, so that the person can write the next message meanwhile.
   */
  busy: boolean;
  /** The text's accessible name. */
  label: string;
  placeholder: string;
  maxLength: number;
  /** A button before the text, such as the camera. */
  leading?: React.ReactNode;
  /** The send button is heather on a screen with no heather action of its own. */
  sendVariant?: 'heather' | 'default';
  inputTestId: string;
  sendTestId: string;
  className?: string;
  /** Focuses the text, with the caret at its end, each time it changes. */
  focusRequest?: number;
};

/**
 * The pill at the foot of a chat: the text, which grows with its lines, the microphone, whose
 * dictation joins the text for the person to edit and send, and the send button.
 */
const Composer: React.FC<ComposerProps> = ({
  value,
  onChange,
  onSend,
  busy,
  label,
  placeholder,
  maxLength,
  leading,
  sendVariant = 'heather',
  inputTestId,
  sendTestId,
  className,
  focusRequest,
}) => {
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const [multiline, setMultiline] = useState(false);
  // The text as it is when a transcription arrives, with what the person typed meanwhile
  const valueRef = useRef(value);
  useEffect(() => {
    valueRef.current = value;
  });
  const dictation = useDictation((text) =>
    onChange(appendDictated(valueRef.current, text, maxLength)),
  );

  useEffect(() => {
    const input = inputRef.current;
    if (input === null) return;
    // The empty text is one line high, and a taller one rounds the composer less.
    const oneLine = input.offsetHeight;
    const observer = new ResizeObserver(() => setMultiline(input.offsetHeight > oneLine));
    observer.observe(input);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const input = inputRef.current;
    if (!focusRequest || input === null) return;
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  }, [focusRequest]);

  const send = () => {
    if (busy) return;
    onSend();
    // The send button, which the empty text disables, would leave the focus nowhere.
    inputRef.current?.focus();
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
    <form onSubmit={handleSubmit} className={className}>
      <DictationStatus dictation={dictation} />
      {/* The text has no outline of its own: the composer draws it around the whole pill. */}
      <div
        className={cn(
          'flex items-end gap-2 bg-muted p-1.5 has-[textarea:focus-visible]:outline-2 has-[textarea:focus-visible]:outline-offset-2 has-[textarea:focus-visible]:outline-ring',
          multiline ? 'rounded-3xl' : 'rounded-full',
        )}
      >
        {leading}
        <textarea
          ref={inputRef}
          name="message"
          data-test-id={inputTestId}
          value={value}
          onChange={(event) => {
            dictation.dismissError();
            onChange(event.target.value);
          }}
          onKeyDown={handleKeyDown}
          maxLength={maxLength}
          placeholder={placeholder}
          aria-label={label}
          rows={1}
          className="field-sizing-content max-h-40 min-w-0 flex-1 resize-none bg-transparent px-2 py-2.5 text-base outline-none placeholder:text-muted-foreground"
        />
        <DictationButton dictation={dictation} disabled={busy} />
        <Button
          type="submit"
          variant={sendVariant}
          size="icon"
          aria-label="Send"
          data-test-id={sendTestId}
          disabled={busy || value.trim() === ''}
        >
          <ArrowUp aria-hidden="true" />
        </Button>
      </div>
    </form>
  );
};

export default Composer;
