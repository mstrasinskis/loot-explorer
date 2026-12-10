import { ApiRequestError, type ErrorCode } from '../api/errors';

// The answers about the photo itself, after which only another photo helps.
const PHOTO_ERROR_CODES: ReadonlySet<ErrorCode> = new Set([
  'sensitive_content',
  'unsupported_image',
  'image_too_large',
]);

/** Whether a request failed for the photo itself, so that sending the same photo again cannot help. */
export const isAboutPhoto = (error: unknown): boolean =>
  error instanceof ApiRequestError && error.code !== null && PHOTO_ERROR_CODES.has(error.code);
