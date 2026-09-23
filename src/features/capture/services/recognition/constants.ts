import { ITEM_COLORS } from '../../../../itemColor';

export const RECOGNITION_SIZE_VALUES = ['XS', 'S', 'M', 'L', 'XL'] as const;
export const RECOGNITION_COLOR_VALUES = ITEM_COLORS;
export const RECOGNITION_MATERIAL_VALUES = [
  'plastic',
  'metal',
  'glass',
  'wood',
  'ceramic',
  'paper',
  'rubber',
  'leather',
  'cotton',
  'wool',
  'canvas',
  'synthetic',
  'mixed',
] as const;

export const RECOGNITION_IMAGE_DATA_URL_PATTERN =
  /^data:(image\/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=]+)$/;
export const RECOGNITION_SUPPORTED_IMAGE_TYPES = new Set([
  'image/jpeg',
  'image/png',
  'image/webp',
  'image/gif',
]);

export const RECOGNITION_MAX_IMAGE_BYTES = 8 * 1024 * 1024;
export const RECOGNITION_MAX_ITEMS = 24;
export const RECOGNITION_MAX_NAME_LENGTH = 120;
export const RECOGNITION_MAX_DESCRIPTION_LENGTH = 320;
export const RECOGNITION_MAX_LONG_DESCRIPTION_LENGTH = 1200;
export const RECOGNITION_MAX_TAG_LENGTH = 32;
export const RECOGNITION_MAX_WEIGHT_KG = 500;
export const RECOGNITION_MAX_PURCHASE_PRICE_USD = 100000;

export const RECOGNITION_SENSITIVE_IMAGE_ERROR_MESSAGE =
  'This photo includes sensitive content or personal information. Use a photo that only shows belongings.';
export const RECOGNITION_LOW_CONFIDENCE_ERROR_MESSAGE =
  'This photo is too unclear to analyze safely. Retake it with the items fully visible.';
export const RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE =
  'Photo analysis returned an invalid result. Try again with a clearer photo.';

export const RECOGNITION_USER_VISIBLE_ERROR_MESSAGES = new Set([
  RECOGNITION_SENSITIVE_IMAGE_ERROR_MESSAGE,
  RECOGNITION_LOW_CONFIDENCE_ERROR_MESSAGE,
  RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE,
  'This photo is too large to analyze safely. Retake it or use a smaller image.',
]);
