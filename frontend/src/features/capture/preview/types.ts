import type { Item, ItemToSave } from '../../../item/itemTypes';
import type { DetectedItem } from '../recognitionApi';

/** A recognized item under review: an item to save, its box in the photo, and its cropped photo. */
export interface PendingItem extends ItemToSave {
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
