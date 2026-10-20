import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { dataUrlToBlob } from '../../utils/imageUtils';
import { personalDataMessage } from '../../utils/photoPrivacy';
import { MAX_MESSAGE_LENGTH } from '../assistant/assistantApi';

type RecognizeResponse = components['schemas']['RecognizeResponse'];
export type DetectedThing = components['schemas']['DetectedItem'];
type Usage = components['schemas']['Usage'];
export type BeforeYouBuySession = components['schemas']['BeforeYouBuySession'];
export type BeforeYouBuyTurn = components['schemas']['BeforeYouBuyTurn'];
type BeforeYouBuyMessage = components['schemas']['BeforeYouBuyMessage'];
type BeforeYouBuyThingInput = components['schemas']['BeforeYouBuyThingInput'];
export type Outcome = components['schemas']['BeforeYouBuyClose']['outcome'];
type BeforeYouBuySessionResult = components['schemas']['BeforeYouBuySessionResult'];
type BeforeYouBuySessionStart = components['schemas']['BeforeYouBuySessionStart'];
type BeforeYouBuyTurnResult = components['schemas']['BeforeYouBuyTurnResult'];
type BeforeYouBuyMessageInput = components['schemas']['BeforeYouBuyMessageInput'];
type BeforeYouBuyClose = components['schemas']['BeforeYouBuyClose'];

// A message of a session has the assistant's limit.
export { MAX_MESSAGE_LENGTH };

const sessionQueryKey = (sessionId: string) => ['before-you-buy', 'session', sessionId] as const;

// Longer than the backend's two default 60 s deadlines for OpenRouter, the privacy check's and
// the recognition's, so the backend's 504 arrives first.
const RECOGNIZE_TIMEOUT_MS = 135_000;
// Longer than the backend's 15 s for the thing's embedding and 120 s for the opening turn.
const START_TIMEOUT_MS = 150_000;
// Longer than the backend's 120 s deadline for a turn, so the backend's 504 arrives first.
const TURN_TIMEOUT_MS = 130_000;

const RECOGNITION_UNAVAILABLE_MESSAGE = 'Photo analysis is unavailable right now. Try again later.';
const INVALID_RESULT_MESSAGE =
  'Photo analysis returned an invalid result. Try again with a clearer photo.';
const UNSUPPORTED_IMAGE_MESSAGE = 'Use a JPEG, PNG, WebP, or GIF photo.';

// The codes with a text of their own. The others get RECOGNITION_UNAVAILABLE_MESSAGE.
const RECOGNITION_MESSAGES: Partial<Record<ErrorCode, string>> = {
  unsupported_image: UNSUPPORTED_IMAGE_MESSAGE,
  image_too_large: 'This photo is too large to analyze safely. Retake it or use a smaller image.',
  sensitive_content:
    'This photo includes sensitive content or personal information. Use a photo that only shows the things you might buy.',
  low_confidence:
    'This photo is too unclear to analyze safely. Retake it with the things fully visible.',
  unsupported_content: INVALID_RESULT_MESSAGE,
  invalid_model_output: INVALID_RESULT_MESSAGE,
  call_limit_exceeded: INVALID_RESULT_MESSAGE,
};

const UNAVAILABLE_MESSAGE = 'The session is unavailable right now. Try again later.';
const NO_TURN_MESSAGE = 'The session could not work out its turn. Try again.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const TURN_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_model_output: NO_TURN_MESSAGE,
  call_limit_exceeded: NO_TURN_MESSAGE,
  provider_timeout: 'The session took too long. Try again.',
};
const START_MESSAGES: Partial<Record<ErrorCode, string>> = {
  ...TURN_MESSAGES,
  unsupported_image: 'The photo of the thing could not be read. Use another photo.',
  image_too_large: 'The photo of the thing is too large. Use another photo.',
};
const SEND_MESSAGES: Partial<Record<ErrorCode, string>> = {
  ...TURN_MESSAGES,
  not_found: 'This session is gone.',
  // The page keeps the text within its limits, so what is left is a closed session.
  invalid_request: 'This session is closed. Reload the page.',
};

/**
 * The things that a recognition found, what it billed and what the privacy check of the photo
 * before it billed: each null when the provider billed nothing.
 */
type Recognition = { things: DetectedThing[]; usage: Usage | null; privacyUsage: Usage | null };

