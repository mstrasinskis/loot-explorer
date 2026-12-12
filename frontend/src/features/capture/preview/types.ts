import type { ItemToSave } from '../../../item/itemTypes';
import type { DetectedItem } from '../recognitionApi';

/** A recognized item under review: an item to save, its box in the photo, and its cropped photo. */
export interface PendingItem extends ItemToSave {
  box_2d: DetectedItem['box_2d'];
  croppedPhoto: string;
  ignored: boolean;
}

/** What the recognition found on a photo, and what it cost. */
export interface CaptureRecognition {
  items: DetectedItem[];
  totalCents: number;
}

/**
 * What the review's history entry carries in `location.state`: the photo resized, and once the
 * photo has its answer, the answer too, so that coming back to the entry, or loading it again,
 * sends the photo to no model a second time. The photo as taken stays in memory, through
 * `photoAsTaken()`.
 */
export interface CaptureLocationState {
  photoPreview?: string;
  recognition?: CaptureRecognition;
  /** The text of an answer about the photo itself, such as personal data on it. */
  refusal?: string;
}
