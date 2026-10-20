import { ApiRequestError, type PrivacyCategory } from '../api/errors';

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
