import type React from 'react';
import LoadError from '../../components/app/LoadError';
import TrialCard from './TrialCard';
import { useTrials } from './trialsApi';

/** The active trials at the top of the home page, or nothing while there is none. */
const TrialCards: React.FC = () => {
  const trials = useTrials();
  if (trials.isPending || (trials.isSuccess && trials.data.length === 0)) return null;
  return (
    <section
      data-test-id="trial-cards"
      aria-labelledby="trial-cards-heading"
      className="mx-auto flex w-full max-w-3xl flex-col gap-3 px-4 pt-6 md:px-8"
    >
      <h2 id="trial-cards-heading" className="theme-heading text-lg font-bold">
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
        <ul className="flex flex-col gap-3">
          {trials.data.map((trial) => (
            <TrialCard key={trial.id} trial={trial} />
          ))}
        </ul>
      )}
    </section>
  );
};

export default TrialCards;
