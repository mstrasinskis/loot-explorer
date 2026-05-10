import { ITEM_CATEGORIES } from '../../itemCategory';
import { GEMINI_COLOR_VALUES, GEMINI_MATERIAL_VALUES, GEMINI_SIZE_VALUES } from './constants';
import { ITEM_ORIENTATIONS } from '../../itemOrientation';

const GEMINI_CATEGORY_VALUES = ITEM_CATEGORIES.map((c) => c.key);
const GEMINI_ORIENTATION_VALUES = [...ITEM_ORIENTATIONS];

const VOLUME_ESTIMATE_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['dimensions_cm', 'compressibility', 'confidence'],
  properties: {
    dimensions_cm: {
      type: 'object',
      additionalProperties: false,
      required: ['width', 'height', 'depth'],
      properties: {
        width: { type: 'number' },
        height: { type: 'number' },
        depth: { type: 'number' },
      },
    },
    compressibility: { type: 'string', enum: ['high', 'medium', 'none'] },
    confidence: { type: 'number' },
  },
} as const;

export const GEMINI_RESPONSE_JSON_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['items'],
  properties: {
    size_reference: {
      type: 'object',
      additionalProperties: false,
      required: ['label', 'anchored'],
      properties: {
        label: { type: 'string' },
        anchored: { type: 'boolean' },
      },
    },
    items: {
      type: 'array',
      items: {
        type: 'object',
        additionalProperties: false,
        required: [
          'box_2d',
          'name',
          'description',
          'longDescription',
          'category',
          'tags',
          'color',
          'material',
          'weight',
          'size',
          'purchasePrice',
          'volume_estimate',
          'orientation',
        ],
        properties: {
          box_2d: {
            type: 'array',
            items: { type: 'number' },
            minItems: 4,
            maxItems: 4,
          },
          name: { type: 'string' },
          description: { type: 'string' },
          longDescription: { type: 'string' },
          category: { type: 'string', enum: GEMINI_CATEGORY_VALUES },
          size: { type: 'string', enum: GEMINI_SIZE_VALUES },
          tags: {
            type: 'array',
            items: { type: 'string' },
            minItems: 2,
            maxItems: 5,
          },
          color: { type: 'string', enum: GEMINI_COLOR_VALUES },
          material: { type: 'string', enum: GEMINI_MATERIAL_VALUES },
          weight: { type: 'number' },
          purchasePrice: { type: 'number' },
          volume_estimate: VOLUME_ESTIMATE_SCHEMA,
          orientation: { type: 'string', enum: GEMINI_ORIENTATION_VALUES },
        },
      },
    },
    safetyBlock: {
      type: 'object',
      additionalProperties: false,
      required: ['reason'],
      properties: {
        reason: {
          type: 'string',
          enum: ['sensitive_content', 'low_confidence', 'unsupported_content'],
        },
        message: { type: 'string' },
      },
    },
  },
} as const;
