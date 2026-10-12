import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';
import { invalidateItems } from '../../item/itemQueries';

export type Trial = components['schemas']['Trial'];
type TrialList = components['schemas']['TrialList'];
type TrialNeed = components['schemas']['TrialNeed'];
type TrialExtension = components['schemas']['TrialExtension'];
type TrialEnd = components['schemas']['TrialEnd'];
export type TrialOutcome = TrialEnd['outcome'];

/** The text of `not_found` for an action on a trial: it ended, on another device or before. */
export const TRIAL_ENDED_MESSAGE = 'This trial has ended already.';

/** The most characters of what the item was needed for, the API's limit: a note's 500 less the
 * date prefix of the note that the action writes. */
export const MAX_NEED_LENGTH = 461;

const TRIALS_QUERY_KEY = ['decluttering', 'trials'] as const;

/** Read the trials again, after a decluttering session started one. */
export const invalidateTrials = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: TRIALS_QUERY_KEY });

const getTrials = async (): Promise<Trial[]> =>
  (await apiRequest<TrialList>('/api/decluttering/trials')).trials;

/** The active trials, the one that ends first at the top. */
export const useTrials = () => useQuery({ queryKey: TRIALS_QUERY_KEY, queryFn: getTrials });

const trialPath = (trialId: string, action: 'needed' | 'extend' | 'end') =>
  `/api/decluttering/trials/${trialId}/${action}`;

const replaceTrial = (queryClient: QueryClient, trial: Trial) =>
  queryClient.setQueryData<Trial[]>(TRIALS_QUERY_KEY, (trials) =>
    trials?.map((stored) => (stored.id === trial.id ? trial : stored)),
  );

const useTrialMutation = <TVariables, TData>(
  mutationFn: (variables: TVariables) => Promise<TData>,
  onSuccess: (queryClient: QueryClient, data: TData, variables: TVariables) => void,
) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: (data, variables) => onSuccess(queryClient, data, variables),
    // The list is fetched again either way: an extension may change the order, and a trial that
    // ended on another device answers 404 and is gone from the list.
    onSettled: () => void queryClient.invalidateQueries({ queryKey: TRIALS_QUERY_KEY }),
  });
};

/** The item was needed: the API writes a note on the item, so the item queries are refetched. */
export const useRecordNeed = () =>
  useTrialMutation(
    ({ trialId, what }: { trialId: string; what: string }) =>
      apiRequest<Trial>(trialPath(trialId, 'needed'), {
        method: 'POST',
        json: { what } satisfies TrialNeed,
      }),
    (queryClient, trial) => {
      replaceTrial(queryClient, trial);
      void invalidateItems(queryClient);
    },
  );

/** Move the trial's last day, `endsOn` as `YYYY-MM-DD`. */
export const useExtendTrial = () =>
  useTrialMutation(
    ({ trialId, endsOn }: { trialId: string; endsOn: string }) =>
      apiRequest<Trial>(trialPath(trialId, 'extend'), {
        method: 'POST',
        json: { endsOn } satisfies TrialExtension,
      }),
    replaceTrial,
  );

/** End the trial with the decision. The item stays in the catalog. */
export const useEndTrial = () =>
  useTrialMutation(
    ({ trialId, outcome }: { trialId: string; outcome: TrialOutcome }) =>
      apiRequest<void>(trialPath(trialId, 'end'), {
        method: 'POST',
        json: { outcome } satisfies TrialEnd,
      }),
    (queryClient, _data, { trialId }) =>
      queryClient.setQueryData<Trial[]>(TRIALS_QUERY_KEY, (trials) =>
        trials?.filter((stored) => stored.id !== trialId),
      ),
  );
