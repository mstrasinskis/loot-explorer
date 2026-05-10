import { ITEM_CATEGORIES } from '../../itemCategory';
import { GEMINI_COLOR_VALUES, GEMINI_MATERIAL_VALUES, GEMINI_SIZE_VALUES } from './constants';

const GEMINI_CATEGORY_VALUES = ITEM_CATEGORIES.map((c) => c.key);

export const GEMINI_RESPONSE_JSON_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['items'],
  properties: {
    items: {
      type: 'array',
      items: {
        type: 'object',
        additionalProperties: false,
        required: [
          'box_2d',
          'name',
          'description',
          'category',
          'tags',
          'color',
          'material',
          'weight',
          'size',
          'purchasePrice',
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
