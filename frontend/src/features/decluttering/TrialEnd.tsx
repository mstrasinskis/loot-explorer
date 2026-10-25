import type React from 'react';
import { useState } from 'react';
import { X } from 'lucide-react';
import { type ErrorCode, userMessage } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { Dialog, DialogClose, DialogContent, DialogTitle } from '../../components/ui/dialog';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import { daysBetween, isoDay } from './dates';
import {
  TRIAL_ENDED_MESSAGE,
  type TrialOutcome,
  useEndTrial,
  useExtendTrial,
  useTrials,
} from './trialsApi';

/** The most days a trial runs from today, the API's limit. */
const MAX_TRIAL_DAYS = 365;

const daysFromToday = (days: number): string => {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return isoDay(date);
};

const countDays = (days: number): string => `${days} ${days === 1 ? 'day' : 'days'}`;

const EXTENSION_MESSAGES: Partial<Record<ErrorCode, string>> = {
  not_found: TRIAL_ENDED_MESSAGE,
  // The API decides the day by the UTC date, which differs from the local one around midnight.
  invalid_request: 'Pick a day after today, at most a year ahead.',
};

const END_MESSAGES: Partial<Record<ErrorCode, string>> = { not_found: TRIAL_ENDED_MESSAGE };

type TrialEndProps = {
  trialId: string;
  onClose: () => void;
};

/**
 * The end of a trial, full screen on the phone and a dialog on the desktop: the item, how long
 * the person has lived without it, and the decision. "Let it go" ends the trial with `part`,
 * "Bring it back" with `keep`, and "Extend…" moves its last day instead. Each closes the screen.
 */
