import { ITEM_COLORS } from '../../itemColor';

export const GEMINI_SIZE_VALUES = ['XS', 'S', 'M', 'L', 'XL'] as const;
export const GEMINI_COLOR_VALUES = ITEM_COLORS;
export const GEMINI_MATERIAL_VALUES = [
  'plastic',
  'metal',
  'glass',
  'wood',
  'ceramic',
  'paper',
  'rubber',
  'leather',
  'denim',
  'cotton',
  'wool',
  'canvas',
  'synthetic',
  'mixed',
] as const;

export const GEMINI_IMAGE_DATA_URL_PATTERN =
  /^data:(image\/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=]+)$/;
export const GEMINI_SUPPORTED_IMAGE_TYPES = new Set([
  'image/jpeg',
  'image/png',
  'image/webp',
  'image/heic',
  'image/heif',
]);

export const GEMINI_MAX_IMAGE_BYTES = 8 * 1024 * 1024;
export const GEMINI_MAX_ITEMS = 24;
export const GEMINI_MAX_NAME_LENGTH = 120;
export const GEMINI_MAX_DESCRIPTION_LENGTH = 320;
export const GEMINI_MAX_LONG_DESCRIPTION_LENGTH = 1200;
export const GEMINI_MAX_TAG_LENGTH = 32;
export const GEMINI_MAX_WEIGHT_KG = 500;
export const GEMINI_MAX_PURCHASE_PRICE_USD = 100000;

export const GEMINI_FINISH_REASONS_THAT_INDICATE_SENSITIVE_CONTENT = new Set([
  'SAFETY',
  'BLOCKLIST',
  'PROHIBITED_CONTENT',
  'SPII',
  'IMAGE_SAFETY',
  'IMAGE_PROHIBITED_CONTENT',
]);

export const GEMINI_BLOCK_REASONS_THAT_INDICATE_SENSITIVE_CONTENT = new Set([
  'SAFETY',
  'BLOCKLIST',
  'PROHIBITED_CONTENT',
  'IMAGE_SAFETY',
  'MODEL_ARMOR',
  'JAILBREAK',
]);

export const GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE =
  'This photo includes sensitive content or personal information. Use a photo that only shows belongings.';
export const GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE =
  'This photo is too unclear to analyze safely. Retake it with the items fully visible.';
export const GEMINI_INVALID_RESPONSE_ERROR_MESSAGE =
  'Photo analysis returned an invalid result. Try again with a clearer photo.';

export const GEMINI_USER_VISIBLE_ERROR_MESSAGES = new Set([
  GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE,
  GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE,
  GEMINI_INVALID_RESPONSE_ERROR_MESSAGE,
  'This photo is too large to analyze safely. Retake it or use a smaller image.',
]);
