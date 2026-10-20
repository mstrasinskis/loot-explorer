import type React from 'react';
import { Mic, Square } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { type Dictation, MAX_RECORDING_SECONDS } from './useDictation';

const clock = (seconds: number): string =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

type DictationButtonProps = {
  dictation: Dictation;
  /** The composer's own state: a message on its way leaves a recording running. */
  disabled: boolean;
};

/** The composer's microphone, which turns into the stop button while it records. */
export const DictationButton: React.FC<DictationButtonProps> = ({ dictation, disabled }) =>
  dictation.phase === 'recording' ? (
    <Button
      type="button"
      size="icon"
      aria-label="Stop recording"
      data-test-id="dictation-stop"
      onClick={dictation.stop}
    >
      <Square aria-hidden="true" className="fill-current" />
    </Button>
  ) : (
    <Button
      type="button"
      variant="on-muted"
      size="icon"
      aria-label="Dictate"
      data-test-id="dictation-start"
      disabled={disabled || dictation.phase !== 'idle'}
      onClick={() => void dictation.start()}
    >
      <Mic aria-hidden="true" />
    </Button>
  );

type DictationStatusProps = {
  dictation: Dictation;
};

/**
 * The line above the composer: the recording's time, or the transcription, with Cancel, or why
 * the last dictation failed.
 */
export const DictationStatus: React.FC<DictationStatusProps> = ({ dictation }) => {
  const { phase, seconds, error, cancel } = dictation;
  if (phase === 'recording' || phase === 'transcribing') {
    return (
      <div className="flex items-center justify-between gap-2 pb-1 pl-4">
        {phase === 'recording' ? (
          <p
            data-test-id="dictation-status"
            className="flex items-center gap-2 text-sm text-muted-foreground"
          >
            <Mic aria-hidden="true" className="size-4 animate-pulse" />
            <span role="status">Recording</span>
            <span className="tabular-nums">
              · {clock(seconds)} of {clock(MAX_RECORDING_SECONDS)}
            </span>
          </p>
        ) : (
          <p
            data-test-id="dictation-status"
            role="status"
            className="animate-pulse text-sm text-muted-foreground"
          >
            Transcribing…
          </p>
        )}
        <Button
          type="button"
          variant="ghost"
          size="sm"
          data-test-id="dictation-cancel"
          onClick={cancel}
        >
          Cancel
        </Button>
      </div>
    );
  }
  return error === null ? null : (
    <p role="alert" data-test-id="dictation-error" className="px-4 pb-2 text-sm text-destructive">
      {error}
    </p>
  );
};
