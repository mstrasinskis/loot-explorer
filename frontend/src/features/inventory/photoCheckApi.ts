import { apiRequest } from '../../api/client';
import { ApiRequestError, type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { dataUrlToBlob } from '../../utils/imageUtils';
import { personalDataMessage } from '../../utils/photoPrivacy';

type PhotoCheckResponse = components['schemas']['PhotoCheckResponse'];

// Longer than the backend's default 60 s deadline for OpenRouter, so the backend's 504 arrives first.
const CHECK_TIMEOUT_MS = 75_000;

const UNAVAILABLE_MESSAGE = "The photo couldn't be checked for personal data. Try again.";
const UNSUPPORTED_IMAGE_MESSAGE = 'Use a JPEG, PNG, WebP, or GIF photo.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  unsupported_image: UNSUPPORTED_IMAGE_MESSAGE,
  image_too_large: 'This photo is too large. Retake it or use a smaller image.',
  sensitive_content:
    'This photo includes sensitive content or personal information. Use a photo that only shows the thing.',
};

// The answers about the photo itself, after which only another photo helps.
const PHOTO_ERROR_CODES: ReadonlySet<ErrorCode> = new Set([
  'personal_data',
  'sensitive_content',
  'unsupported_image',
  'image_too_large',
]);

/** A photo that the editor may not keep: turned away by the check, or not checked at all. */
export class PhotoCheckError extends Error {
  /** True when the check failed, so that sending the same photo again may pass. */
  readonly retryable: boolean;

  constructor(message: string, retryable: boolean) {
    super(message);
    this.name = 'PhotoCheckError';
    this.retryable = retryable;
  }
}

/**
 * Check a photo for personal data before the editor keeps it, with `POST /api/photos/check`, a
 * billed call. Returns what it cost, or throws `PhotoCheckError` with the text for the person.
 */
export const checkPhoto = async (photo: string): Promise<{ costCents: number }> => {
  let image: Blob;
  try {
    image = dataUrlToBlob(photo);
  } catch (error) {
    console.error('Checked photo is not a base64 data URL:', error);
    throw new PhotoCheckError(UNSUPPORTED_IMAGE_MESSAGE, false);
  }

  const form = new FormData();
  form.append('image', image);
  try {
    const { usage } = await apiRequest<PhotoCheckResponse>('/api/photos/check', {
      method: 'POST',
      body: form,
      signal: AbortSignal.timeout(CHECK_TIMEOUT_MS),
    });
    return { costCents: usage?.costCents ?? 0 };
  } catch (error) {
    const aboutPhoto =
      error instanceof ApiRequestError && error.code !== null && PHOTO_ERROR_CODES.has(error.code);
    const message = userMessage(error, UNAVAILABLE_MESSAGE, {
      ...ERROR_MESSAGES,
      personal_data: personalDataMessage(error),
    });
    throw new PhotoCheckError(message, !aboutPhoto);
  }
};
