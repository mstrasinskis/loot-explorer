import { apiRequest } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { dataUrlToBlob } from '../../utils/imageUtils';
import { personalDataMessage } from '../../utils/photoPrivacy';

type RecognizeResponse = components['schemas']['RecognizeResponse'];

export type DetectedItem = components['schemas']['DetectedItem'];

export interface RecognitionResponse {
  items: DetectedItem[];
  totalTokenCount: number;
  /** What the recognition cost. */
  totalCents: number;
  /** What the privacy check of the photo cost, a call of its own before the recognition. */
  privacyCents: number;
}

// Longer than the backend's two default 60 s deadlines for OpenRouter, the privacy check's and
// the recognition's, so the backend's 504 arrives first.
const RECOGNIZE_TIMEOUT_MS = 135_000;

const UNAVAILABLE_MESSAGE = 'Photo analysis is unavailable right now. Try again later.';
const INVALID_RESULT_MESSAGE =
  'Photo analysis returned an invalid result. Try again with a clearer photo.';
const UNSUPPORTED_IMAGE_MESSAGE = 'Use a JPEG, PNG, WebP, or GIF photo to analyze belongings.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  unsupported_image: UNSUPPORTED_IMAGE_MESSAGE,
  image_too_large: 'This photo is too large to analyze safely. Retake it or use a smaller image.',
  sensitive_content:
    'This photo includes sensitive content or personal information. Use a photo that only shows belongings.',
  low_confidence:
    'This photo is too unclear to analyze safely. Retake it with the items fully visible.',
  unsupported_content: INVALID_RESULT_MESSAGE,
  invalid_model_output: INVALID_RESULT_MESSAGE,
  call_limit_exceeded: INVALID_RESULT_MESSAGE,
};

export const analyzeImage = async (base64Image: string): Promise<RecognitionResponse> => {
  let image: Blob;
  try {
    image = dataUrlToBlob(base64Image);
  } catch (error) {
    console.error('Recognition photo is not a base64 data URL:', error);
    throw new Error(UNSUPPORTED_IMAGE_MESSAGE);
  }

  const form = new FormData();
  form.append('image', image);

  let body: RecognizeResponse;
  try {
    body = await apiRequest<RecognizeResponse>('/api/recognize', {
      method: 'POST',
      body: form,
      signal: AbortSignal.timeout(RECOGNIZE_TIMEOUT_MS),
    });
  } catch (error) {
    // The cause tells the review whether the same photo may be sent again.
    throw new Error(
      userMessage(error, UNAVAILABLE_MESSAGE, {
        ...ERROR_MESSAGES,
        personal_data: personalDataMessage(error),
      }),
      { cause: error },
    );
  }

  const { items, usage, privacyUsage } = body;

  if (import.meta.env.DEV) {
    console.group(
      `[Recognition] ${items.length} item(s) detected by ${usage?.model ?? 'the backend'}`,
    );
    console.table(items);
    console.groupEnd();
  }

  return {
    items,
    totalTokenCount: usage?.totalTokens ?? 0,
    totalCents: usage?.costCents ?? 0,
    privacyCents: privacyUsage?.costCents ?? 0,
  };
};
