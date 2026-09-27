import type { Item } from '../../../itemTypes';
import type { DetectedItem } from '../services/recognitionApi';

/** A recognized item under review: its fields, its box in the photo, and its cropped photo. */
export interface PendingItem extends Omit<Item, 'creationTime' | 'lastEditedTime' | 'thumbnail'> {
  box_2d: DetectedItem['box_2d'];
  croppedPhoto: string;
  ignored: boolean;
}

export interface CaptureLocationState {
  photoPreview?: string;
  sourcePhoto?: string;
}

export interface SimilarExistingItem {
  item: Item;
  photo: string | null;
}
