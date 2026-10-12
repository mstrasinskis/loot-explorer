import type React from 'react';
import LoadError from '../../components/app/LoadError';
import TrialCard from './TrialCard';
import { useTrials } from './trialsApi';

/** The active trials at the top of the home page, as rows, or nothing while there is none. */
const TrialCards: React.FC = () => {
  const trials = useTrials();
  if (trials.isPending || (trials.isSuccess && trials.data.length === 0)) return null;
  return (
    <section
      data-test-id="trial-cards"
      aria-labelledby="trial-cards-heading"
      className="mx-auto w-full max-w-3xl px-6 pt-2 lg:px-8"
    >
      <h2 id="trial-cards-heading" className="sr-only">
        Trials
      </h2>
      {trials.isError ? (
        <LoadError
          error={trials.error}
          message="The trials could not be loaded."
          onRetry={() => trials.refetch()}
          testId="trial-cards-error"
        />
      ) : (
        <ul className="divide-y divide-border border-y border-border">
          {trials.data.map((trial) => (
            <TrialCard key={trial.id} trial={trial} />
          ))}
        </ul>
      )}
    </section>
  );
};

export default TrialCards;
