import {
  ApiRequestError,
  apiRequest,
  type ErrorCode,
  SERVER_UNREACHABLE_MESSAGE,
  ServerUnreachableError,
} from '../../api/client';
import type { components } from '../../api/schema.gen';

export type ChatMessage = components['schemas']['ChatMessage'];
export type AssistantResponse = components['schemas']['AssistantResponse'];
export type ToolCall = components['schemas']['ToolCall'];

// The backend's caps. Older turns of a longer conversation are left out of a request.
export const MAX_MESSAGES = 20;
export const MAX_MESSAGE_LENGTH = 4_000;

// Longer than the backend's 90 s deadline for a run, so the backend's 504 arrives first.
const ASSISTANT_TIMEOUT_MS = 100_000;

const UNAVAILABLE_MESSAGE = 'The assistant is unavailable right now. Try again later.';
const NO_ANSWER_MESSAGE = 'The assistant could not work out an answer. Try asking differently.';

// Keyed by the generated union, so a new backend code fails `tsc` until it gets a message here.
const ERROR_MESSAGES: Record<ErrorCode, string> = {
  invalid_request: 'The assistant could not take this conversation. Reload to start a new one.',
  unauthorized: UNAVAILABLE_MESSAGE,
  forbidden: UNAVAILABLE_MESSAGE,
  invalid_signup_password: UNAVAILABLE_MESSAGE,
  not_found: UNAVAILABLE_MESSAGE,
  unsupported_image: UNAVAILABLE_MESSAGE,
  image_too_large: UNAVAILABLE_MESSAGE,
  sensitive_content: UNAVAILABLE_MESSAGE,
  low_confidence: UNAVAILABLE_MESSAGE,
  unsupported_content: UNAVAILABLE_MESSAGE,
  invalid_model_output: NO_ANSWER_MESSAGE,
  call_limit_exceeded: NO_ANSWER_MESSAGE,
  provider_error: UNAVAILABLE_MESSAGE,
  provider_timeout: 'The assistant took too long to answer. Try again.',
  not_configured: UNAVAILABLE_MESSAGE,
};

/**
 * Send the conversation, the user's new message last, and return the assistant's answer. A failure
 * throws an Error whose message is for the user.
 */
export const sendMessages = async (messages: ChatMessage[]): Promise<AssistantResponse> => {
  try {
    return await apiRequest<AssistantResponse>('/api/assistant/messages', {
      method: 'POST',
      json: { messages: messages.slice(-MAX_MESSAGES) },
      signal: AbortSignal.timeout(ASSISTANT_TIMEOUT_MS),
    });
  } catch (error) {
    if (error instanceof ApiRequestError) {
      console.error('Assistant request failed:', {
        status: error.status,
        code: error.code,
        message: error.apiMessage,
        requestId: error.requestId,
      });
      throw new Error(error.code === null ? UNAVAILABLE_MESSAGE : ERROR_MESSAGES[error.code]);
    }
    console.error('Assistant request failed:', error);
    throw new Error(
      error instanceof ServerUnreachableError ? SERVER_UNREACHABLE_MESSAGE : UNAVAILABLE_MESSAGE,
    );
  }
};
