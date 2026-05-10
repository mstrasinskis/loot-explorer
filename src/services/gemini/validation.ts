import type { ItemColor } from '../../itemColor';
import { normalizeItemCategory } from '../../itemCategory';
import { ITEM_ORIENTATIONS, type ItemOrientation } from '../../itemOrientation';
import {
  GEMINI_BLOCK_REASONS_THAT_INDICATE_SENSITIVE_CONTENT,
  GEMINI_COLOR_VALUES,
  GEMINI_FINISH_REASONS_THAT_INDICATE_SENSITIVE_CONTENT,
  GEMINI_INVALID_RESPONSE_ERROR_MESSAGE,
  GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE,
  GEMINI_MATERIAL_VALUES,
  GEMINI_MAX_DESCRIPTION_LENGTH,
  GEMINI_MAX_ITEMS,
  GEMINI_MAX_LONG_DESCRIPTION_LENGTH,
  GEMINI_MAX_NAME_LENGTH,
  GEMINI_MAX_PURCHASE_PRICE_USD,
  GEMINI_MAX_TAG_LENGTH,
  GEMINI_MAX_WEIGHT_KG,
  GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE,
  GEMINI_SIZE_VALUES,
} from './constants';
import type { ItemVolumeEstimate } from '../../itemVolumeEstimate';
import type {
  GeminiDetectedItem,
  GeminiModelResponse,
  GeminiSafetyBlock,
  GeminiSizeReference,
} from './types';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

export const getBase64ByteLength = (base64: string): number => {
  const sanitizedBase64 = base64.trim();
  const padding = sanitizedBase64.endsWith('==') ? 2 : sanitizedBase64.endsWith('=') ? 1 : 0;

  return Math.max(0, Math.floor((sanitizedBase64.length * 3) / 4) - padding);
};

const normalizeGeminiTextField = (value: unknown, fieldName: string, maxLength: number): string => {
  if (typeof value !== 'string') {
    throw new Error(`${fieldName} must be a string.`);
  }

  const normalizedValue = value.trim().replace(/\s+/g, ' ');
  if (!normalizedValue) {
    throw new Error(`${fieldName} is required.`);
  }

  if (normalizedValue.length > maxLength) {
    throw new Error(`${fieldName} is too long.`);
  }

  return normalizedValue;
};

const normalizeGeminiBox = (value: unknown): [number, number, number, number] => {
  if (!Array.isArray(value) || value.length !== 4) {
    throw new Error('box_2d must be an array of four numbers.');
  }

  const [ymin, xmin, ymax, xmax] = value;
  const coordinates = [ymin, xmin, ymax, xmax];

  if (
    !coordinates.every(
      (coordinate) => typeof coordinate === 'number' && Number.isFinite(coordinate),
    )
  ) {
    throw new Error('box_2d must contain finite numbers.');
  }

  if (!coordinates.every((coordinate) => coordinate >= 0 && coordinate <= 1000)) {
    throw new Error('box_2d must stay within the 0-1000 range.');
  }

  if (ymax <= ymin || xmax <= xmin) {
    throw new Error('box_2d coordinates must describe a positive area.');
  }

  if (ymax - ymin < 8 || xmax - xmin < 8) {
    throw new Error('box_2d is too small to trust.');
  }

  return [ymin, xmin, ymax, xmax];
};

const normalizeGeminiTags = (value: unknown): string[] => {
  if (!Array.isArray(value)) {
    throw new Error('tags must be an array.');
  }

  const normalizedTags = value.map((tag) =>
    normalizeGeminiTextField(tag, 'tag', GEMINI_MAX_TAG_LENGTH).toLowerCase(),
  );

  if (normalizedTags.length < 2 || normalizedTags.length > 5) {
    throw new Error('tags must contain between 2 and 5 values.');
  }

  return Array.from(new Set(normalizedTags));
};

const normalizeGeminiNumberField = (
  value: unknown,
  fieldName: string,
  maxValue: number,
): number => {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw new Error(`${fieldName} must be a finite number.`);
  }

  if (value < 0 || value > maxValue) {
    throw new Error(`${fieldName} is outside the supported range.`);
  }

  return value;
};

const COMPRESSIBILITY_VALUES = ['high', 'medium', 'none'] as const;
const MAX_DIMENSION_CM = 500;

const normalizeGeminiVolumeEstimate = (value: unknown): ItemVolumeEstimate | undefined => {
  if (!isRecord(value)) return undefined;

  const dim = value.dimensions_cm;
  if (!isRecord(dim)) return undefined;
  const width =
    typeof dim.width === 'number' && dim.width >= 0 && dim.width <= MAX_DIMENSION_CM
      ? dim.width
      : undefined;
  const height =
    typeof dim.height === 'number' && dim.height >= 0 && dim.height <= MAX_DIMENSION_CM
      ? dim.height
      : undefined;
  const depth =
    typeof dim.depth === 'number' && dim.depth >= 0 && dim.depth <= MAX_DIMENSION_CM
      ? dim.depth
      : undefined;
  if (width === undefined || height === undefined || depth === undefined) return undefined;

  const compressibility = value.compressibility as (typeof COMPRESSIBILITY_VALUES)[number];
  if (!COMPRESSIBILITY_VALUES.includes(compressibility)) return undefined;

  const confidence = value.confidence;
  if (typeof confidence !== 'number' || confidence < 0 || confidence > 1) return undefined;

  return {
    dimensionsCm: { width, height, depth },
    compressibility,
    confidence,
  };
};

