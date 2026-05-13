import type { ItemColor } from '../../../../itemColor';
import type { ItemCategory } from '../../../../itemCategory';
import type { ItemVolumeEstimate } from '../../../../itemVolumeEstimate';
import type { ItemOrientation } from '../../../../itemOrientation';

export type { ItemVolumeEstimate };

export interface GeminiDetectedItem {
  box_2d: [number, number, number, number];
  name: string;
  description: string;
  longDescription: string;
  category: ItemCategory;
  size: 'XS' | 'S' | 'M' | 'L' | 'XL';
  tags: string[];
  color: ItemColor;
  material:
    | 'plastic'
    | 'metal'
    | 'glass'
    | 'wood'
    | 'ceramic'
    | 'paper'
    | 'rubber'
    | 'leather'
    | 'cotton'
    | 'wool'
    | 'canvas'
    | 'synthetic'
    | 'mixed';
  weight: number;
  purchasePrice: number;
  volumeEstimate: ItemVolumeEstimate;
  orientation: ItemOrientation;
}

export interface GeminiResponse {
  items: GeminiDetectedItem[];
  totalTokenCount: number;
  totalCents: number;
}

export interface GeminiSafetyBlock {
  reason: 'sensitive_content' | 'low_confidence' | 'unsupported_content';
  message?: string;
}

export interface GeminiModelResponse {
  items: GeminiDetectedItem[];
  safetyBlock?: GeminiSafetyBlock;
}
