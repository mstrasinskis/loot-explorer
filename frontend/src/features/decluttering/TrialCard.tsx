import type React from 'react';
import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { type ErrorCode, userMessage } from '../../api/errors';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { MAX_ITEM_NOTES } from '../../item/note';
import { routes } from '../../routes';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import { daysBetween, formatDay, isoDay } from './dates';
import { MAX_NEED_LENGTH, TRIAL_ENDED_MESSAGE, type Trial, useRecordNeed } from './trialsApi';

const NEED_MESSAGES: Partial<Record<ErrorCode, string>> = {
  not_found: TRIAL_ENDED_MESSAGE,
  // The card keeps the text within its limit, so what is left is the item's limit of notes.
  invalid_request: `The item has its ${MAX_ITEM_NOTES} notes already. Delete one to add this.`,
};

type TrialCardProps = {
  trial: Trial;
};

/**
 * One active trial as a row: the item, until when the person lives without it and with what
 * instead, and the actions. "Needed it" takes what for and writes it as a note on the item, and
 * "Finish" opens the end of the trial, the screen of the decision. Once the last day has come,
 * the row says how long the trial ran, and "How did it go" opens that screen.
 */
const TrialCard: React.FC<TrialCardProps> = ({ trial }) => {
  const [needed, setNeeded] = useState(false);
  const [what, setWhat] = useState('');
  const recordNeed = useRecordNeed();
  const done = trial.endsOn <= isoDay(new Date());
  const days = daysBetween(trial.startedAt, trial.endsOn);

  const switchTo = (nextNeeded: boolean) => {
    recordNeed.reset();
    setNeeded(nextNeeded);
  };

  const saveNeed = (event: React.FormEvent) => {
    event.preventDefault();
    recordNeed.mutate(
      { trialId: trial.id, what: what.trim() },
      {
        onSuccess: () => {
          setWhat('');
          switchTo(false);
        },
      },
    );
  };

  const error =
    recordNeed.error &&
    userMessage(recordNeed.error, 'The note could not be saved. Try again.', NEED_MESSAGES);

  return (
    <li data-test-id="trial-card" className="flex flex-col gap-3 py-3">
      <div className="flex items-center gap-3">
        <Link
          to={routes.item(trial.itemId)}
          data-test-id="trial-item-link"
          className="flex min-w-0 flex-1 items-center gap-3"
        >
          <StoredItemThumbnail
            itemId={trial.itemId}
            name={trial.itemName}
            photoVersion={trial.itemPhotoVersion}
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
        {done && (
          <Button asChild variant="ghost" className="-mr-3 gap-1 px-3">
            <Link to={routes.trial(trial.id)} data-test-id="trial-finish-button">
              How did it go
              <ChevronRight aria-hidden="true" />
            </Link>
          </Button>
        )}
      </div>
      {!done && !needed && (
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => switchTo(true)}
            data-test-id="trial-needed-button"
          >
            Needed it
          </Button>
          <Button asChild variant="outline" size="sm">
            <Link to={routes.trial(trial.id)} data-test-id="trial-finish-button">
              Finish
            </Link>
          </Button>
        </div>
      )}
      {needed && (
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
            disabled={recordNeed.isPending || what.trim() === ''}
            data-test-id="trial-need-save-button"
          >
            {recordNeed.isPending ? 'Saving…' : 'Save'}
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => switchTo(false)}>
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
