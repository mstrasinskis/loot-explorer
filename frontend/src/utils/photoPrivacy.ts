import { ApiRequestError, type ErrorCode, type PrivacyCategory } from '../api/errors';

// Keyed by the generated union, so a category that the backend adds fails `tsc` until it has its
// words here.
const CATEGORY_LABELS: Record<PrivacyCategory, string> = {
  face: 'a face',
  document: 'a document, card or screen',
  name: "a person's name",
  address: 'an address',
  contact: 'contact details',
  vehicle_plate: 'a vehicle plate',
  identifying_code: 'an identifying QR code or barcode',
};

const RETAKE_HINT =
  'Retake it with nothing personal in view, the background and reflections included.';

const listFormat = new Intl.ListFormat('en', { style: 'long', type: 'conjunction' });

// The answers about the photo itself, after which only another photo helps.
const PHOTO_ERROR_CODES: ReadonlySet<ErrorCode> = new Set([
  'personal_data',
  'sensitive_content',
  'unsupported_image',
  'image_too_large',
]);

/**
 * Whether a request failed for the photo itself, so that sending the same photo again cannot help.
 * A photo that the privacy check turned away is retaken, never sent again until a check lets it
 * through.
 */
export const isAboutPhoto = (error: unknown): boolean =>
  error instanceof ApiRequestError && error.code !== null && PHOTO_ERROR_CODES.has(error.code);

/**
 * The text of a photo that the privacy check turned away, `personal_data`: what it found, by
 * category, and how to retake it. The categories come from the error, so the text never quotes
 * what the photo shows.
 */
export const personalDataMessage = (error: unknown): string => {
  const categories = error instanceof ApiRequestError ? error.categories : [];
  const found = listFormat.format(categories.map((category) => CATEGORY_LABELS[category]));
  return found === ''
    ? `This photo shows personal data. ${RETAKE_HINT}`
    : `This photo shows personal data: ${found}. ${RETAKE_HINT}`;
};
