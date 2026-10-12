import type React from 'react';
import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { type ErrorCode, userMessage } from '../../api/errors';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { MAX_ITEM_NOTES } from '../../item/note';
import { routes } from '../../routes';
import ItemThumbnail from '../inventory/ItemThumbnail';
import { daysBetween, formatDay, isoDay } from './dates';
import {
  MAX_NEED_LENGTH,
  type Trial,
  useEndTrial,
  useExtendTrial,
  useRecordNeed,
} from './trialsApi';

/** The most days a trial runs from today, the API's limit. */
const MAX_TRIAL_DAYS = 365;

type Mode = 'idle' | 'needed' | 'finish' | 'extend';

const daysFromToday = (days: number): string => {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return isoDay(date);
};

const ENDED_MESSAGE = 'This trial has ended already.';

const NEED_MESSAGES: Partial<Record<ErrorCode, string>> = {
  not_found: ENDED_MESSAGE,
  // The card keeps the text within its limit, so what is left is the item's limit of notes.
  invalid_request: `The item has its ${MAX_ITEM_NOTES} notes already. Delete one to add this.`,
};

const EXTENSION_MESSAGES: Partial<Record<ErrorCode, string>> = {
  not_found: ENDED_MESSAGE,
  // The API decides the day by the UTC date, which differs from the local one around midnight.
  invalid_request: 'Pick a day after today, at most a year ahead.',
};

const END_MESSAGES: Partial<Record<ErrorCode, string>> = { not_found: ENDED_MESSAGE };

type TrialCardProps = {
  trial: Trial;
};

/**
 * One active trial as a row: the item, until when the person lives without it and with what
 * instead, and the actions. "Needed it" takes what for and writes it as a note on the item, and
 * "Finish" asks for the decision, keep or part, or moves the last day instead. Once the last day
 * has come, the row says how long the trial ran, and "How did it go" asks for the decision.
 */
const TrialCard: React.FC<TrialCardProps> = ({ trial }) => {
  const [mode, setMode] = useState<Mode>('idle');
  const [what, setWhat] = useState('');
  const [endsOn, setEndsOn] = useState(trial.endsOn);
  const recordNeed = useRecordNeed();
  const extendTrial = useExtendTrial();
  const endTrial = useEndTrial();
  const pending = recordNeed.isPending || extendTrial.isPending || endTrial.isPending;
  const minDay = daysFromToday(1);
  const maxDay = daysFromToday(MAX_TRIAL_DAYS);
  const done = trial.endsOn <= isoDay(new Date());
  const days = daysBetween(trial.startedAt, trial.endsOn);

  const switchTo = (next: Mode) => {
    recordNeed.reset();
    extendTrial.reset();
    endTrial.reset();
    setMode(next);
  };

  const saveNeed = (event: React.FormEvent) => {
    event.preventDefault();
    recordNeed.mutate(
      { trialId: trial.id, what: what.trim() },
      {
        onSuccess: () => {
          setWhat('');
          switchTo('idle');
        },
      },
    );
  };

  const saveExtension = (event: React.FormEvent) => {
    event.preventDefault();
    extendTrial.mutate({ trialId: trial.id, endsOn }, { onSuccess: () => switchTo('idle') });
  };

  const error =
    mode === 'needed'
      ? recordNeed.error &&
        userMessage(recordNeed.error, 'The note could not be saved. Try again.', NEED_MESSAGES)
      : mode === 'extend'
        ? extendTrial.error &&
          userMessage(
            extendTrial.error,
            'The trial could not be extended. Try again.',
            EXTENSION_MESSAGES,
          )
        : endTrial.error &&
          userMessage(endTrial.error, 'The trial could not be ended. Try again.', END_MESSAGES);

  return (
    <li data-test-id="trial-card" className="flex flex-col gap-3 py-3">
      <div className="flex items-center gap-3">
        <Link
          to={routes.item(trial.itemId)}
          data-test-id="trial-item-link"
          className="flex min-w-0 flex-1 items-center gap-3"
        >
          <ItemThumbnail
            name={trial.itemName}
            photo={trial.itemThumbnail}
            alt=""
            className="size-12 rounded-lg"
          />
          <span className="min-w-0">
            <span data-test-id="trial-terms" className="block text-sm text-muted-foreground">
              {done
                ? `${days} ${days === 1 ? 'day' : 'days'} without it, done`
                : `Living without it until ${formatDay(trial.endsOn)}${
                    trial.substitutes !== '' ? `, with ${trial.substitutes} instead` : ''
                  }`}
            </span>
            <span className="block truncate font-medium">{trial.itemName}</span>
          </span>
        </Link>
        {done && mode === 'idle' && (
          <Button
            type="button"
            variant="ghost"
            onClick={() => switchTo('finish')}
            data-test-id="trial-finish-button"
            className="-mr-3 gap-1 px-3"
          >
            How did it go
            <ChevronRight aria-hidden="true" />
          </Button>
        )}
      </div>
      {!done && mode === 'idle' && (
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => switchTo('needed')}
            data-test-id="trial-needed-button"
          >
            Needed it
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => switchTo('finish')}
            data-test-id="trial-finish-button"
          >
            Finish
          </Button>
        </div>
      )}
      {mode === 'needed' && (
        <form onSubmit={saveNeed} className="flex flex-wrap items-center gap-2">
          <Input
            value={what}
            onChange={(event) => setWhat(event.currentTarget.value)}
            placeholder="What for?"
            aria-label="What the item was needed for"
            maxLength={MAX_NEED_LENGTH}
            autoFocus
            className="min-w-48 flex-1"
            data-test-id="trial-need-input"
          />
          <Button
            type="submit"
            size="sm"
            disabled={pending || what.trim() === ''}
            data-test-id="trial-need-save-button"
          >
            {recordNeed.isPending ? 'Saving…' : 'Save'}
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => switchTo('idle')}>
            Cancel
          </Button>
        </form>
      )}
      {mode === 'finish' && (
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={pending}
            onClick={() => endTrial.mutate({ trialId: trial.id, outcome: 'keep' })}
            data-test-id="trial-keep-button"
          >
            Keep it
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={pending}
            onClick={() => endTrial.mutate({ trialId: trial.id, outcome: 'part' })}
            data-test-id="trial-part-button"
          >
            Part with it
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={pending}
            onClick={() => switchTo('extend')}
            data-test-id="trial-extend-button"
          >
            Extend…
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => switchTo('idle')}>
            Cancel
          </Button>
        </div>
      )}
      {mode === 'extend' && (
        <form onSubmit={saveExtension} className="flex flex-wrap items-center gap-2">
          <Input
            type="date"
            value={endsOn}
            onChange={(event) => setEndsOn(event.currentTarget.value)}
            min={minDay}
            max={maxDay}
            aria-label="The new last day of the trial"
            className="w-auto"
            data-test-id="trial-ends-on-input"
          />
          <Button
            type="submit"
            size="sm"
            disabled={pending || endsOn < minDay || endsOn > maxDay}
            data-test-id="trial-extend-save-button"
          >
            {extendTrial.isPending ? 'Saving…' : 'Save'}
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => switchTo('finish')}>
            Cancel
          </Button>
        </form>
      )}
      {error && (
        <p role="alert" data-test-id="trial-error" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </li>
  );
};

export default TrialCard;
