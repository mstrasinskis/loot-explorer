import {
  type QueryClient,
  skipToken,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { useState } from 'react';
import { apiRequest, apiRequestEvents } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { invalidateItems } from '../../item/itemQueries';
import { MAX_MESSAGE_LENGTH } from '../assistant/assistantApi';
import { invalidateProfile } from '../settings/profileApi';
import { invalidateTrials } from './trialsApi';

export type DeclutteringSession = components['schemas']['DeclutteringSession'];
export type DeclutteringSessionSummary = components['schemas']['DeclutteringSessionSummary'];
export type DeclutteringTurn = components['schemas']['DeclutteringTurn'];
type DeclutteringMessage = components['schemas']['DeclutteringMessage'];
export type Target = components['schemas']['Target'];
export type Assessment = components['schemas']['Assessment'];
/** What the person decided when closing a session: to keep the item, or to skip it for now. */
export type SessionOutcome = NonNullable<DeclutteringSessionSummary['outcome']>;
type DeclutteringTurnResult = components['schemas']['DeclutteringTurnResult'];
type DeclutteringSessionList = components['schemas']['DeclutteringSessionList'];
type DeclutteringSessionStart = components['schemas']['DeclutteringSessionStart'];
type DeclutteringSessionClose = components['schemas']['DeclutteringSessionClose'];
type DeclutteringMessageInput = components['schemas']['DeclutteringMessageInput'];
type DeclutteringStepEvent = components['schemas']['DeclutteringStepEvent'];
type DeclutteringNothingEvent = components['schemas']['DeclutteringNothingEvent'];
type DeclutteringStartEvent =
  | DeclutteringStepEvent
  | components['schemas']['DeclutteringSessionEvent']
  | DeclutteringNothingEvent
  | components['schemas']['DeclutteringErrorEvent'];

/** A step of a start, as its stream reports it: the search, the assessment, the opening turn. */
export type StartStep = DeclutteringStepEvent['step'];

/**
 * What a start ends with: the session it opened, or found open on the item, or nothing to show,
 * with the reason and what the assessment billed.
 */
type StartResult = { type: 'session'; session: DeclutteringSession } | DeclutteringNothingEvent;

// A message of a session has the assistant's limit.
export { MAX_MESSAGE_LENGTH };

const SESSIONS_QUERY_KEY = ['decluttering', 'sessions'] as const;
// Not under the list's key, so that a refetch of the list leaves the open session alone.
const sessionQueryKey = (sessionId: string) => ['decluttering', 'session', sessionId] as const;

// Longer than the backend's 120 s deadline for a turn, so the backend's 504 arrives first.
const TURN_TIMEOUT_MS = 130_000;
// Longer than the backend's 120 s for the assessment and 120 s for the opening turn, so the
// backend's error event arrives first.
const START_TIMEOUT_MS = 250_000;

const UNAVAILABLE_MESSAGE = 'Decluttering is unavailable right now. Try again later.';
const NO_TURN_MESSAGE = 'The session could not work out its turn. Try again.';
const NO_START_MESSAGE = 'The session could not be worked out. Try again.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const TURN_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_model_output: NO_TURN_MESSAGE,
  call_limit_exceeded: NO_TURN_MESSAGE,
  provider_timeout: 'The session took too long. Try again.',
};
const START_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_model_output: NO_START_MESSAGE,
  sensitive_content: NO_START_MESSAGE,
  call_limit_exceeded: NO_START_MESSAGE,
  provider_timeout: 'The start took too long. Try again.',
  invalid_request: 'Some of these things are no longer in the catalog.',
};
const SEND_MESSAGES: Partial<Record<ErrorCode, string>> = {
  ...TURN_MESSAGES,
  not_found: 'This session is gone.',
  // The page keeps the text within its limits, so what is left is a closed session.
  invalid_request: 'This session is closed. Reload the page.',
};

/** What a start that opened no session says, by its reason. */
export const NOTHING_LINES: Record<DeclutteringNothingEvent['reason'], string> = {
  no_replacements:
    'Nothing stands out: among the things not kept, skipped or in a trial, none has another that could replace it.',
  no_recommendation:
    'Nothing stands out: each thing that has a replacement still does something for you that the replacement does not.',
};

const getSessions = async (): Promise<DeclutteringSessionSummary[]> =>
  (await apiRequest<DeclutteringSessionList>('/api/decluttering/sessions')).sessions;

/** The account's sessions, the open ones first, then by their last turn. */
export const useSessions = () => useQuery({ queryKey: SESSIONS_QUERY_KEY, queryFn: getSessions });

