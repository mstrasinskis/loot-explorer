import { ITEM_CATEGORIES } from '../../../../itemCategory';
import {
  RECOGNITION_COLOR_VALUES,
  RECOGNITION_MATERIAL_VALUES,
  RECOGNITION_SIZE_VALUES,
} from './constants';
import { ITEM_ORIENTATIONS } from '../../../../itemOrientation';

const RECOGNITION_CATEGORY_VALUES = ITEM_CATEGORIES.map((c) => c.key);
const RECOGNITION_ORIENTATION_VALUES = [...ITEM_ORIENTATIONS];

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

export const RECOGNITION_RESPONSE_JSON_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['items', 'safetyBlock'],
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
            description:
              'Bounding box corners [ymin, xmin, ymax, xmax] on a normalized 0-1000 scale; ymax must exceed ymin and xmax must exceed xmin.',
            items: { type: 'number' },
            minItems: 4,
            maxItems: 4,
          },
          name: { type: 'string' },
          description: { type: 'string' },
          longDescription: { type: 'string' },
          category: { type: 'string', enum: RECOGNITION_CATEGORY_VALUES },
          size: { type: 'string', enum: RECOGNITION_SIZE_VALUES },
          tags: {
            type: 'array',
            items: { type: 'string' },
            minItems: 2,
            maxItems: 5,
          },
          color: { type: 'string', enum: RECOGNITION_COLOR_VALUES },
          material: { type: 'string', enum: RECOGNITION_MATERIAL_VALUES },
          weight: { type: 'number' },
          purchasePrice: { type: 'number' },
          volume_estimate: VOLUME_ESTIMATE_SCHEMA,
          orientation: { type: 'string', enum: RECOGNITION_ORIENTATION_VALUES },
        },
      },
    },
    safetyBlock: {
      anyOf: [
        {
          type: 'object',
          additionalProperties: false,
          required: ['reason', 'message'],
          properties: {
            reason: {
              type: 'string',
              enum: ['sensitive_content', 'low_confidence', 'unsupported_content'],
            },
            message: { type: 'string' },
          },
        },
        { type: 'null' },
      ],
    },
  },
} as const;
