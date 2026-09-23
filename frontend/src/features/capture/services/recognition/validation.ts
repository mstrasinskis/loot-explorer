import type { ItemColor } from '../../../../itemColor';
import { normalizeItemCategory } from '../../../../itemCategory';
import { ITEM_ORIENTATIONS, type ItemOrientation } from '../../../../itemOrientation';
import {
  RECOGNITION_COLOR_VALUES,
  RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE,
  RECOGNITION_LOW_CONFIDENCE_ERROR_MESSAGE,
  RECOGNITION_MATERIAL_VALUES,
  RECOGNITION_MAX_DESCRIPTION_LENGTH,
  RECOGNITION_MAX_ITEMS,
  RECOGNITION_MAX_LONG_DESCRIPTION_LENGTH,
  RECOGNITION_MAX_NAME_LENGTH,
  RECOGNITION_MAX_PURCHASE_PRICE_USD,
  RECOGNITION_MAX_TAG_LENGTH,
  RECOGNITION_MAX_WEIGHT_KG,
  RECOGNITION_SENSITIVE_IMAGE_ERROR_MESSAGE,
  RECOGNITION_SIZE_VALUES,
} from './constants';
import type { ItemVolumeEstimate } from '../../../../itemVolumeEstimate';
import type { DetectedItem, RecognitionModelResponse, RecognitionSafetyBlock } from './types';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

export const getBase64ByteLength = (base64: string): number => {
  const sanitizedBase64 = base64.trim();
  const padding = sanitizedBase64.endsWith('==') ? 2 : sanitizedBase64.endsWith('=') ? 1 : 0;

  return Math.max(0, Math.floor((sanitizedBase64.length * 3) / 4) - padding);
};

const normalizeRecognitionTextField = (
  value: unknown,
  fieldName: string,
  maxLength: number,
): string => {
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

const normalizeRecognitionBox = (value: unknown): [number, number, number, number] => {
  if (!Array.isArray(value) || value.length !== 4) {
    throw new Error('box_2d must be an array of four numbers.');
  }

  const coordinates = value;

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

  const [firstY, firstX, secondY, secondX] = coordinates as [number, number, number, number];
  const ymin = Math.min(firstY, secondY);
  const xmin = Math.min(firstX, secondX);
  const ymax = Math.max(firstY, secondY);
  const xmax = Math.max(firstX, secondX);

  if (ymax === ymin || xmax === xmin) {
    throw new Error('box_2d coordinates must describe a positive area.');
  }

  if (ymax - ymin < 8 || xmax - xmin < 8) {
    throw new Error('box_2d is too small to trust.');
  }

  return [ymin, xmin, ymax, xmax];
};

const normalizeRecognitionTags = (value: unknown): string[] => {
  if (!Array.isArray(value)) {
    throw new Error('tags must be an array.');
  }

  const normalizedTags = value.map((tag) =>
    normalizeRecognitionTextField(tag, 'tag', RECOGNITION_MAX_TAG_LENGTH).toLowerCase(),
  );

  if (normalizedTags.length < 2 || normalizedTags.length > 5) {
    throw new Error('tags must contain between 2 and 5 values.');
  }

  return Array.from(new Set(normalizedTags));
};

const normalizeRecognitionNumberField = (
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

const normalizeRecognitionVolumeEstimate = (value: unknown): ItemVolumeEstimate => {
  if (!isRecord(value)) throw new Error('volume_estimate must be an object.');

  const dim = value.dimensions_cm;
  if (!isRecord(dim)) throw new Error('volume_estimate.dimensions_cm must be an object.');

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
  if (width === undefined || height === undefined || depth === undefined) {
    throw new Error('volume_estimate.dimensions_cm contains invalid values.');
  }

  const compressibility = value.compressibility as (typeof COMPRESSIBILITY_VALUES)[number];
  if (!COMPRESSIBILITY_VALUES.includes(compressibility)) {
    throw new Error('volume_estimate.compressibility is invalid.');
  }

  const confidence = value.confidence;
  if (typeof confidence !== 'number' || confidence < 0 || confidence > 1) {
    throw new Error('volume_estimate.confidence must be a number between 0 and 1.');
  }

  return { dimensionsCm: { width, height, depth }, compressibility, confidence };
};

const normalizeRecognitionItem = (value: unknown): DetectedItem => {
  if (!isRecord(value)) throw new Error('Each detected item must be an object.');

  if (!RECOGNITION_SIZE_VALUES.includes(value.size as (typeof RECOGNITION_SIZE_VALUES)[number])) {
    throw new Error('size is invalid.');
  }
  if (!RECOGNITION_COLOR_VALUES.includes(value.color as ItemColor)) {
    throw new Error('color is invalid.');
  }
  if (
    !RECOGNITION_MATERIAL_VALUES.includes(
      value.material as (typeof RECOGNITION_MATERIAL_VALUES)[number],
    )
  ) {
    throw new Error('material is invalid.');
  }
  if (!(ITEM_ORIENTATIONS as readonly string[]).includes(value.orientation as string)) {
    throw new Error('orientation is invalid.');
  }

  return {
    box_2d: normalizeRecognitionBox(value.box_2d),
    name: normalizeRecognitionTextField(value.name, 'name', RECOGNITION_MAX_NAME_LENGTH),
    description: normalizeRecognitionTextField(
      value.description,
      'description',
      RECOGNITION_MAX_DESCRIPTION_LENGTH,
    ),
    longDescription: normalizeRecognitionTextField(
      value.longDescription,
      'longDescription',
      RECOGNITION_MAX_LONG_DESCRIPTION_LENGTH,
    ),
    category: normalizeItemCategory(value.category),
    size: value.size as DetectedItem['size'],
    tags: normalizeRecognitionTags(value.tags),
    color: value.color as ItemColor,
    material: value.material as DetectedItem['material'],
    weight: normalizeRecognitionNumberField(value.weight, 'weight', RECOGNITION_MAX_WEIGHT_KG),
    purchasePrice: normalizeRecognitionNumberField(
      value.purchasePrice,
      'purchasePrice',
      RECOGNITION_MAX_PURCHASE_PRICE_USD,
    ),
    volumeEstimate: normalizeRecognitionVolumeEstimate(value.volume_estimate),
    orientation: value.orientation as ItemOrientation,
  };
};

export const getSafetyBlockMessage = (safetyBlock: RecognitionSafetyBlock): string => {
  if (safetyBlock.reason === 'low_confidence') {
    return RECOGNITION_LOW_CONFIDENCE_ERROR_MESSAGE;
  }

  if (safetyBlock.reason === 'unsupported_content') {
    return RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE;
  }

  return RECOGNITION_SENSITIVE_IMAGE_ERROR_MESSAGE;
};

export const parseRecognitionResponse = (value: unknown): RecognitionModelResponse => {
  if (!isRecord(value)) {
    throw new Error('Recognition response must be an object.');
  }

  if (!Array.isArray(value.items)) {
    throw new Error('Recognition response must contain an items array.');
  }

  if (value.items.length > RECOGNITION_MAX_ITEMS) {
    throw new Error('Recognition response contains too many detected items.');
  }

  let safetyBlock: RecognitionSafetyBlock | undefined;
  if (value.safetyBlock !== undefined && value.safetyBlock !== null) {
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

  return {
    items: value.items.map((item) => normalizeRecognitionItem(item)),
    safetyBlock,
  };
};
