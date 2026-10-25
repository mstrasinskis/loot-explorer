import type React from 'react';
import { Link } from 'react-router-dom';
import LoadError from '../../components/app/LoadError';
import { routes } from '../../routes';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import { daysBetween, isoDay } from './dates';
import { useTrials } from './trialsApi';

/**
 * The active trials in the column of the decluttering page, each with the day it has reached, as
 * links to the end of the trial, or nothing while there is none.
 */
const DeclutteringTrials: React.FC = () => {
  const trials = useTrials();
  if (trials.isPending || (trials.isSuccess && trials.data.length === 0)) return null;
  const today = isoDay(new Date());
  return (
    <section
      data-test-id="decluttering-trials"
      aria-labelledby="decluttering-trials-heading"
      className="flex flex-col gap-2"
    >
      <h2 id="decluttering-trials-heading" className="text-sm text-muted-foreground">
        Trials
      </h2>
      {trials.isError ? (
        <LoadError
          error={trials.error}
          message="The trials could not be loaded."
          onRetry={() => trials.refetch()}
          testId="decluttering-trials-error"
        />
      ) : (
        <ul className="-mx-3 flex flex-col gap-1">
          {trials.data.map((trial) => {
            const days = Math.max(daysBetween(trial.startedAt, trial.endsOn), 1);
            const passed = Math.min(Math.max(daysBetween(trial.startedAt, today), 0), days);
            return (
              <li key={trial.id}>
                <Link
                  to={routes.trial(trial.id)}
                  data-test-id="decluttering-trial-link"
                  className="flex flex-col gap-2 rounded-2xl px-3 py-2 transition-colors duration-150 hover:bg-accent"
                >
                  <span className="flex items-center gap-3">
                    <StoredItemThumbnail
                      itemId={trial.itemId}
                      name={trial.itemName}
                      photoVersion={trial.itemPhotoVersion}
                      alt=""
                      className="size-12 rounded-lg"
                    />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{trial.itemName}</span>
                      <span className="block text-sm text-muted-foreground">
                        {trial.endsOn <= today
                          ? `${days} ${days === 1 ? 'day' : 'days'}, done`
                          : `Day ${passed + 1} of ${days}`}
                      </span>
                    </span>
                  </span>
                  {/* The line under it says the same in words. */}
                  <progress
                    value={passed}
                    max={days}
                    aria-hidden="true"
                    className="h-1 w-full appearance-none overflow-hidden rounded-full bg-border [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-border [&::-webkit-progress-value]:bg-primary"
                  />
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};

export default DeclutteringTrials;