const TrialEnd: React.FC<TrialEndProps> = ({ trialId, onClose }) => {
  const trials = useTrials();
  const endTrial = useEndTrial();
  const extendTrial = useExtendTrial();
  const [extending, setExtending] = useState(false);
  const [endsOn, setEndsOn] = useState('');
  const trial = trials.data?.find((candidate) => candidate.id === trialId);

  // A decision takes the trial out of the list, or moves its last day, before the route closes
  // the screen, which goes at once instead of showing the change.
  if (endTrial.isSuccess || extendTrial.isSuccess) return null;

  const pending = endTrial.isPending || extendTrial.isPending;
  const today = isoDay(new Date());
  const minDay = daysFromToday(1);
  const maxDay = daysFromToday(MAX_TRIAL_DAYS);

  const switchTo = (nextExtending: boolean) => {
    endTrial.reset();
    extendTrial.reset();
    setExtending(nextExtending);
  };

  const end = (outcome: TrialOutcome) =>
    endTrial.mutate({ trialId, outcome }, { onSuccess: onClose });

  const saveExtension = (event: React.FormEvent) => {
    event.preventDefault();
    extendTrial.mutate({ trialId, endsOn }, { onSuccess: onClose });
  };

  const error = extending
    ? extendTrial.error &&
      userMessage(
        extendTrial.error,
        'The trial could not be extended. Try again.',
        EXTENSION_MESSAGES,
      )
    : endTrial.error &&
      userMessage(endTrial.error, 'The trial could not be ended. Try again.', END_MESSAGES);

  return (
    <Dialog
      open
      onOpenChange={(isOpen) => {
        if (!isOpen) onClose();
      }}
    >
      {/* Full screen on the phone, as the trial's renders show, and a dialog on the desktop. */}
      <DialogContent
        data-test-id="trial-end"
        aria-describedby={undefined}
        showCloseButton={false}
        className="inset-0 flex max-w-none translate-y-0 flex-col gap-0 overflow-y-auto rounded-none p-0 lg:inset-x-6 lg:top-1/2 lg:bottom-auto lg:max-w-md lg:-translate-y-1/2 lg:rounded-3xl"
      >
        <div className="flex h-16 shrink-0 items-center justify-between gap-4 px-6">
          <p className="text-sm text-muted-foreground">
            {trial ? `Trial · ${countDays(daysBetween(trial.startedAt, trial.endsOn))}` : 'Trial'}
          </p>
          <DialogClose asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Close"
              data-test-id="trial-end-close-button"
              className="-mr-3"
            >
              <X aria-hidden="true" className="size-6" />
            </Button>
          </DialogClose>
        </div>
        {trial ? (
          <>
            <div className="flex flex-1 flex-col items-center justify-center gap-6 px-6 py-8 text-center">
              <StoredItemThumbnail
                itemId={trial.itemId}
                name={trial.itemName}
                photoVersion={trial.itemPhotoVersion}
                alt=""
                className="size-28 rounded-3xl font-heading text-4xl"
              />
              <div className="flex flex-col gap-2">
                {/* A trial that ends early counts its days up to today. */}
                <p data-test-id="trial-end-days" className="text-sm text-muted-foreground">
                  {countDays(
                    daysBetween(trial.startedAt, trial.endsOn < today ? trial.endsOn : today),
                  )}{' '}
                  without it
                </p>
                <DialogTitle className="text-2xl text-balance">{trial.itemName}</DialogTitle>
                {trial.substitutes !== '' && (
                  <p className="text-balance text-muted-foreground">
                    In its place: {trial.substitutes}
                  </p>
                )}
              </div>
            </div>
            <div className="flex flex-col gap-2 px-6 pb-6">
              {error && (
                <p
                  role="alert"
                  data-test-id="trial-error"
                  className="pb-2 text-center text-sm text-destructive"
                >
                  {error}
                </p>
              )}
              {extending ? (
                <form onSubmit={saveExtension} className="flex flex-col gap-6">
                  <TextField
                    type="date"
                    label="The new last day"
                    value={endsOn}
                    onChange={setEndsOn}
                    min={minDay}
                    max={maxDay}
                    testId="trial-ends-on-input"
                  />
                  <div className="flex flex-col gap-2">
                    <Button
                      type="submit"
                      size="lg"
                      disabled={pending || endsOn < minDay || endsOn > maxDay}
                      data-test-id="trial-extend-save-button"
                    >
                      {extendTrial.isPending ? 'Saving…' : 'Extend'}
                    </Button>
                    <Button type="button" variant="ghost" onClick={() => switchTo(false)}>
                      Cancel
                    </Button>
                  </div>
                </form>
              ) : (
                <>
                  <Button
                    type="button"
                    variant="heather"
                    size="lg"
                    disabled={pending}
                    onClick={() => end('part')}
                    data-test-id="trial-part-button"
                  >
                    {endTrial.isPending && endTrial.variables.outcome === 'part'
                      ? 'Saving…'
                      : 'Let it go'}
                  </Button>
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      disabled={pending}
                      onClick={() => end('keep')}
                      data-test-id="trial-keep-button"
                    >
                      {endTrial.isPending && endTrial.variables.outcome === 'keep'
                        ? 'Saving…'
                        : 'Bring it back'}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      disabled={pending}
                      onClick={() => {
                        setEndsOn(trial.endsOn);
                        switchTo(true);
                      }}
                      data-test-id="trial-extend-button"
                    >
                      Extend…
                    </Button>
                  </div>
                </>
              )}
            </div>
          </>
        ) : (
          <div className="flex flex-1 flex-col items-center justify-center px-6 py-8 text-center">
            <DialogTitle className="sr-only">Trial</DialogTitle>
            {trials.isError && (
              <LoadError
                error={trials.error}
                message="The trial could not be loaded."
                onRetry={() => trials.refetch()}
                testId="trial-end-error"
              />
            )}
            {trials.isSuccess && (
              <p data-test-id="trial-end-missing" className="text-muted-foreground">
                {TRIAL_ENDED_MESSAGE}
              </p>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default TrialEnd;
