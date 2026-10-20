import { apiRequest } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';

type TranscriptionResponse = components['schemas']['TranscriptionResponse'];

// Longer than the backend's default 60 s deadline for OpenRouter, so the backend's 504 arrives first.
const TRANSCRIBE_TIMEOUT_MS = 75_000;

const UNAVAILABLE_MESSAGE = 'Dictation is unavailable right now. Try again later.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  unsupported_audio:
    "Dictation can't read the audio that this browser records. Type your message instead.",
  audio_too_large: 'The recording is too large. Record a shorter message.',
};

/**
 * What a recording says, in the language it was spoken in, or an empty text when it holds no
 * speech. A failure throws an Error with the text for the person.
 */
export const transcribe = async (recording: Blob, signal: AbortSignal): Promise<string> => {
  const form = new FormData();
  form.append('audio', recording);
  try {
    const { text } = await apiRequest<TranscriptionResponse>('/api/transcribe', {
      method: 'POST',
      body: form,
      signal: AbortSignal.any([signal, AbortSignal.timeout(TRANSCRIBE_TIMEOUT_MS)]),
    });
    return text;
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, ERROR_MESSAGES));
  }
};
