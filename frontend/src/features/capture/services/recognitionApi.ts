import {
  ApiRequestError,
  apiRequest,
  type ErrorCode,
  SERVER_UNREACHABLE_MESSAGE,
  ServerUnreachableError,
} from '../../../api/client';
import type { components } from '../../../api/schema.gen';
import { db } from '../../../db';
import { dataUrlToBlob } from '../../../utils/imageUtils';

type RecognizeResponse = components['schemas']['RecognizeResponse'];
type Usage = components['schemas']['Usage'];

export type DetectedItem = components['schemas']['DetectedItem'];

export interface RecognitionResponse {
  items: DetectedItem[];
  totalTokenCount: number;
  totalCents: number;
}

// Longer than the backend's default 60 s deadline for OpenRouter, so the backend's 504 arrives first.
const RECOGNIZE_TIMEOUT_MS = 75_000;

const UNAVAILABLE_MESSAGE = 'Photo analysis is unavailable right now. Try again later.';
const INVALID_RESULT_MESSAGE =
  'Photo analysis returned an invalid result. Try again with a clearer photo.';
const UNSUPPORTED_IMAGE_MESSAGE = 'Use a JPEG, PNG, WebP, or GIF photo to analyze belongings.';

// Keyed by the generated union, so a new backend code fails `tsc` until it gets a message here.
const ERROR_MESSAGES: Record<ErrorCode, string> = {
  invalid_request: UNAVAILABLE_MESSAGE,
  unauthorized: UNAVAILABLE_MESSAGE,
  forbidden: UNAVAILABLE_MESSAGE,
  not_found: UNAVAILABLE_MESSAGE,
  unsupported_image: UNSUPPORTED_IMAGE_MESSAGE,
  image_too_large: 'This photo is too large to analyze safely. Retake it or use a smaller image.',
  sensitive_content:
    'This photo includes sensitive content or personal information. Use a photo that only shows belongings.',
  low_confidence:
    'This photo is too unclear to analyze safely. Retake it with the items fully visible.',
  unsupported_content: INVALID_RESULT_MESSAGE,
  invalid_model_output: INVALID_RESULT_MESSAGE,
  provider_error: UNAVAILABLE_MESSAGE,
  provider_timeout: UNAVAILABLE_MESSAGE,
  not_configured: UNAVAILABLE_MESSAGE,
};

// Billed failures are logged too, so the Settings statistics count everything that cost money.
const logUsage = async (
  usage: Usage | null,
  requestSize: number,
  itemCount: number,
  errorCode: ErrorCode | null,
): Promise<void> => {
  if (!usage) return;

  try {
    await db['ai-requests'].add({
      timestamp: Date.now(),
      type: 'recognition',
      model: usage.model,
      requestSize,
      response: JSON.stringify({ itemCount, errorCode }),
      tokens: {
        promptTokens: usage.promptTokens,
        completionTokens: usage.completionTokens,
        totalTokens: usage.totalTokens,
      },
      cents: usage.costCents,
    });
  } catch (dbError) {
    console.warn('Failed to store AI request metadata:', dbError);
  }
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
    if (error instanceof ApiRequestError) {
      await logUsage(error.usage, image.size, 0, error.code);
      console.error('Recognition failed:', {
        status: error.status,
        code: error.code,
        message: error.apiMessage,
        requestId: error.requestId,
      });
      throw new Error(error.code === null ? UNAVAILABLE_MESSAGE : ERROR_MESSAGES[error.code]);
    }
    console.error('Recognition request failed:', error);
    throw new Error(
      error instanceof ServerUnreachableError ? SERVER_UNREACHABLE_MESSAGE : UNAVAILABLE_MESSAGE,
    );
  }

  const { items, usage } = body;
  await logUsage(usage, image.size, items.length, null);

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
  };
};