/** The things on a photo that one could buy, with the capture's fields and each one's box. */
export const recognizeThings = async (photo: string): Promise<Recognition> => {
  let image: Blob;
  try {
    image = dataUrlToBlob(photo);
  } catch (error) {
    console.error('Before you buy photo is not a base64 data URL:', error);
    throw new Error(UNSUPPORTED_IMAGE_MESSAGE);
  }

  const form = new FormData();
  form.append('image', image);
  try {
    const { items, usage, privacyUsage } = await apiRequest<RecognizeResponse>(
      '/api/before-you-buy/recognize',
      { method: 'POST', body: form, signal: AbortSignal.timeout(RECOGNIZE_TIMEOUT_MS) },
    );
    return { things: items, usage, privacyUsage };
  } catch (error) {
    // The cause tells the page whether the same photo may be sent again.
    throw new Error(
      userMessage(error, RECOGNITION_UNAVAILABLE_MESSAGE, {
        ...RECOGNITION_MESSAGES,
        personal_data: personalDataMessage(error),
      }),
      { cause: error },
    );
  }
};

const sessionPath = (sessionId: string) => `/api/before-you-buy/sessions/${sessionId}`;

/** A session with its turns. */
export const useSession = (sessionId: string) =>
  useQuery({
    queryKey: sessionQueryKey(sessionId),
    queryFn: () => apiRequest<BeforeYouBuySession>(sessionPath(sessionId)),
  });

type SessionStart = {
  /** The thing, as the recognition or the chat's answer gave it. */
  thing: BeforeYouBuyThingInput;
  /** Its crop of the photo, or null for a thing from the chat. */
  photo: string | null;
};

/**
 * Start a session on a thing. The answer holds the opening turn, on what the person owns like the
 * thing.
 */
const startSession = async ({ thing, photo }: SessionStart): Promise<BeforeYouBuySession> => {
  // Only the input's fields: the API refuses others, such as the recognition's box.
  const { name, notes, functions, category, colors, purchasePrice } = thing;
  const start: BeforeYouBuySessionStart = {
    thing: { name, notes, functions, category, colors, purchasePrice },
    photo,
  };
  try {
    const { usage: _usage, ...session } = await apiRequest<BeforeYouBuySessionResult>(
      '/api/before-you-buy/sessions',
      { method: 'POST', json: start, signal: AbortSignal.timeout(START_TIMEOUT_MS) },
    );
    return session;
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, START_MESSAGES));
  }
};

export const useStartSession = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: startSession,
    // A failed start shows its message at once, and the person decides.
    retry: false,
    onSuccess: (session) => queryClient.setQueryData(sessionQueryKey(session.id), session),
  });
};

const sendMessage = async (sessionId: string, text: string): Promise<BeforeYouBuyMessage> => {
  try {
    const { usage, ...turn } = await apiRequest<BeforeYouBuyTurnResult>(
      `${sessionPath(sessionId)}/messages`,
      {
        method: 'POST',
        json: { text } satisfies BeforeYouBuyMessageInput,
        signal: AbortSignal.timeout(TURN_TIMEOUT_MS),
      },
    );
    return { text, turn, usage };
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, SEND_MESSAGES));
  }
};

/**
 * Send the person's message to the session. The exchange, with what its request billed, joins
 * the session in the query's cache.
 */
export const useSendMessage = (sessionId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => sendMessage(sessionId, text),
    retry: false,
    onSuccess: (message) => {
      queryClient.setQueryData<BeforeYouBuySession>(
        sessionQueryKey(sessionId),
        (session) => session && { ...session, messages: [...session.messages, message] },
      );
    },
  });
};

const closeSession = (sessionId: string, outcome: Outcome) =>
  apiRequest<void>(`${sessionPath(sessionId)}/close`, {
    method: 'POST',
    json: { outcome } satisfies BeforeYouBuyClose,
  });

/**
 * Close the session with the person's decision. It stays readable, and takes no more messages.
 * The server keeps the first decision, and so does the cache.
 */
export const useCloseSession = (sessionId: string) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (outcome: Outcome) => closeSession(sessionId, outcome),
    onSuccess: (_data, outcome) => {
      queryClient.setQueryData<BeforeYouBuySession>(
        sessionQueryKey(sessionId),
        (session) =>
          session && { ...session, status: 'closed', outcome: session.outcome ?? outcome },
      );
    },
  });
};