const sessionPath = (sessionId: string) => `/api/decluttering/sessions/${sessionId}`;

/** One session with its turns, or none while `sessionId` is undefined. */
export const useSession = (sessionId: string | undefined) =>
  useQuery({
    queryKey: sessionQueryKey(sessionId ?? ''),
    queryFn:
      sessionId === undefined
        ? skipToken
        : () => apiRequest<DeclutteringSession>(sessionPath(sessionId)),
  });

/**
 * What a turn's tools wrote is read again where the app shows it: the item queries for a note on
 * an item, the profile for a note about the person, and the trials for a trial.
 */
const refetchWrites = (queryClient: QueryClient, turn: DeclutteringTurn) => {
  if (turn.savedNotes.some((note) => note.itemId !== null)) void invalidateItems(queryClient);
  if (turn.savedNotes.some((note) => note.itemId === null)) void invalidateProfile(queryClient);
  if (turn.trials.length > 0) void invalidateTrials(queryClient);
};

/**
 * Start a session: find the thing to let go among `itemIds`, the items the assistant named, or
 * among the whole catalog with null, and open the session on it, following the start's steps
 * through `onStep`. The answer holds the session with its opening turn, or the reason nothing
 * stands out. A failure throws an Error whose message is for the user.
 */
const startSession = async (
  itemIds: string[] | null,
  onStep: (step: StartStep) => void,
): Promise<StartResult> => {
  try {
    const event = await apiRequestEvents<DeclutteringStartEvent, 'session' | 'nothing'>(
      '/api/decluttering/sessions',
      {
        method: 'POST',
        json: itemIds === null ? undefined : ({ itemIds } satisfies DeclutteringSessionStart),
        signal: AbortSignal.timeout(START_TIMEOUT_MS),
        last: ['session', 'nothing'],
        onEvent: (step) => onStep(step.step),
      },
    );
    if (event.type === 'nothing') return event;
    const { usage: _usage, ...session } = event.session;
    return { type: 'session', session };
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, START_MESSAGES));
  }
};

/**
 * The start of a session as a mutation, and `step`, the step the start is at while it runs. A
 * session the start opened goes into the query's cache.
 */
export const useStartSession = () => {
  const queryClient = useQueryClient();
  const [step, setStep] = useState<StartStep | null>(null);
  const start = useMutation({
    mutationFn: (itemIds: string[] | null) => startSession(itemIds, setStep),
    onMutate: () => setStep(null),
    // A failed start shows its message at once, and the person decides.
    retry: false,
    onSuccess: (result) => {
      if (result.type !== 'session') return;
      queryClient.setQueryData(sessionQueryKey(result.session.id), result.session);
      void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
      for (const message of result.session.messages) refetchWrites(queryClient, message.turn);
    },
  });
  return { start, step };
};

const sendMessage = async (sessionId: string, text: string): Promise<DeclutteringMessage> => {
  try {
    const { usage, ...turn } = await apiRequest<DeclutteringTurnResult>(
      `${sessionPath(sessionId)}/messages`,
      {
        method: 'POST',
        json: { text } satisfies DeclutteringMessageInput,
        signal: AbortSignal.timeout(TURN_TIMEOUT_MS),
      },
    );
    return { text, turn, usage };
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, SEND_MESSAGES));
  }
};

/**
 * Send the person's message to the session. The exchange, with what its turn billed, joins the
 * session in the query's cache.
 */
export const useSendMessage = (sessionId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => sendMessage(sessionId, text),
    retry: false,
    onSuccess: (message) => {
      queryClient.setQueryData<DeclutteringSession>(
        sessionQueryKey(sessionId),
        (session) => session && { ...session, messages: [...session.messages, message] },
      );
      void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
      refetchWrites(queryClient, message.turn);
    },
  });
};

const closeSession = (sessionId: string, outcome: SessionOutcome | null) =>
  apiRequest<void>(`${sessionPath(sessionId)}/close`, {
    method: 'POST',
    json: { outcome } satisfies DeclutteringSessionClose,
  });

/**
 * Close the session with the person's decision, or with none. It stays readable, and takes no
 * more messages. The server keeps the first decision, and so does the cache.
 */
export const useCloseSession = (sessionId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (outcome: SessionOutcome | null) => closeSession(sessionId, outcome),
    onSuccess: (_data, outcome) => {
      queryClient.setQueryData<DeclutteringSession>(
        sessionQueryKey(sessionId),
        (session) =>
          session && { ...session, status: 'closed', outcome: session.outcome ?? outcome },
      );
      void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY_KEY });
    },
  });
};
