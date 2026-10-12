import { apiRequestEvents } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';

export type ChatMessage = components['schemas']['ChatMessage'];
export type AssistantRequest = components['schemas']['AssistantRequest'];
export type AssistantResponse = components['schemas']['AssistantResponse'];
export type ToolCall = components['schemas']['ToolCall'];
export type Location = components['schemas']['Location'];
type AssistantEvent =
  | components['schemas']['AssistantStepEvent']
  | components['schemas']['AssistantAnswerEvent']
  | components['schemas']['AssistantErrorEvent'];

// The backend's caps. Older turns of a longer conversation are left out of a request.
const MAX_MESSAGES = 20;
export const MAX_MESSAGE_LENGTH = 4_000;

// Longer than the backend's 90 s deadline for a run, so that its provider_timeout arrives first.
const ASSISTANT_TIMEOUT_MS = 100_000;

const UNAVAILABLE_MESSAGE = 'The assistant is unavailable right now. Try again later.';
const NO_ANSWER_MESSAGE = 'The assistant could not work out an answer. Try asking differently.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_request: 'The assistant could not take this conversation. Reload to start a new one.',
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

export type Conversation = {
  /** The turns so far, the user's new message last. */
  messages: ChatMessage[];
  /** The person's location, once they have shared it in this conversation, for the weather. */
  location: Location | null;
};

/**
 * Send the conversation, with the date of today and the location when the person has shared it,
 * pass each tool call of the run to `onStep` once it has ended, and return the assistant's
 * answer. A failure throws an Error whose message is for the user.
 */
export const sendMessages = async (
  { messages, location }: Conversation,
  onStep: (call: ToolCall) => void,
): Promise<AssistantResponse> => {
  const body: AssistantRequest = { messages: messages.slice(-MAX_MESSAGES), today: localDate() };
  if (location !== null) body.location = location;
  try {
    const { answer } = await apiRequestEvents<AssistantEvent, 'answer'>('/api/assistant/messages', {
      method: 'POST',
      json: body,
      signal: AbortSignal.timeout(ASSISTANT_TIMEOUT_MS),
      last: 'answer',
      onEvent: (step) => onStep(step.toolCall),
    });
    return answer;
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, ERROR_MESSAGES));
  }
};
