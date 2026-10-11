import {
  type QueryClient,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { invalidateItems } from '../../item/itemQueries';
import { MAX_MESSAGE_LENGTH } from '../assistant/assistantApi';
import { invalidateProfile } from '../settings/profileApi';
import { invalidateTrials } from './trialsApi';

export type ReviewSession = components['schemas']['ReviewSession'];
type ReviewSessionSummary = components['schemas']['ReviewSessionSummary'];
export type ReviewTurn = components['schemas']['ReviewTurn'];
export type Candidate = components['schemas']['Candidate'];
type ReviewSessionResult = components['schemas']['ReviewSessionResult'];
type ReviewTurnResult = components['schemas']['ReviewTurnResult'];
type ReviewSessionList = components['schemas']['ReviewSessionList'];
type ReviewSessionStart = components['schemas']['ReviewSessionStart'];
type ReviewMessageInput = components['schemas']['ReviewMessageInput'];

// A message of a session has the assistant's limit.
export { MAX_MESSAGE_LENGTH };

const SESSIONS_QUERY_KEY = ['review', 'sessions'] as const;
// Not under the list's key, so that a refetch of the list leaves the open session alone.
const sessionQueryKey = (sessionId: string) => ['review', 'session', sessionId] as const;
const START_MUTATION_KEY = ['review', 'sessions', 'start'] as const;

// Longer than the backend's 120 s deadline for a turn, so the backend's 504 arrives first.
const TURN_TIMEOUT_MS = 130_000;

const UNAVAILABLE_MESSAGE = 'The review is unavailable right now. Try again later.';
const NO_TURN_MESSAGE = 'The review could not work out its turn. Try again.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const TURN_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_model_output: NO_TURN_MESSAGE,
  call_limit_exceeded: NO_TURN_MESSAGE,
  provider_timeout: 'The review took too long. Try again.',
};
const START_MESSAGES: Partial<Record<ErrorCode, string>> = {
  ...TURN_MESSAGES,
  not_found: 'Find excess first: a review starts from a group of the analysis.',
  invalid_request: 'The analysis has changed since this page loaded. Reload the page.',
};
const SEND_MESSAGES: Partial<Record<ErrorCode, string>> = {
  ...TURN_MESSAGES,
  not_found: 'This review is gone.',
  // The page keeps the text within its limits, so what is left is a closed session.
  invalid_request: 'This review is closed. Reload the page.',
};

const getSessions = async (): Promise<ReviewSessionSummary[]> =>
  (await apiRequest<ReviewSessionList>('/api/review/sessions')).sessions;

/** The account's sessions, the open ones first, then by their last turn. */
export const useSessions = () => useQuery({ queryKey: SESSIONS_QUERY_KEY, queryFn: getSessions });

const sessionPath = (sessionId: string) => `/api/review/sessions/${sessionId}`;

/** One session with its turns. */
export const useSession = (sessionId: string) =>
  useQuery({
    queryKey: sessionQueryKey(sessionId),
    queryFn: () => apiRequest<ReviewSession>(sessionPath(sessionId)),
  });

/**
 * What a turn's tools wrote is read again where the app shows it: the item queries for a note on
 * an item, the profile for a note about the person, and the trials for a trial.
 */
const refetchWrites = (queryClient: QueryClient, turn: ReviewTurn) => {
  if (turn.savedNotes.some((note) => note.itemId !== null)) void invalidateItems(queryClient);
  if (turn.savedNotes.some((note) => note.itemId === null)) void invalidateProfile(queryClient);
  if (turn.trials.length > 0) void invalidateTrials(queryClient);
};

/** Start a session on a group of the analysis, by its index. The answer holds the opening turn. */
const startSession = async (groupIndex: number): Promise<ReviewSession> => {
  try {
    const { usage: _usage, ...session } = await apiRequest<ReviewSessionResult>(
      '/api/review/sessions',
      {
        method: 'POST',
        json: { groupIndex } satisfies ReviewSessionStart,
        signal: AbortSignal.timeout(TURN_TIMEOUT_MS),
      },
    );
    return session;
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, START_MESSAGES));
  }
};

export const useStartSession = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: START_MUTATION_KEY,
    mutationFn: startSession,
    // A failed start shows its message at once, and the user decides.
    retry: false,
    onSuccess: (session) => {
      queryClient.setQueryData(sessionQueryKey(session.id), session);
      void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
      for (const message of session.messages) refetchWrites(queryClient, message.turn);
    },
  });
};

/** Whether a session is starting anywhere on the page, so that one starts at a time. */
export const useIsStartingSession = () => useIsMutating({ mutationKey: START_MUTATION_KEY }) > 0;

const sendMessage = async (sessionId: string, text: string): Promise<ReviewTurn> => {
  try {
    const { usage: _usage, ...turn } = await apiRequest<ReviewTurnResult>(
      `${sessionPath(sessionId)}/messages`,
      {
        method: 'POST',
        json: { text } satisfies ReviewMessageInput,
        signal: AbortSignal.timeout(TURN_TIMEOUT_MS),
      },
    );
    return turn;
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, SEND_MESSAGES));
  }
};

/** Send the person's message to the session. The turn joins the session in the query's cache. */
export const useSendMessage = (sessionId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => sendMessage(sessionId, text),
    retry: false,
    onSuccess: (turn, text) => {
      queryClient.setQueryData<ReviewSession>(
        sessionQueryKey(sessionId),
        (session) => session && { ...session, messages: [...session.messages, { text, turn }] },
      );
      void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
      refetchWrites(queryClient, turn);
    },
  });
};

const closeSession = (sessionId: string) =>
  apiRequest<void>(`${sessionPath(sessionId)}/close`, { method: 'POST' });

/** Close the session. It stays readable, and takes no more messages. */
export const useCloseSession = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: closeSession,
    onSuccess: (_data, sessionId) => {
      queryClient.setQueryData<ReviewSession>(
        sessionQueryKey(sessionId),
        (session) => session && { ...session, status: 'closed' },
      );
      void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
    },
  });
};
