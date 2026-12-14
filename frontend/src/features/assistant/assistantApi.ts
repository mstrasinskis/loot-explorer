import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest, apiRequestEvents } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';

export type AssistantRequest = components['schemas']['AssistantRequest'];
export type AssistantResponse = components['schemas']['AssistantResponse'];
/** One exchange of the conversation, the person's message with its answer, as the server keeps it. */
export type Exchange = components['schemas']['AssistantMessage'];
type AssistantConversation = components['schemas']['AssistantConversation'];
export type ToolCall = components['schemas']['ToolCall'];
export type WeatherWindow = components['schemas']['WeatherWindow'];
/** What a search for the things that could replace each other found. */
export type Replaceable = components['schemas']['Replaceable'];
/** Where such a search stands, while it compares pairs of things. */
export type SearchProgress = components['schemas']['AssistantProgressEvent'];
export type Location = components['schemas']['Location'];
type AssistantEvent =
  | components['schemas']['AssistantStepEvent']
  | components['schemas']['AssistantProgressEvent']
  | components['schemas']['AssistantAnswerEvent']
  | components['schemas']['AssistantErrorEvent'];

// The backend's caps: a message's length, and the most exchanges the server keeps, which the
// cached conversation keeps too. The server folds the older ones into the summary of the
// conversation after an answer, so a reload may show fewer than the cache did.
export const MAX_MESSAGE_LENGTH = 4_000;
const MAX_STORED_EXCHANGES = 40;

const PATH = '/api/assistant/messages';
const CONVERSATION_QUERY_KEY = ['assistant', 'conversation'] as const;

// Longer than the backend's 90 s deadline for a run, so that its provider_timeout arrives first.
const ASSISTANT_TIMEOUT_MS = 100_000;
// What a search for replaceable things may take besides, the backend's three minutes: a run
// gets them once its search has started.
const SEARCH_TIMEOUT_MS = 180_000;

const UNAVAILABLE_MESSAGE = 'The assistant is unavailable right now. Try again later.';
const NO_ANSWER_MESSAGE = 'The assistant could not work out an answer. Try asking differently.';
const CLEAR_FAILED_MESSAGE = 'The chat could not be cleared. Try again.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_request: 'The assistant could not take this message.',
  invalid_model_output: NO_ANSWER_MESSAGE,
  call_limit_exceeded: NO_ANSWER_MESSAGE,
  provider_timeout: 'The assistant took too long to answer. Try again.',
};

/** The date of today where the person is, as YYYY-MM-DD, from which the assistant resolves "tomorrow". */
export const localDate = (now: Date = new Date()): string => {
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
};

const getConversation = async (): Promise<Exchange[]> =>
  (await apiRequest<AssistantConversation>(PATH)).messages;

/** The conversation as the server keeps it: its latest exchanges, oldest first. */
export const useConversation = () =>
  useQuery({ queryKey: CONVERSATION_QUERY_KEY, queryFn: getConversation });

/** Put an exchange that the assistant just answered at the end of the cached conversation, as the server did. */
export const appendExchange = (queryClient: QueryClient, exchange: Exchange) =>
  queryClient.setQueryData<Exchange[]>(CONVERSATION_QUERY_KEY, (stored) =>
    [...(stored ?? []), exchange].slice(-MAX_STORED_EXCHANGES),
  );

export type OutgoingMessage = {
  /** The message's ID, which the chat makes, so that a retry finds the answer the server stored. */
  id: string;
  text: string;
  /** The person's location, once they have shared it in this conversation, for the weather. */
  location: Location | null;
};

type RunListeners = {
  /** Called with each tool call of the run, once it has ended. */
  onStep: (call: ToolCall) => void;
  /** Called with the state of a search for replaceable things, as it starts and as it goes on. */
  onProgress: (progress: SearchProgress) => void;
};

/**
 * Send a message, with the date of today and the location when the person has shared it, pass
 * the run's tool calls and the progress of its search to the listeners, and return the
 * assistant's answer. The server puts the conversation before the message. A failure throws an
 * Error whose message is for the user.
 */
export const sendMessage = async (
  { id, text, location }: OutgoingMessage,
  { onStep, onProgress }: RunListeners,
): Promise<AssistantResponse> => {
  const body: AssistantRequest = { id, text, today: localDate() };
  if (location !== null) body.location = location;
  // The request's deadline, which a search moves once, when it starts.
  const deadline = new AbortController();
  const expire = () => deadline.abort(new DOMException('The request timed out.', 'TimeoutError'));
  let timer = setTimeout(expire, ASSISTANT_TIMEOUT_MS);
  let searching = false;
  try {
    const { answer } = await apiRequestEvents<AssistantEvent, 'answer'>(PATH, {
      method: 'POST',
      json: body,
      signal: deadline.signal,
      last: 'answer',
      onEvent: (event) => {
        if (event.type === 'step') {
          onStep(event.toolCall);
          return;
        }
        if (!searching) {
          searching = true;
          clearTimeout(timer);
          timer = setTimeout(expire, ASSISTANT_TIMEOUT_MS + SEARCH_TIMEOUT_MS);
        }
        onProgress(event);
      },
    });
    return answer;
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, ERROR_MESSAGES));
  } finally {
    clearTimeout(timer);
  }
};

const clearConversation = async (): Promise<void> => {
  try {
    await apiRequest<void>(PATH, { method: 'DELETE' });
  } catch (error) {
    throw new Error(userMessage(error, CLEAR_FAILED_MESSAGE));
  }
};

/** Clear the conversation on the server, and the cached one with it. A failure's message is for the user. */
export const useClearConversation = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: clearConversation,
    onSuccess: () => queryClient.setQueryData<Exchange[]>(CONVERSATION_QUERY_KEY, []),
  });
};
