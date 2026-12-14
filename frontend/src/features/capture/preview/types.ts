import type { ItemToSave } from '../../../item/itemTypes';
import type { PhotoBox } from '../../../utils/imageUtils';
import type { DetectedItem } from '../recognitionApi';

/** A recognized item under review: an item to save, its box in the photo, and its cropped photo. */
export interface PendingItem extends ItemToSave {
  box_2d: DetectedItem['box_2d'];
  croppedPhoto: string;
  /**
   * The cropped photo before its background was blurred, which the save sends beside it, or null
   * while the photo is not blurred.
   */
  photoBeforeBlur: string | null;
  /**
   * The item's box within the cropped photo, which the blur cuts the item's outline to, or null for
   * a photo that the person took in its place.
   */
  photoBox: PhotoBox | null;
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
  /** The capture of several photos that this one belongs to, while the page holds them. */
  batchId?: string;
}