const normalizeGeminiSizeReference = (value: unknown): GeminiSizeReference | undefined => {
  if (!isRecord(value)) return undefined;
  if (typeof value.label !== 'string' || typeof value.anchored !== 'boolean') return undefined;
  return { label: value.label.trim(), anchored: value.anchored };
};

const normalizeGeminiItem = (value: unknown): GeminiDetectedItem => {
  if (!isRecord(value)) {
    throw new Error('Each detected item must be an object.');
  }

  if (!GEMINI_SIZE_VALUES.includes(value.size as (typeof GEMINI_SIZE_VALUES)[number])) {
    throw new Error('size is invalid.');
  }

  if (!GEMINI_COLOR_VALUES.includes(value.color as ItemColor)) {
    throw new Error('color is invalid.');
  }

  if (!GEMINI_MATERIAL_VALUES.includes(value.material as (typeof GEMINI_MATERIAL_VALUES)[number])) {
    throw new Error('material is invalid.');
  }

  const volumeEstimate = normalizeGeminiVolumeEstimate(value.volume_estimate);
  const orientation = (ITEM_ORIENTATIONS as readonly string[]).includes(value.orientation as string)
    ? (value.orientation as ItemOrientation)
    : undefined;

  return {
    box_2d: normalizeGeminiBox(value.box_2d),
    name: normalizeGeminiTextField(value.name, 'name', GEMINI_MAX_NAME_LENGTH),
    description: normalizeGeminiTextField(
      value.description,
      'description',
      GEMINI_MAX_DESCRIPTION_LENGTH,
    ),
    category: normalizeItemCategory(value.category),
    size: value.size as GeminiDetectedItem['size'],
    tags: normalizeGeminiTags(value.tags),
    color: value.color as ItemColor,
    material: value.material as GeminiDetectedItem['material'],
    weight: normalizeGeminiNumberField(value.weight, 'weight', GEMINI_MAX_WEIGHT_KG),
    purchasePrice: normalizeGeminiNumberField(
      value.purchasePrice,
      'purchasePrice',
      GEMINI_MAX_PURCHASE_PRICE_USD,
    ),
    ...(volumeEstimate ? { volumeEstimate } : {}),
    ...(orientation ? { orientation } : {}),
    ...(typeof value.longDescription === 'string' && value.longDescription.trim()
      ? {
          longDescription: normalizeGeminiTextField(
            value.longDescription,
            'longDescription',
            GEMINI_MAX_LONG_DESCRIPTION_LENGTH,
          ),
        }
      : {}),
  };
};

export const getSafetyBlockMessage = (safetyBlock: GeminiSafetyBlock): string => {
  if (safetyBlock.reason === 'low_confidence') {
    return GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE;
  }

  if (safetyBlock.reason === 'unsupported_content') {
    return GEMINI_INVALID_RESPONSE_ERROR_MESSAGE;
  }

  return GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE;
};

export const getPromptFeedbackSafetyMessage = (promptFeedback: unknown): string | null => {
  if (!isRecord(promptFeedback) || typeof promptFeedback.blockReason !== 'string') {
    return null;
  }

  if (!GEMINI_BLOCK_REASONS_THAT_INDICATE_SENSITIVE_CONTENT.has(promptFeedback.blockReason)) {
    return null;
  }

  return GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE;
};

export const getCandidateSafetyMessage = (candidates: unknown): string | null => {
  if (!Array.isArray(candidates)) {
    return null;
  }

  for (const candidate of candidates) {
    if (!isRecord(candidate) || typeof candidate.finishReason !== 'string') {
      continue;
    }

    if (GEMINI_FINISH_REASONS_THAT_INDICATE_SENSITIVE_CONTENT.has(candidate.finishReason)) {
      return GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE;
    }
  }

  return null;
};

export const parseGeminiResponse = (value: unknown): GeminiModelResponse => {
  if (!isRecord(value)) {
    throw new Error('Gemini response must be an object.');
  }

  if (!Array.isArray(value.items)) {
    throw new Error('Gemini response must contain an items array.');
  }

  if (value.items.length > GEMINI_MAX_ITEMS) {
    throw new Error('Gemini returned too many detected items.');
  }

  let safetyBlock: GeminiSafetyBlock | undefined;
  if (value.safetyBlock !== undefined) {
    if (!isRecord(value.safetyBlock)) {
      throw new Error('safetyBlock must be an object.');
    }

    if (
      value.safetyBlock.reason !== 'sensitive_content' &&
      value.safetyBlock.reason !== 'low_confidence' &&
      value.safetyBlock.reason !== 'unsupported_content'
    ) {
      throw new Error('safetyBlock reason is invalid.');
    }

    safetyBlock = {
      reason: value.safetyBlock.reason,
      message:
        typeof value.safetyBlock.message === 'string' ? value.safetyBlock.message : undefined,
    };
  }

  const sizeReference = normalizeGeminiSizeReference(value.size_reference);

  return {
    items: value.items.map((item) => normalizeGeminiItem(item)),
    safetyBlock,
    ...(sizeReference ? { sizeReference } : {}),
  };
};
